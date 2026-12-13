from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

from .browser import BrowserSession
from .config import AppConfig
from .llm import AsyncLLMClient
from .solver import apply_accuracy_cap
from .stt import AsyncAudioTranscriber
from .tts import AsyncTTSEngine


def _extract_json_block(text: str) -> Any:
    raw = (text or "").strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if m:
        raw = m.group(1).strip()
    for start_ch, end_ch in (("[", "]"), ("{", "}")):
        i = raw.find(start_ch)
        j = raw.rfind(end_ch)
        if i != -1 and j > i:
            try:
                return json.loads(raw[i : j + 1])
            except Exception:
                pass
    try:
        return json.loads(raw)
    except Exception:
        return None


class CourseV2Solver:
    """Clean-room async Playwright solver for Unipus course-v2 (ucontent.unipus.cn)."""

    def __init__(
        self,
        session: BrowserSession,
        llm: AsyncLLMClient,
        tts: AsyncTTSEngine,
        config: AppConfig,
        log: Callable[[str], None],
        stt: Optional[AsyncAudioTranscriber] = None,
    ):
        self.session = session
        self.llm = llm
        self.tts = tts
        self.config = config
        self.log = log
        self.stt = stt
        self.stop_event = asyncio.Event()

    def request_stop(self) -> None:
        self.stop_event.set()

    def clear_stop(self) -> None:
        self.stop_event.clear()

    async def _dismiss_popups(self, page) -> None:
        for _ in range(6):
            clicked = False
            for label in ("我知道了", "知道了", "跳过", "确定", "继续学习"):
                try:
                    btn = page.locator(f'button:has-text("{label}"), a:has-text("{label}"), span:has-text("{label}")').first
                    if await btn.count() > 0 and await btn.is_visible():
                        box = await btn.bounding_box()
                        if box and 24 <= box["width"] <= 260 and 18 <= box["height"] <= 70:
                            await btn.click(force=True)
                            await page.wait_for_timeout(220)
                            clicked = True
                            break
                except Exception:
                    pass
            if not clicked:
                break

    async def _get_content_frame(self, page):
        """Return the active courseware iframe if embedded, otherwise the main page."""
        for frame in page.frames:
            if frame is page.main_frame:
                continue
            url = (frame.url or "").lower()
            if any(k in url for k in ("ucontent.unipus.cn", "courseware", "unipus.cn")):
                try:
                    if await frame.locator("input, textarea, [class*='question'], [class*='option'], video, audio").count() > 0:
                        return frame
                except Exception:
                    pass
        return page

    async def _navigate_to_task(self, page, task: Dict[str, Any]) -> bool:
        task_url = (task.get("taskUrl") or "").strip()
        if task_url:
            cur_base = urlsplit(page.url or "")
            tgt = urlsplit(task_url)
            if tgt.fragment and cur_base.netloc == tgt.netloc and cur_base.path == tgt.path:
                await page.evaluate("h => { window.location.hash = h; }", "#" + tgt.fragment)
            else:
                await page.goto(task_url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1400)
            await self._dismiss_popups(page)
            return True

        # Fallback: click matching task item in the left sidebar DOM
        title = (task.get("title") or "").strip()
        unit = (task.get("unit") or "").strip()
        if not title:
            return False
        clicked = await page.evaluate(r"""([targetUnit, targetTitle]) => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
            const want = norm(targetTitle);
            const sidebar = document.querySelector('[class*="pc-slider-menu"],[class*="slider-menu"],[class*="pc-menu"],aside,.ant-menu') || document.body;
            const nodes = [...sidebar.querySelectorAll('a, li, [class*="menu-item"], [class*="node"], [class*="task"], span, div')];
            for (const el of nodes) {
                const r = el.getBoundingClientRect();
                if (r.width < 20 || r.height < 14 || r.left > 420) continue;
                const txt = norm(el.innerText);
                if (txt === want || (txt.includes(want) && txt.length <= want.length + 18)) {
                    el.scrollIntoView({ block: 'center' });
                    el.click();
                    return true;
                }
            }
            return false;
        }""", [unit, title])
        if clicked:
            await page.wait_for_timeout(1400)
            await self._dismiss_popups(page)
        return bool(clicked)

    async def _finish_media(self, target) -> int:
        """Complete audio/video elements on course-v2 pages without audible playback (with 2x playback fallback)."""
        try:
            res = await target.evaluate(r"""async () => {
                const media = [...document.querySelectorAll('video, audio')];
                let handled = 0;
                let maxWait = 0;
                for (const m of media) {
                    try {
                        m.muted = true;
                        m.volume = 0;
                        m.playbackRate = 2.0;
                        if (isFinite(m.duration) && m.duration > 1) {
                            m.currentTime = Math.max(0, m.duration - 0.3);
                            m.dispatchEvent(new Event('timeupdate'));
                            m.dispatchEvent(new Event('ended'));
                            await m.play().catch(() => {});
                            m.playbackRate = 2.0;
                            maxWait = Math.max(maxWait, m.duration);
                            handled++;
                        } else {
                            await m.play().catch(() => {});
                            m.playbackRate = 2.0;
                            handled++;
                        }
                    } catch (e) {}
                }
                return { handled, maxWait };
            }""") or {}
            handled = int(res.get("handled") or 0)
            if not handled:
                return 0
            await asyncio.sleep(0.6)
            still_playing = await target.evaluate(r"""() => {
                const media = [...document.querySelectorAll('video, audio')];
                return media.some(m => !m.ended && isFinite(m.duration) && m.duration > 2 && (m.currentTime || 0) < m.duration - 1.0);
            }""")
            if still_playing:
                max_dur = float(res.get("maxWait") or 60)
                budget = int(max(12, min(max_dur / 1.7 + 10, 300)))
                elapsed = 0
                while elapsed < budget:
                    if self.stop_event.is_set():
                        break
                    await asyncio.sleep(2.0)
                    elapsed += 2
                    done = await target.evaluate(r"""() => {
                        const media = [...document.querySelectorAll('video, audio')];
                        for (const m of media) {
                            m.muted = true; m.volume = 0;
                            if (m.playbackRate !== 2.0) m.playbackRate = 2.0;
                            if (m.paused && !m.ended) m.play().catch(() => {});
                        }
                        return media.every(m => m.ended || (isFinite(m.duration) && (m.currentTime || 0) >= m.duration - 1.0));
                    }""")
                    if done:
                        break
            return handled
        except Exception:
            return 0

    async def _solve_choices(self, target, page_context: str) -> int:
        """Solve single/multiple choice and true/false questions on course-v2."""
        questions = await target.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const qSels = [
                '.question-common-abs-choice',
                '[class*="abs-choice"]',
                '[class*="question-common-abs-tf"]',
                '[class*="question-common"]',
                '[class*="question-item"]',
                '[class*="choice-item"]',
            ];
            let blocks = [];
            for (const s of qSels) {
                const found = [...document.querySelectorAll(s)].filter(el => {
                    const r = el.getBoundingClientRect();
                    return r.width > 60 && r.height > 20 && !el.querySelector(s);
                });
                if (found.length) { blocks = found; break; }
            }
            const out = [];
            blocks.forEach((blk, idx) => {
                const optEls = [...blk.querySelectorAll('input[type="radio"], input[type="checkbox"], [class*="option-item"], [class*="optionItem"], .ant-radio-wrapper, .ant-checkbox-wrapper')]
                    .filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    });
                if (optEls.length < 2) return;
                // Deduplicate input + its wrapper label
                const uniqueOpts = [];
                const seenLabels = new Set();
                for (const el of optEls) {
                    const holder = el.closest('label, [class*="option-item"], [class*="optionItem"], li') || el.parentElement || el;
                    if (seenLabels.has(holder)) continue;
                    seenLabels.add(holder);
                    uniqueOpts.push(norm(holder.innerText) || el.value || String(uniqueOpts.length + 1));
                }
                if (uniqueOpts.length < 2) return;
                const multi = blk.querySelectorAll('input[type="checkbox"], .ant-checkbox-wrapper').length > 0;
                const stem = norm(blk.innerText).slice(0, 600);
                out.push({ blockIndex: idx, multi, stem, options: uniqueOpts });
            });
            return out;
        }""") or []

        if not questions or not self.llm.ready:
            return 0

        prompt = (
            "你正在完成大学英语在线课程选择题。请根据阅读/听力上下文和每道题干，返回严格 JSON 数组，长度必须等于题目数量。\n"
            "单选元素为整数选项下标（0开始），多选元素为整数下标数组（如 [0, 2]）。只输出 JSON，不要解释。\n\n"
            f"上下文：\n{page_context[:3500]}\n\n"
            f"题目：\n{json.dumps(questions, ensure_ascii=False)}"
        )
        raw = await self.llm.ask(prompt)
        parsed = _extract_json_block(raw)
        if not isinstance(parsed, list):
            return 0

        if parsed and self.config.target_accuracy < 100:
            option_counts = [len(q.get("options") or []) for q in questions]
            parsed, flipped = apply_accuracy_cap(parsed, option_counts, self.config.target_accuracy)
            if flipped > 0:
                self.log(f"course-v2 已按目标正确率 {self.config.target_accuracy}% 受控调整 {flipped}/{len(questions)} 道客观题")

        answered = 0
        for q, ans in zip(questions, parsed):
            idxs = ans if isinstance(ans, list) else [ans]
            idxs = [int(x) for x in idxs if isinstance(x, (int, float)) or (isinstance(x, str) and x.isdigit())]
            if not idxs:
                continue
            ok = await target.evaluate(r"""([blockIdx, choiceIdxs]) => {
                const qSels = [
                    '.question-common-abs-choice',
                    '[class*="abs-choice"]',
                    '[class*="question-common-abs-tf"]',
                    '[class*="question-common"]',
                    '[class*="question-item"]',
                    '[class*="choice-item"]',
                ];
                let blocks = [];
                for (const s of qSels) {
                    const found = [...document.querySelectorAll(s)].filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 60 && r.height > 20 && !el.querySelector(s);
                    });
                    if (found.length) { blocks = found; break; }
                }
                const blk = blocks[blockIdx];
                if (!blk) return false;
                const optEls = [...blk.querySelectorAll('input[type="radio"], input[type="checkbox"], [class*="option-item"], [class*="optionItem"], .ant-radio-wrapper, .ant-checkbox-wrapper')]
                    .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; });
                const holders = [];
                const seen = new Set();
                for (const el of optEls) {
                    const h = el.closest('label, [class*="option-item"], [class*="optionItem"], li') || el.parentElement || el;
                    if (seen.has(h)) continue;
                    seen.add(h);
                    holders.push(h);
                }
                let hit = false;
                for (const ci of choiceIdxs) {
                    const h = holders[ci];
                    if (h) { h.scrollIntoView({ block: 'center' }); h.click(); hit = true; }
                }
                return hit;
            }""", [q["blockIndex"], idxs])
            if ok:
                answered += 1
        return answered

    async def _solve_inputs(self, target, page_context: str) -> int:
        """Solve fill-in-the-blank, short answer, translation and writing inputs on course-v2."""
        fields = await target.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const els = [...document.querySelectorAll('input[type="text"], input:not([type]), textarea, [contenteditable="true"]')].filter(el => {
                if (el.disabled || el.readOnly || el.getAttribute('aria-readonly') === 'true') return false;
                const ph = (el.getAttribute('placeholder') || '').toLowerCase();
                if (/搜索|search|账号|密码/.test(ph)) return false;
                const r = el.getBoundingClientRect();
                return r.width >= 24 && r.height >= 16 && r.left > 180;
            });
            return els.map((el, i) => {
                const wrap = el.closest('[class*="question"], [class*="blank"], [class*="item"], p, div') || el.parentElement;
                return {
                    index: i,
                    tag: el.tagName.toLowerCase(),
                    isRich: el.getAttribute('contenteditable') === 'true',
                    longText: el.tagName === 'TEXTAREA' || el.getAttribute('contenteditable') === 'true' || el.getBoundingClientRect().height > 60,
                    nearby: norm(wrap ? wrap.innerText : '').slice(0, 300),
                };
            });
        }""") or []

        if not fields or not self.llm.ready:
            return 0

        prompt = (
            "你正在完成大学英语在线课程填空/简答/写作题。请根据页面内容，为每个输入框生成准确、自然的英文答案。\n"
            "严格返回一个 JSON 字符串数组，长度必须等于输入框数量（短填空只填词/短语，longText=true 时写完整段落）。只输出 JSON，不要解释。\n\n"
            f"页面内容：\n{page_context[:4000]}\n\n"
            f"输入框列表：\n{json.dumps(fields, ensure_ascii=False)}"
        )
        raw = await self.llm.ask(prompt)
        parsed = _extract_json_block(raw)
        if not isinstance(parsed, list):
            return 0

        filled = 0
        loc = target.locator('input[type="text"], input:not([type]), textarea, [contenteditable="true"]')
        # Match by the exact same filter in JS and use native value setter + React input/change events
        for field, ans in zip(fields, parsed):
            val = str(ans or "").strip()
            if not val:
                continue
            ok = await target.evaluate(r"""([targetIdx, value]) => {
                const els = [...document.querySelectorAll('input[type="text"], input:not([type]), textarea, [contenteditable="true"]')].filter(el => {
                    if (el.disabled || el.readOnly || el.getAttribute('aria-readonly') === 'true') return false;
                    const ph = (el.getAttribute('placeholder') || '').toLowerCase();
                    if (/搜索|search|账号|密码/.test(ph)) return false;
                    const r = el.getBoundingClientRect();
                    return r.width >= 24 && r.height >= 16 && r.left > 180;
                });
                const el = els[targetIdx];
                if (!el) return false;
                el.scrollIntoView({ block: 'center' });
                el.focus();
                if (el.getAttribute('contenteditable') === 'true') {
                    el.innerText = value;
                    el.dispatchEvent(new InputEvent('input', { bubbles: true, data: value, inputType: 'insertText' }));
                } else {
                    const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                    const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                    if (setter) setter.call(el, value);
                    else el.value = value;
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                }
                el.blur();
                return true;
            }""", [field["index"], val])
            if ok:
                filled += 1
        return filled

    async def _solve_recording(self, target, page_context: str) -> int:
        """Handle course-v2 oral/recording buttons via virtual mic + TTS."""
        if not self.tts.enabled:
            return 0
        rec_btns = target.locator('[class*="record-btn"], [class*="recordBtn"], [class*="mic-btn"], button:has-text("开始录音")')
        cnt = await rec_btns.count()
        if cnt == 0:
            return 0
        done = 0
        for i in range(cnt):
            if self.stop_event.is_set():
                break
            btn = rec_btns.nth(i)
            if not await btn.is_visible():
                continue
            spoken = "I think this topic is very meaningful and closely connected to our daily lives."
            if self.llm.ready:
                spoken = await self.llm.ask(
                    f"请根据以下口语题要求写一段 50-80 词适合朗读的英文口语稿（只输出纯英文）：\n{page_context[:1800]}"
                )
            _, audio = await self.tts.synthesize(spoken)
            if not audio:
                continue
            dur = await self.session.load_mic_audio(target, audio)
            await btn.scroll_into_view_if_needed()
            await btn.click()
            await asyncio.sleep(max(2.0, dur + 0.8))
            await btn.click()
            await asyncio.sleep(0.8)
            done += 1
        return done

    async def _click_submit(self, target, page) -> bool:
        for sel in (
            'button:has-text("提交"):not([disabled])',
            'button:has-text("Submit"):not([disabled])',
            '[class*="submit-btn"]:not([class*="disabled"])',
            '[class*="submitBtn"]:not([class*="disabled"])',
        ):
            try:
                btn = target.locator(sel).first
                if await btn.count() > 0 and await btn.is_visible():
                    await btn.scroll_into_view_if_needed()
                    await btn.click()
                    await asyncio.sleep(0.9)
                    # Confirm modal if popped up
                    for ok_txt in ("确定", "确认提交", "是"):
                        cf = page.locator(f'.ant-modal button:has-text("{ok_txt}"), [role="dialog"] button:has-text("{ok_txt}")').first
                        if await cf.count() > 0 and await cf.is_visible():
                            await cf.click()
                            await asyncio.sleep(0.8)
                            break
                    return True
            except Exception:
                pass
        return False

    async def _solve_word_bank(self, target, page_context: str) -> int:
        """Solve course-v2 Banked Cloze (word-pool click/drag into blank slots)."""
        if not self.llm.ready:
            return 0
        info = await target.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const wordSel = '[class*="word-bank"] li, [class*="wordBank"] li, [class*="word-list"] span, [class*="wordList"] span, [class*="bank-item"], [class*="bankItem"], [class*="option-word"], [class*="word-item"], [draggable="true"]';
            const slotSel = '[class*="blank-item"], [class*="blankItem"], [class*="scoop"], [class*="drop-zone"], [class*="dropZone"], [data-blank-index]';
            const words = [...document.querySelectorAll(wordSel)].filter(el => {
                const r = el.getBoundingClientRect();
                const t = norm(el.innerText);
                return r.width > 12 && r.height > 12 && t.length > 0 && t.length <= 40 && !el.closest(slotSel);
            });
            const slots = [...document.querySelectorAll(slotSel)].filter(el => {
                const r = el.getBoundingClientRect();
                return r.width > 16 && r.height > 14 && !el.querySelector('input, textarea');
            });
            if (words.length < 2 || slots.length < 1) return null;
            return {
                words: words.map((w, i) => ({ index: i, text: norm(w.innerText), draggable: w.getAttribute('draggable') === 'true' })),
                slots: slots.map((s, i) => {
                    const ctx = s.closest('p, li, div') || s.parentElement;
                    return { index: i, context: norm(ctx ? ctx.innerText : '').slice(0, 260) };
                }),
            };
        }""")
        if not info:
            return 0
        words = info.get("words") or []
        slots = info.get("slots") or []
        prompt = (
            f"你正在完成大学英语选词填空（Banked Cloze）。词库与空格上下文如下，请返回严格 JSON 整数数组（长度等于空格数 {len(slots)}，每个整数代表对应词库项的 index）。只输出 JSON：\n\n"
            f"上下文：\n{page_context[:3000]}\n\n"
            f"词库：\n{json.dumps(words, ensure_ascii=False)}\n\n"
            f"空格上下文：\n{json.dumps(slots, ensure_ascii=False)}"
        )
        parsed = _extract_json_block(await self.llm.ask(prompt))
        if not isinstance(parsed, list):
            return 0

        page_obj = getattr(target, "page", None) or target
        word_sel = '[class*="word-bank"] li, [class*="wordBank"] li, [class*="word-list"] span, [class*="wordList"] span, [class*="bank-item"], [class*="bankItem"], [class*="option-word"], [class*="word-item"], [draggable="true"]'
        slot_sel = '[class*="blank-item"], [class*="blankItem"], [class*="scoop"], [class*="drop-zone"], [class*="dropZone"], [data-blank-index]'

        filled = 0
        for s_idx, w_pick in enumerate(parsed):
            if s_idx >= len(slots):
                break
            try:
                wi = int(w_pick)
            except Exception:
                continue
            if not (0 <= wi < len(words)):
                continue
            w_text = words[wi]["text"]
            is_drag = bool(words[wi].get("draggable"))
            # Click slot first, then find matching word tile by text and click/drag it
            await target.evaluate(r"""([slotSel, sIdx]) => {
                const slots = [...document.querySelectorAll(slotSel)].filter(el => {
                    const r = el.getBoundingClientRect();
                    return r.width > 16 && r.height > 14 && !el.querySelector('input, textarea');
                });
                if (slots[sIdx]) { slots[sIdx].scrollIntoView({ block: 'center' }); slots[sIdx].click(); }
            }""", [slot_sel, s_idx])
            await asyncio.sleep(0.2)

            if is_drag:
                coords = await target.evaluate(r"""([wordSel, slotSel, wText, sIdx]) => {
                    const norm = s => (s || '').replace(/\s+/g, ' ').trim();
                    const slots = [...document.querySelectorAll(slotSel)].filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 16 && r.height > 14 && !el.querySelector('input, textarea');
                    });
                    const words = [...document.querySelectorAll(wordSel)].filter(el => {
                        const r = el.getBoundingClientRect();
                        return r.width > 12 && r.height > 12 && !el.closest(slotSel);
                    });
                    const wEl = words.find(w => norm(w.innerText) === wText);
                    const sEl = slots[sIdx];
                    if (!wEl || !sEl) return null;
                    wEl.scrollIntoView({ block: 'center' });
                    const wr = wEl.getBoundingClientRect(), sr = sEl.getBoundingClientRect();
                    return { x1: wr.x + wr.width / 2, y1: wr.y + wr.height / 2, x2: sr.x + sr.width / 2, y2: sr.y + sr.height / 2 };
                }""", [word_sel, slot_sel, w_text, s_idx])
                if coords:
                    await page_obj.mouse.move(coords["x1"], coords["y1"])
                    await page_obj.mouse.down()
                    await page_obj.mouse.move(coords["x2"], coords["y2"], steps=10)
                    await page_obj.mouse.up()
                    filled += 1
                    await asyncio.sleep(0.25)
                    continue

            ok = await target.evaluate(r"""([wordSel, slotSel, wText]) => {
                const norm = s => (s || '').replace(/\s+/g, ' ').trim();
                const words = [...document.querySelectorAll(wordSel)].filter(el => {
                    const r = el.getBoundingClientRect();
                    return r.width > 12 && r.height > 12 && !el.closest(slotSel);
                });
                const wEl = words.find(w => norm(w.innerText) === wText);
                if (!wEl) return false;
                wEl.scrollIntoView({ block: 'center' });
                wEl.click();
                return true;
            }""", [word_sel, slot_sel, w_text])
            if ok:
                filled += 1
            await asyncio.sleep(0.2)
        return filled

    async def _solve_dropdowns(self, target, page_context: str) -> int:
        """Solve native <select> and .ant-select dropdown blanks on course-v2."""
        if not self.llm.ready:
            return 0
        filled = 0
        native_selects = target.locator("select:visible")
        n_nat = await native_selects.count()
        if n_nat > 0:
            items = []
            for i in range(n_nat):
                opts = await native_selects.nth(i).evaluate(
                    "el => [...el.options].map((o, j) => ({ idx: j, val: o.value, text: (o.innerText || '').trim() })).filter(x => x.text)"
                ) or []
                items.append({"blank": i, "options": [o["text"] for o in opts], "meta": opts})
            prompt = (
                f"请完成以下 {n_nat} 处下拉选择填空，返回严格 JSON 整数数组（每个整数代表 options 的 0 开始下标）。只输出 JSON：\n\n"
                f"页面内容：\n{page_context[:3000]}\n\n"
                f"选项：\n{json.dumps([{'blank': x['blank'], 'options': x['options']} for x in items], ensure_ascii=False)}"
            )
            parsed = _extract_json_block(await self.llm.ask(prompt))
            if isinstance(parsed, list):
                for item, pick in zip(items, parsed):
                    try:
                        pi = int(pick)
                        if 0 <= pi < len(item["meta"]):
                            await native_selects.nth(item["blank"]).select_option(item["meta"][pi]["val"])
                            filled += 1
                    except Exception:
                        pass

        ant_selects = target.locator('.ant-select:visible, [role="combobox"]:visible')
        n_ant = await ant_selects.count()
        if n_ant > 0:
            page_obj = getattr(target, "page", None) or target
            items = []
            for i in range(n_ant):
                sel = ant_selects.nth(i)
                await sel.scroll_into_view_if_needed(timeout=6000)
                await sel.click(timeout=6000)
                await asyncio.sleep(0.3)
                opts = await target.evaluate(r"""() => {
                    const dd = [...document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden), [role="listbox"]')]
                        .find(d => d.getBoundingClientRect().height > 10);
                    if (!dd) return [];
                    return [...dd.querySelectorAll('.ant-select-item-option, [role="option"]')]
                        .map(o => (o.innerText || '').replace(/\s+/g, ' ').trim()).filter(Boolean);
                }""") or []
                items.append({"blank": i, "options": opts})
                try:
                    await page_obj.keyboard.press("Escape")
                except Exception:
                    pass
                await asyncio.sleep(0.15)
            prompt = (
                f"请完成以下 {n_ant} 处下拉选词填空，返回严格 JSON 整数数组（0开始下标）。只输出 JSON：\n\n"
                f"页面内容：\n{page_context[:3000]}\n\n选项：\n{json.dumps(items, ensure_ascii=False)}"
            )
            parsed = _extract_json_block(await self.llm.ask(prompt))
            if isinstance(parsed, list):
                for i, pick in enumerate(parsed):
                    if i >= n_ant:
                        break
                    try:
                        pi = int(pick)
                    except Exception:
                        continue
                    sel = ant_selects.nth(i)
                    await sel.scroll_into_view_if_needed(timeout=6000)
                    await sel.click(timeout=6000)
                    await asyncio.sleep(0.3)
                    ok = await target.evaluate(r"""optIdx => {
                        const dd = [...document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden), [role="listbox"]')]
                            .find(d => d.getBoundingClientRect().height > 10);
                        if (!dd) return false;
                        const opts = [...dd.querySelectorAll('.ant-select-item-option, [role="option"]')];
                        if (!opts[optIdx]) return false;
                        opts[optIdx].scrollIntoView({ block: 'nearest' });
                        opts[optIdx].click();
                        return true;
                    }""", pi)
                    if ok:
                        filled += 1
                    else:
                        try:
                            await page_obj.keyboard.press("Escape")
                        except Exception:
                            pass
                    await asyncio.sleep(0.2)
        return filled

    async def _solve_single_tab(self, page) -> bool:
        target = await self._get_content_frame(page)
        await self._dismiss_popups(page)

        # Check if already submitted (only redo button visible, no submit button)
        already = await target.evaluate(r"""() => {
            const btns = [...document.querySelectorAll('button')].filter(b => b.getBoundingClientRect().width > 0);
            const hasSubmit = btns.some(b => !b.disabled && /^(提交|submit)$/i.test((b.innerText || '').trim()));
            const hasRedo = btns.some(b => /(重做|再做一次|重新作答|redo)/i.test((b.innerText || '').trim()));
            return !hasSubmit && hasRedo;
        }""")
        if already:
            self.log("该子页已提交过，跳过重复作答")
            return True

        page_context = await target.evaluate(r"""() => {
            const main = document.querySelector('main, [class*="content"], [class*="courseware"], [class*="layout-body"]') || document.body;
            return (main.innerText || '').replace(/\s+/g, ' ').trim();
        }""") or ""

        if self.stt is not None:
            try:
                has_media = await target.evaluate("() => !!document.querySelector('audio, video')")
                if has_media:
                    transcript = await self.stt.transcribe_for_scope(target)
                    if transcript:
                        page_context = (page_context + f"\n\n【音视频转写原文】\n{transcript[:3000]}").strip()
            except Exception:
                pass

        media_c = await self._finish_media(target)
        choice_c = await self._solve_choices(target, page_context)
        bank_c = await self._solve_word_bank(target, page_context)
        drop_c = await self._solve_dropdowns(target, page_context)
        input_c = await self._solve_inputs(target, page_context)
        rec_c = await self._solve_recording(target, page_context)

        if choice_c or bank_c or drop_c or input_c or rec_c:
            submitted = await self._click_submit(target, page)
            self.log(
                f"course-v2 作答完成（选择 {choice_c} / 选词 {bank_c} / 下拉 {drop_c} / 填空 {input_c} / 录音 {rec_c}，"
                f"提交={'成功' if submitted else '未触发'}）"
            )
            return submitted or bool(choice_c or bank_c or drop_c or input_c or rec_c)

        if media_c:
            self.log(f"course-v2 音视频已处理（{media_c} 个）")
            return True

        # Pure reading / overview page: scroll smoothly to register reading progress
        try:
            await target.evaluate("() => { window.scrollTo(0, document.body.scrollHeight); }")
            await asyncio.sleep(1.0)
        except Exception:
            pass
        self.log("course-v2 正文页已浏览")
        return True

    async def solve_current_page(self, page, task_title: str = "", visible_only: bool = False) -> bool:
        await self._dismiss_popups(page)
        # Iterate sub-tabs if present inside the current task
        sub_tabs = page.locator('[class*="layoutHeaderStyle"] [class*="tab"], [class*="pc-header-tab"] > *, .pc-tab-item')
        tab_cnt = await sub_tabs.count()
        if tab_cnt > 1 and not visible_only:
            ok_any = False
            for i in range(tab_cnt):
                if self.stop_event.is_set():
                    break
                t = sub_tabs.nth(i)
                if await t.is_visible():
                    await t.click()
                    await page.wait_for_timeout(900)
                    if await self._solve_single_tab(page):
                        ok_any = True
            return ok_any
        return await self._solve_single_tab(page)

    async def process_selected_tasks(
        self,
        page,
        tasks: List[Dict[str, Any]],
        on_done: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.clear_stop()
        for idx, task in enumerate(tasks, 1):
            if self.stop_event.is_set():
                self.log("已按请求停止批量处理")
                break
            self.log(f"[{idx}/{len(tasks)}] [course-v2] {task.get('unit', '')} · {task.get('title', '')}")
            try:
                nav_ok = await self._navigate_to_task(page, task)
                if not nav_ok:
                    self.log(f"未能切换到任务：{task.get('title', '')}")
                    continue
                ok = await self.solve_current_page(page, task_title=task.get("title", ""))
                if ok and on_done:
                    on_done(task)
            except Exception as exc:
                self.log(f"任务异常（{task.get('title', '')}）：{exc}")
