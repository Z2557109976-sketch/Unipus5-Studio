from __future__ import annotations

import asyncio
import json
import random
import re
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

from .artifacts import create_attachment_file
from .browser import BrowserSession
from .config import AppConfig
from .llm import AsyncLLMClient
from .stt import AsyncAudioTranscriber
from .tts import AsyncTTSEngine


def _clean_dubbing_text(text: str) -> str:
    s = re.sub(r"\b\d+(?:\.\d+)?\s*分\s*$", "", (text or "").strip()).strip()
    s = re.sub(r"^\d{1,3}\s*[.、:：)）]\s*", "", s).strip()
    s = re.sub(r"^[A-Z][a-zA-Z0-9 .'-]{0,20}\s*[:：]\s*", "", s).strip()
    return re.sub(r"\s+", " ", s).strip()


def _extract_vocab_word(raw_text: str) -> str:
    """Extract only the target English word/phrase from a vocabulary pronunciation card."""
    s = re.split(r"(?:释义|例句|词性)", raw_text or "", maxsplit=1)[0]
    s = re.sub(r"Try to pronounce[^.\n]*\.?", " ", s, flags=re.I)
    s = re.sub(r"(?:AI\s*评阅|计分|提交|上一个|下一个|点击开始|开始录音|开始作答|准备时长|作答时长|重录|回放)", " ", s)
    s = re.sub(r"\b\d+\s*/\s*\d+\b|\b\d{2}\s*:\s*\d{2}\b", " ", s)
    s = re.sub(r"/[^/\n]{1,30}/|\[[^\]\n]{1,30}\]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" \t\r\n:：-—•·")
    if s and re.search(r"[A-Za-z]", s):
        return s
    return _clean_dubbing_text(raw_text)


def _parse_carousel_total(text: str) -> Optional[int]:
    """Parse carousel slide total (e.g. '1 / 4') while ignoring media timestamps (e.g. '00:00 / 03:25')."""
    for m in re.finditer(r"(?<![:\d])(\d+)\s*/\s*(\d+)(?![:\d])", text or ""):
        cur, tot = int(m.group(1)), int(m.group(2))
        if 1 <= cur <= tot <= 30:
            return tot
    return None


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


def apply_accuracy_cap(answers: List[Any], option_counts: List[int], target_accuracy: int) -> Tuple[List[Any], int]:
    """Randomly flip a controlled subset of answers when target_accuracy < 100."""
    if target_accuracy >= 100 or not answers:
        return list(answers), 0
    n = len(answers)
    wrong_count = round(n * (100 - target_accuracy) / 100.0)
    if wrong_count == 0 and random.random() > (target_accuracy / 100.0):
        wrong_count = 1
    wrong_count = min(n, max(0, wrong_count))
    if wrong_count == 0:
        return list(answers), 0

    candidates = [i for i in range(min(n, len(option_counts))) if option_counts[i] >= 2]
    if not candidates:
        return list(answers), 0
    chosen = random.sample(candidates, min(wrong_count, len(candidates)))
    mutated = list(answers)
    flipped = 0
    for qi in chosen:
        cnt = option_counts[qi]
        val = mutated[qi]
        try:
            if isinstance(val, list) and val:
                new_list = list(val)
                new_list[0] = (int(new_list[0]) + 1) % cnt
                mutated[qi] = new_list
                flipped += 1
            elif isinstance(val, (int, float)) or (isinstance(val, str) and val.isdigit()):
                mutated[qi] = (int(val) + 1) % cnt
                flipped += 1
        except Exception:
            continue
    return mutated, flipped


_SCOPE_RESOLVER_JS = r"""
const _resolveTaskScope = (anchorCandidates, fallbackTitle, fallbackSection, titleOccurrence) => {
    const clean = s => (s || '')
        .replace(/必修|选修|不计分|非计分|计分/g, '')
        .replace(/\b\d+\s*\/\s*\d+\b/g, '')
        .replace(/\b\d+(?:\.\d+)?%/g, '')
        .replace(/已完成|进行中|未开始|待完成|共\d+个任务/g, '')
        .replace(/\s+/g, ' ')
        .trim()
        .toLowerCase();
    const norm = h => (h.innerText || h.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
    const findAnchor = id => {
        if (!id) return null;
        return document.getElementById(id) ||
            [...document.querySelectorAll('[data-lexical-node-anchor]')].find(e => e.dataset.lexicalNodeAnchor === id) ||
            null;
    };
    let start = null;
    for (const cand of (anchorCandidates || [])) {
        start = findAnchor(cand);
        if (start) break;
    }
    const allHeadings = [...document.querySelectorAll(
        'h1, h2, h3, h4, h5, h6, [data-lexical-node-type*="heading"], [data-lexical-node-type*="title"]'
    )].filter(h => !h.closest('[data-ipublish-question-group-type]'));

    if (!start && fallbackTitle) {
        const ft = clean(fallbackTitle);
        const exactMatches = allHeadings.filter(h => clean(norm(h)) === ft || norm(h) === ft);
        const matches = exactMatches.length
            ? exactMatches
            : allHeadings.filter(h => clean(norm(h)).includes(ft) || norm(h).includes(ft));
        if (matches.length === 1) {
            start = matches[0];
        } else if (matches.length > 1) {
            if (fallbackSection) {
                const segs = fallbackSection.split('/').map(s => clean(s)).filter(Boolean);
                let secNode = null;
                for (const seg of [...segs].reverse()) {
                    secNode = allHeadings.find(h => {
                        const ch = clean(norm(h));
                        return ch && (ch === seg || ch.includes(seg) || (ch.length >= 5 && seg.includes(ch)));
                    });
                    if (secNode) break;
                }
                if (secNode) {
                    const secRank = /^H[1-6]$/.test(secNode.tagName) ? Number(secNode.tagName.slice(1)) : 6;
                    const nextSec = allHeadings.find(h =>
                        Number((/^H[1-6]$/.test(h.tagName) ? h.tagName.slice(1) : 6)) <= secRank &&
                        !!(secNode.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING)
                    ) || null;
                    start = matches.find(h =>
                        !!(secNode.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING) &&
                        (!nextSec || !!(h.compareDocumentPosition(nextSec) & Node.DOCUMENT_POSITION_FOLLOWING))
                    ) || null;
                }
            }
            if (!start && typeof titleOccurrence === 'number' && titleOccurrence >= 0 && titleOccurrence < matches.length) {
                start = matches[titleOccurrence];
            }
            if (!start) {
                start = [...matches].sort((a, b) =>
                    Math.abs(a.getBoundingClientRect().top) - Math.abs(b.getBoundingClientRect().top)
                )[0];
            }
        }
    }

    let end = null;
    if (start) {
        const root = start.closest('.editor-content') || document.body;
        const rank = /^H[1-6]$/.test(start.tagName) ? Number(start.tagName.slice(1)) : 6;
        const headingPool = [...root.querySelectorAll('h1, h2, h3, h4, h5, h6, [data-lexical-node-type*="heading"], [data-lexical-node-type*="title"]')]
            .filter(el => !el.closest('[data-ipublish-question-group-type]'));
        end = headingPool.find(el => {
            const er = /^H[1-6]$/.test(el.tagName) ? Number(el.tagName.slice(1)) : 6;
            return er <= rank && !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
        }) || null;
    }
    return { start, end };
};
"""


def _extract_anchor_candidates(*urls: str) -> List[str]:
    """Extract ordered anchor/hash/hex-id candidates from iframe & page URLs."""
    out: List[str] = []
    seen = set()

    def _add(val: str) -> None:
        v = unquote((val or "").strip())
        if v and v not in seen:
            seen.add(v)
            out.append(v)

    for raw_url in urls:
        u = raw_url or ""
        if not u:
            continue
        sp = urlsplit(u)
        if sp.fragment:
            frag = unquote(sp.fragment)
            frag_main = frag.split("?", 1)[0].strip("/")
            _add(frag)
            if frag_main:
                _add(frag_main)
                if "/" in frag_main:
                    _add(frag_main.rsplit("/", 1)[-1])
            if "?" in frag:
                qs = parse_qs(frag.split("?", 1)[1])
                for k in ("anchor", "hash", "nodeAnchor", "nodeId", "blockId", "id"):
                    for v in qs.get(k, []):
                        _add(v)
        if sp.query:
            qs = parse_qs(sp.query)
            for k in ("anchor", "hash", "nodeAnchor", "nodeId", "blockId", "id"):
                for v in qs.get(k, []):
                    _add(v)
        for hx in re.findall(r"[0-9a-fA-F]{16,64}", u):
            _add(hx)
    return out


class CourseV3Solver:
    """Battle-tested async Playwright solver dedicated to Unipus 5.0 (course-v3 ipublish)."""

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

    async def _find_publish_frame(self, page, timeout: float = 12.0):
        for _ in range(int(timeout * 2)):
            for frame in page.frames:
                if frame is page.main_frame:
                    continue
                if "ipub" in (frame.url or "").lower() or "course-v3" in (frame.url or "").lower():
                    return frame
                try:
                    if await frame.locator("[data-ipublish-question-group-type]").count() > 0:
                        return frame
                except Exception:
                    continue
            await asyncio.sleep(0.5)
        return None

    async def _dismiss_rules_popup(self, page) -> bool:
        """Dismiss '本单元学习规则' / '我知道了' modal on both main page and child frames (button or div/span pill)."""
        dismissed = False
        targets = [page] + [f for f in page.frames if f is not page.main_frame]
        for tgt in targets:
            try:
                clicked = await tgt.evaluate(r"""() => {
                    const norm = s => (s || '').replace(/\s+/g, '').trim();
                    const isVis = el => {
                        if (!el || !el.isConnected) return false;
                        const st = getComputedStyle(el);
                        if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
                        const r = el.getBoundingClientRect();
                        return r.width >= 30 && r.height >= 20 && r.width <= 260 && r.height <= 80;
                    };
                    const modalScopes = [...document.querySelectorAll(
                        '.ant-modal-wrap:not([style*="display: none"]), .ant-modal-content, [role="dialog"], [class*="modal"], [class*="dialog"], [class*="popup"], [class*="rule"]'
                    )].filter(el => {
                        const st = getComputedStyle(el);
                        const r = el.getBoundingClientRect();
                        return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 120 && r.height > 80;
                    });
                    const scopes = modalScopes.length ? modalScopes : [document.body];
                    for (const sc of scopes) {
                        const allText = norm(sc.innerText || '');
                        if (sc === document.body && !/本单元学习规则|学习规则|温馨提示|长时间未操作|继续学习|超时/.test(allText)) continue;
                        for (const el of sc.querySelectorAll('button, a, [role="button"], [class*="btn"], div, span')) {
                            if (!isVis(el) || el.disabled || el.children.length > 2) continue;
                            const t = norm(el.innerText || '');
                            if (/^(我知道了|知道了|确定|确认|继续|继续学习|好的|关闭)$/.test(t)) {
                                const btn = el.closest('button, a, [role="button"]') || el;
                                btn.click();
                                return t;
                            }
                        }
                        const closeBtn = sc.querySelector('.ant-modal-close, button[aria-label="Close"]');
                        if (closeBtn && isVis(closeBtn)) {
                            closeBtn.click();
                            return '关闭弹窗';
                        }
                    }
                    return '';
                }""")
                if clicked:
                    dismissed = True
                    self.log(f"已关闭「本单元学习规则」弹窗（{clicked}）")
                    await page.wait_for_timeout(300)
            except Exception:
                continue
        # Wait for U校园's transient #page-load-overlay (usePageLoading_scrollToHashMask) to clear so clicks aren't intercepted
        for tgt in targets:
            try:
                ov = tgt.locator('#page-load-overlay, [class*="scrollToHashMask"]').first
                if await ov.count() > 0 and await ov.is_visible():
                    for _ in range(16):
                        if not await ov.is_visible():
                            break
                        await asyncio.sleep(0.4)
                    if await ov.is_visible():
                        await tgt.evaluate("() => { const m = document.getElementById('page-load-overlay'); if (m) m.style.pointerEvents = 'none'; }")
            except Exception:
                continue
        return dismissed

    async def _scoped_group_indices(
        self,
        frame,
        task_title: str = "",
        task_section: str = "",
        visible_only: bool = False,
        title_occurrence: int = 0,
    ) -> List[int]:
        """Return indices of `[data-ipublish-question-group-type]` belonging to the current task scope."""
        anchor_cands = _extract_anchor_candidates(frame.url or "", frame.page.url or "")
        for attempt in range(6):
            try:
                js_fn = (
                    "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, visibleOnly]) => {\n"
                    + _SCOPE_RESOLVER_JS
                    + r"""
                    const groups = [...document.querySelectorAll('[data-ipublish-question-group-type]')];
                    if (!groups.length) return [];
                    if (visibleOnly) {
                        const vh = window.innerHeight || 800;
                        const vis = [];
                        groups.forEach((g, idx) => {
                            const r = g.getBoundingClientRect();
                            if (r.height > 20 && r.bottom > 40 && r.top < vh - 40) vis.push(idx);
                        });
                        return vis.length ? [vis[0]] : [0];
                    }
                    const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                    if (!start) return ((anchorCands && anchorCands.length) || fallbackTitle) ? [] : groups.map((_, i) => i);
                    if (start.matches('[data-lexical-node-type="question-block"], [data-ipublish-question-group-type]')) {
                        return groups.map((g, i) => (start === g || start.contains(g)) ? i : -1).filter(i => i >= 0);
                    }
                    return groups.map((g, i) => {
                        const afterStart = start === g || start.contains(g) || !!(start.compareDocumentPosition(g) & Node.DOCUMENT_POSITION_FOLLOWING);
                        const beforeEnd = !end || !!(g.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                        return (afterStart && beforeEnd) ? i : -1;
                    }).filter(i => i >= 0);
                }"""
                )
                indices = await frame.evaluate(
                    js_fn,
                    [anchor_cands, task_title, task_section, int(title_occurrence or 0), visible_only],
                ) or []
            except Exception:
                await asyncio.sleep(0.8)
                continue
            if indices:
                return indices
            # Scroll in-scope blocks into view to trigger lazy rendering of question blocks
            try:
                js_scroll = (
                    "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, step]) => {\n"
                    + _SCOPE_RESOLVER_JS
                    + r"""
                    const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                    if (!start) { window.scrollBy(0, 380); return; }
                    if (step === 0) { start.scrollIntoView({ block: 'start' }); return; }
                    const inScope = el => {
                        const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                        const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                        return afterStart && beforeEnd;
                    };
                    const blocks = [...document.querySelectorAll('[data-lexical-node-type="question-block"], [data-lexical-node-type="base-paragraph"], p, div')]
                        .filter(el => el.getBoundingClientRect().height > 10 && inScope(el));
                    if (blocks.length) {
                        const idx = Math.min(blocks.length - 1, Math.floor((step / 5) * (blocks.length - 1)));
                        blocks[idx].scrollIntoView({ block: 'center' });
                    } else {
                        start.scrollIntoView({ block: 'center' });
                    }
                }"""
                )
                await frame.evaluate(
                    js_scroll,
                    [anchor_cands, task_title, task_section, int(title_occurrence or 0), attempt],
                )
            except Exception:
                pass
            await asyncio.sleep(1.0)
        return []

    async def _complete_browsing_or_media(
        self,
        page,
        frame,
        task_title: str = "",
        task_section: str = "",
        title_occurrence: int = 0,
    ) -> bool:
        """Scroll every block in [start, end), mount & finish lazy media (to native `ended`), and ensure >= 62s dwell."""
        t0 = asyncio.get_running_loop().time()
        anchor_cands = _extract_anchor_candidates(frame.url or "", page.url or "")
        scope_args = [anchor_cands, task_title, task_section, int(title_occurrence or 0)]

        # Pass 1: Scroll blocks inside [start, end) to mount lazy media wrappers & trigger IntersectionObserver
        prep = await frame.evaluate(
            "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence]) => {\n"
            + _SCOPE_RESOLVER_JS
            + r"""
            const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
            if (start) start.scrollIntoView({ block: 'start' });
            const inScope = el => {
                if (!start) return false;
                const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterStart && beforeEnd;
            };
            const allBlocks = [...document.querySelectorAll(
                '[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"], ' +
                '[data-lexical-node-type="base-paragraph"], [data-lexical-node-type="highlight-block"], ' +
                'p, table, img, video, audio'
            )].filter(el => !el.closest('[data-ipublish-question-group-type]') && inScope(el));
            const wrappers = [...document.querySelectorAll(
                '[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"]'
            )].filter(el => inScope(el));
            const hasImgs = allBlocks.some(b => b.tagName === 'IMG' || b.querySelector('img'));
            const scopeTextLen = allBlocks.reduce((acc, b) => acc + ((b.innerText || '').trim().length), 0);
            const bodyTextLen = ((document.body && document.body.innerText) || '').trim().length;
            return {
                hasScope: !!start,
                blockCount: allBlocks.length,
                wrapperCount: wrappers.length,
                hasContent: (wrappers.length > 0) || hasImgs || scopeTextLen > 25 || (!start && bodyTextLen > 40),
            };
        }""",
            scope_args,
        ) or {}

        block_count = int(prep.get("blockCount") or 0)
        if block_count > 0:
            step = max(1, block_count // 16)
            for bi in list(range(0, block_count, step)) + ([block_count - 1] if (block_count - 1) % step != 0 else []):
                if self.stop_event.is_set():
                    return False
                try:
                    await frame.evaluate(
                        "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, targetIdx]) => {\n"
                        + _SCOPE_RESOLVER_JS
                        + r"""
                        const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                        const inScope = el => {
                            if (!start) return false;
                            const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                            const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                            return afterStart && beforeEnd;
                        };
                        const allBlocks = [...document.querySelectorAll(
                            '[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"], ' +
                            '[data-lexical-node-type="base-paragraph"], [data-lexical-node-type="highlight-block"], ' +
                            'p, table, img, video, audio'
                        )].filter(el => !el.closest('[data-ipublish-question-group-type]') && inScope(el));
                        if (allBlocks[targetIdx]) allBlocks[targetIdx].scrollIntoView({ block: 'center' });
                    }""",
                        scope_args + [bi],
                    )
                except Exception:
                    pass
                await asyncio.sleep(0.15)

        # Pass 2: Mount lazy insert-video / insert-audio wrappers & poll up to 10s for <video>/<audio>
        wrapper_count = int(prep.get("wrapperCount") or 0)
        for wi in range(wrapper_count):
            if self.stop_event.is_set():
                return False
            mounted = await frame.evaluate(
                "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, wIdx]) => {\n"
                + _SCOPE_RESOLVER_JS
                + r"""
                const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                const inScope = el => {
                    if (!start) return false;
                    const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                    const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                    return afterStart && beforeEnd;
                };
                const wrappers = [...document.querySelectorAll(
                    '[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"]'
                )].filter(el => inScope(el));
                const w = wrappers[wIdx];
                if (!w) return true;
                w.scrollIntoView({ block: 'center' });
                if (w.querySelector('video, audio')) return true;
                const pbtn = w.querySelector('button, [role="button"], [class*="play"], [class*="cover"], img, svg');
                if (pbtn) { try { pbtn.click(); } catch (_) {} }
                return !!w.querySelector('video, audio');
            }""",
                scope_args + [wi],
            )
            if not mounted:
                for _ in range(20):
                    await asyncio.sleep(0.5)
                    mounted = await frame.evaluate(
                        "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, wIdx]) => {\n"
                        + _SCOPE_RESOLVER_JS
                        + r"""
                        const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                        const inScope = el => {
                            if (!start) return false;
                            const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                            const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                            return afterStart && beforeEnd;
                        };
                        const wrappers = [...document.querySelectorAll(
                            '[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"]'
                        )].filter(el => inScope(el));
                        const w = wrappers[wIdx];
                        return !w || !!w.querySelector('video, audio');
                    }""",
                        scope_args + [wi],
                    )
                    if mounted:
                        break

        media_list = await frame.evaluate(
            "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence]) => {\n"
            + _SCOPE_RESOLVER_JS
            + r"""
            const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
            const inScope = el => {
                if (!start) return false;
                const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterStart && beforeEnd;
            };
            const allMedia = [...document.querySelectorAll('video, audio')];
            const out = [];
            allMedia.forEach((m, idx) => {
                const r = m.getBoundingClientRect();
                const inLazyWrap = !!m.closest('[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"]');
                const vis = (m.tagName === 'AUDIO') || inLazyWrap || (r.width > 40 && r.height > 30);
                if (!vis || !inScope(m)) return;
                const grp = m.closest('[data-ipublish-question-group-type], [data-lexical-node-type="question-block"]');
                if (grp) return;
                const card = m.closest('[class*="question"], [class*="card"], [class*="oral"], [class*="vocab"]');
                if (card && /提交|点击开始|开始录音|准备时长|作答时长|重新作答/.test(card.innerText || '')) {
                    return;
                }
                out.push({
                    idx,
                    tag: m.tagName.toLowerCase(),
                    duration: isFinite(m.duration) && m.duration > 0 ? m.duration : 0,
                });
            });
            return out;
        }""",
            scope_args,
        ) or []

        if media_list:
            for pos, media_info in enumerate(media_list, 1):
                if self.stop_event.is_set():
                    return False
                m_idx = int(media_info.get("idx", 0))
                dur = float(await frame.evaluate(r"""async idx => {
                    const m = document.querySelectorAll('video, audio')[idx];
                    if (!m) return 0;
                    try {
                        m.scrollIntoView({ block: 'center' });
                        m.muted = true;
                        m.volume = 0;
                        m.playbackRate = 2.0;
                        const wrap = m.closest('[data-lexical-node-type="insert-video"], [data-lexical-node-type="insert-audio"], [class*="video"], [class*="player"], [class*="media"]') || m.parentElement;
                        if (wrap && m.paused) {
                            const pbtn = wrap.querySelector('[class*="play-btn"], [class*="playBtn"], .vjs-big-play-button, button[aria-label*="play" i], [class*="play-icon"]');
                            if (pbtn && pbtn.getBoundingClientRect().width > 0) {
                                try { pbtn.click(); } catch (_) {}
                            }
                        }
                        await m.play().catch(() => {});
                        m.playbackRate = 2.0;
                    } catch (_) {}
                    return (isFinite(m.duration) && m.duration > 0) ? m.duration : 0;
                }""", m_idx) or 0)
                if dur <= 0:
                    await asyncio.sleep(2.0)
                    dur = float(await frame.evaluate(r"""idx => {
                        const m = document.querySelectorAll('video, audio')[idx];
                        if (m) { m.muted = true; m.playbackRate = 2.0; m.play().catch(() => {}); }
                        return (m && isFinite(m.duration) && m.duration > 0) ? m.duration : 0;
                    }""", m_idx) or 0)
                wait_sec = int(max(45, min(dur / 1.7 + 20, 420))) if dur > 0 else 65
                prefix = f"（{pos}/{len(media_list)}）" if len(media_list) > 1 else ""
                self.log(f"检测到本节音视频{prefix}（原长约 {int(dur)}s，已开启 2 倍速静音播放）...")
                elapsed = 0
                tail_extended = False
                while elapsed < wait_sec:
                    if self.stop_event.is_set():
                        try:
                            await frame.evaluate("idx => { const m = document.querySelectorAll('video, audio')[idx]; if (m) m.pause(); }", m_idx)
                        except Exception:
                            pass
                        return False
                    await asyncio.sleep(2.0)
                    elapsed += 2
                    if elapsed % 16 == 0:
                        await self._dismiss_rules_popup(page)
                    state = await frame.evaluate(r"""idx => {
                        const m = document.querySelectorAll('video, audio')[idx];
                        if (!m) return { ended: true, ct: 0, dur: 0 };
                        m.muted = true;
                        m.volume = 0;
                        const dur = isFinite(m.duration) ? m.duration : 0;
                        const ct = m.currentTime || 0;
                        const nearTail = dur > 5 && ct >= dur - 1.5;
                        m.playbackRate = nearTail ? 1.0 : 2.0;
                        if (m.paused && !m.ended) { m.play().catch(() => {}); }
                        return { ended: !!m.ended, ct, dur };
                    }""", m_idx) or {}
                    if state.get("ended"):
                        self.log(f"本节音视频{prefix}已播放完毕（耗时 {elapsed}s）")
                        break
                    # Give native `ended` event up to 8s to fire cleanly once playback hits the tail
                    if state.get("dur", 0) > 5 and state.get("ct", 0) >= state.get("dur", 0) - 1.5 and not tail_extended:
                        tail_extended = True
                        wait_sec = max(wait_sec, elapsed + 8)
            # Ensure short media tasks still satisfy minimum section dwell if needed
            rem_after_media = 62.0 - (asyncio.get_running_loop().time() - t0)
            if rem_after_media > 4:
                self.log(f"音视频已结束，继续停留 {int(rem_after_media)} 秒以满足本节学习时长...")
                rem_sec = int(rem_after_media)
                for sec in range(0, rem_sec, 2):
                    if self.stop_event.is_set():
                        return False
                    await asyncio.sleep(2.0)
                    if sec % 16 == 14:
                        await self._dismiss_rules_popup(page)
            return True

        # Pure reading / overview / skill page: abort if an unsubmitted speaking/question card is present
        has_unsubmitted_interactive = await frame.evaluate(
            "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence]) => {\n"
            + _SCOPE_RESOLVER_JS
            + r"""
            const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
            if (!start) return false;
            const inScope = el => {
                const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterStart && beforeEnd;
            };
            const hasStartRec = [...document.querySelectorAll('button, span, div, p')]
                .some(el => el.children.length === 0 && /^(点击开始|开始录音|开始作答)$/.test((el.innerText || '').trim()) && el.getBoundingClientRect().width > 0 && inScope(el));
            const hasSubmit = [...document.querySelectorAll('button, [role="button"]')]
                .some(el => /^提交$/.test((el.innerText || '').replace(/\s+/g, '').trim()) && el.getBoundingClientRect().width > 0 && inScope(el));
            return hasStartRec && hasSubmit;
        }""",
            scope_args,
        )
        if has_unsubmitted_interactive:
            self.log("检测到未提交的口语/交互答题卡，拒绝误判为纯阅读任务")
            return False

        if not prep.get("hasContent"):
            has_text = await frame.evaluate("() => ((document.body && document.body.innerText) || '').trim().length > 40")
            if not has_text:
                return False

        rem = max(4.0, 62.0 - (asyncio.get_running_loop().time() - t0))
        total_stay = int(round(rem))
        self.log(f"纯阅读/浏览类任务，开始停留学习 {total_stay} 秒（逐段滚动满足平台时长与阅读检测）...")
        scroll_step = 0
        elapsed_stay = 0
        while elapsed_stay < total_stay:
            if self.stop_event.is_set():
                return False
            await asyncio.sleep(2.0)
            elapsed_stay += 2
            if elapsed_stay % 12 == 0 or elapsed_stay >= total_stay - 2:
                await self._dismiss_rules_popup(page)
                scroll_step += 1
                try:
                    await frame.evaluate(
                        "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence, step, atEnd]) => {\n"
                        + _SCOPE_RESOLVER_JS
                        + r"""
                        const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
                        const inScope = el => {
                            if (!start) return false;
                            const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                            const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                            return afterStart && beforeEnd;
                        };
                        const allBlocks = [...document.querySelectorAll(
                            '[data-lexical-node-type="base-paragraph"], [data-lexical-node-type="highlight-block"], [class*="vocab"], p, table, img'
                        )].filter(el => !el.closest('[data-ipublish-question-group-type]') && inScope(el));
                        if (allBlocks.length) {
                            const idx = atEnd ? (allBlocks.length - 1) : Math.min(allBlocks.length - 1, Math.floor((step / 5) * (allBlocks.length - 1)));
                            allBlocks[idx].scrollIntoView({ block: 'center' });
                        } else {
                            window.scrollBy(0, 140);
                        }
                    }""",
                        scope_args + [scroll_step, elapsed_stay >= total_stay - 2],
                    )
                except Exception:
                    pass
        self.log("纯阅读/浏览类任务已完成浏览（停留 62s）")
        return True

    async def _solve_quiz_paper(
        self,
        page,
        frame,
        task_title: str = "",
        task_section: str = "",
        title_occurrence: int = 0,
    ) -> Optional[bool]:
        """Detect & complete unit test / quiz paper links ([data-lexical-node-type='quiz-paper-link'])."""
        anchor_cands = _extract_anchor_candidates(frame.url or "", page.url or "")
        card_info = await frame.evaluate(
            "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence]) => {\n"
            + _SCOPE_RESOLVER_JS
            + r"""
            const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
            const inScope = el => {
                if (!start) return false;
                const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterStart && beforeEnd;
            };
            const allCards = [...document.querySelectorAll('[data-lexical-node-type="quiz-paper-link"]')];
            const idx = allCards.findIndex(c => inScope(c));
            if (idx < 0) return null;
            const c = allCards[idx];
            return { idx, text: (c.innerText || '').replace(/\s+/g, ' ').trim() };
        }""",
            [anchor_cands, task_title, task_section, int(title_occurrence or 0)],
        )
        if not card_info:
            return None

        txt = card_info.get("text") or ""
        if any(k in txt for k in ("查看解析", "重新测试", "已完成")) and not any(k in txt for k in ("开始", "继续作答")):
            self.log("单元测试已完成，跳过")
            return True

        card = frame.locator('[data-lexical-node-type="quiz-paper-link"]').nth(int(card_info["idx"]))
        click_tgt = card.locator('[class*="coverContainer"], button, [role="button"]').first
        if await click_tgt.count() == 0:
            click_tgt = card
        await click_tgt.scroll_into_view_if_needed(timeout=6000)
        await click_tgt.click(timeout=6000)
        self.log("检测到单元测试卷，正在进入考试页面...")

        test_frame = None
        for _ in range(30):
            if self.stop_event.is_set():
                return False
            await self._dismiss_rules_popup(page)
            for sc in (page, frame):
                try:
                    ack = sc.locator(
                        '[class*="acknowledge_btn"]:visible, '
                        'button:has-text("开始测试"):visible, '
                        'button:has-text("开始作答"):visible, '
                        'button:has-text("继续作答"):visible'
                    ).first
                    if await ack.count() > 0 and await ack.is_visible():
                        await ack.click(timeout=4000)
                        await asyncio.sleep(0.6)
                except Exception:
                    pass
            for tf in page.frames:
                if tf is page.main_frame or tf is frame:
                    continue
                if "/learner/testing/" in (tf.url or "").lower():
                    test_frame = tf
                    break
                try:
                    if await tf.locator("[data-ipublish-question-group-type]").count() > 0:
                        test_frame = tf
                        break
                except Exception:
                    continue
            if test_frame is not None:
                break
            await asyncio.sleep(0.5)

        if test_frame is None:
            self.log("未能打开单元测试卷页面")
            return False

        try:
            await test_frame.wait_for_selector("[data-ipublish-question-group-type]", timeout=15000)
        except Exception:
            self.log("单元测试卷未加载出题目")
            return False

        groups = test_frame.locator("[data-ipublish-question-group-type]")
        g_count = await groups.count()
        self.log(f"单元测试卷已加载，共 {g_count} 个题目组")
        for gi in range(g_count):
            if self.stop_event.is_set():
                return False
            await self._dismiss_rules_popup(page)
            grp = groups.nth(gi)
            gtype = (await grp.get_attribute("data-ipublish-question-group-type") or "").strip()
            if gtype == "rich_text_read_group":
                continue
            await grp.scroll_into_view_if_needed(timeout=6000)
            self.log(f"[单元测 {gi + 1}/{g_count}] 处理题目组: {gtype}")
            await self._dispatch_group(test_frame, grp, gtype)

        # Paper-level submit button
        submitted = False
        for sc in (test_frame, page):
            try:
                pbtn = sc.locator(
                    'button:has-text("交卷"):visible, '
                    'button:has-text("提交试卷"):visible, '
                    'button:has-text("全部提交"):visible, '
                    'button:has-text("提交"):visible'
                ).first
                if await pbtn.count() > 0 and await pbtn.is_visible():
                    await pbtn.scroll_into_view_if_needed(timeout=6000)
                    await pbtn.click(timeout=6000)
                    submitted = True
                    await asyncio.sleep(1.2)
                    break
            except Exception:
                continue
        if submitted:
            for sc in (page, test_frame):
                try:
                    cf = sc.locator('.ant-modal-content:visible button:has-text("确定"), .ant-modal-content:visible button:has-text("确认"), [role="dialog"]:visible button:has-text("确定")').first
                    if await cf.count() > 0 and await cf.is_visible():
                        await cf.click(timeout=4000)
                        break
                except Exception:
                    pass
            await asyncio.sleep(2.0)
            self.log("单元测试卷已自动完成并交卷")
            return True
        self.log("单元测试卷答题完成（未找到交卷按钮，请检查页面状态）")
        return False

    async def _solve_untyped_speaking_cards(
        self,
        frame,
        task_title: str = "",
        task_section: str = "",
        title_occurrence: int = 0,
    ) -> Optional[bool]:
        """Fallback for speaking/vocabulary cards wrapped in question-block without data-ipublish-question-group-type."""
        anchor_cands = _extract_anchor_candidates(frame.url or "", frame.page.url or "")
        cards = await frame.evaluate(
            "([anchorCands, fallbackTitle, fallbackSection, titleOccurrence]) => {\n"
            + _SCOPE_RESOLVER_JS
            + r"""
            const { start, end } = _resolveTaskScope(anchorCands, fallbackTitle, fallbackSection, titleOccurrence);
            if (!start) return [];
            const inScope = el => {
                const afterStart = start === el || start.contains(el) || !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeEnd = !end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING);
                return afterStart && beforeEnd;
            };
            document.querySelectorAll('[data-u5-speaking-card]').forEach(el => el.removeAttribute('data-u5-speaking-card'));
            const qBlocks = [...document.querySelectorAll('[data-lexical-node-type="question-block"]')]
                .filter(b => inScope(b) && b.getBoundingClientRect().height > 20);
            const matched = [];
            for (const b of qBlocks) {
                const txt = (b.innerText || '');
                if (/重新作答/.test(txt)) continue;
                const hasStart = [...b.querySelectorAll('button, span, div, p, [class*="oral-record"], [class*="record-wave-wrapper"]')]
                    .some(n => n.getBoundingClientRect().width > 0 && (/^(点击开始|开始录音|开始作答)$/.test((n.innerText || '').trim()) || /oral-record|record-wave-wrapper/.test(n.className || '')));
                const hasSubmit = [...b.querySelectorAll('button, [role="button"], [class*="submit"]')]
                    .some(n => n.getBoundingClientRect().width > 0 && /提交/.test((n.innerText || '').trim()));
                if (hasStart && hasSubmit) {
                    const idx = matched.length;
                    b.setAttribute('data-u5-speaking-card', String(idx));
                    matched.push({ idx, isVocab: /释义|pronounce/i.test(txt) });
                }
            }
            return matched;
        }""",
            [anchor_cands, task_title, task_section, int(title_occurrence or 0)],
        ) or []
        if not cards:
            return None
        ok_all = True
        for c in cards:
            c_loc = frame.locator(f'[data-u5-speaking-card="{int(c["idx"])}"]')
            gtype = "vocabulary_group" if c.get("isVocab") else "oral_personal_state_group"
            self.log(f"检测到未标注题型的口语答题卡，按 {gtype} 处理...")
            ok = await self._solve_record_group(frame, c_loc, gtype)
            if not ok:
                ok_all = False
        return ok_all

    async def solve_current_page(
        self,
        page,
        task_title: str = "",
        task_section: str = "",
        visible_only: bool = False,
        title_occurrence: int = 0,
    ) -> bool:
        # Handle expired ucontent SSO ticket automatically ("UNIPUS 通行证" re-auth redirect)
        if any(k in (page.url or "").lower() for k in ("sso.unipus.cn", "uai.unipus.cn/sso", "/login")):
            from .portal import auto_fill_sso
            if await auto_fill_sso(page, self.config.username, self.config.password, self.log):
                for _ in range(30):
                    if not any(k in (page.url or "").lower() for k in ("sso.unipus.cn", "uai.unipus.cn/sso", "/login")):
                        await self.session.save_auth_state()
                        await asyncio.sleep(1.2)
                        break
                    await asyncio.sleep(0.5)
        dismissed_entry = await self._dismiss_rules_popup(page)
        frame = await self._find_publish_frame(page)
        if frame is None:
            self.log("未找到 U校园 5.0 (course-v3) 内容 iframe")
            return False
        if await self._dismiss_rules_popup(page) or dismissed_entry:
            await asyncio.sleep(2.0)
            refreshed = await self._find_publish_frame(page)
            if refreshed is not None:
                frame = refreshed

        indices = await self._scoped_group_indices(
            frame,
            task_title=task_title,
            task_section=task_section,
            visible_only=visible_only,
            title_occurrence=title_occurrence,
        )
        if not indices and await self._dismiss_rules_popup(page):
            await asyncio.sleep(0.8)
            indices = await self._scoped_group_indices(
                frame,
                task_title=task_title,
                task_section=task_section,
                visible_only=visible_only,
                title_occurrence=title_occurrence,
            )
        if not indices:
            quiz_res = await self._solve_quiz_paper(
                page, frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            if quiz_res is not None:
                return quiz_res
            speaking_res = await self._solve_untyped_speaking_cards(
                frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            if speaking_res is not None:
                return speaking_res
            ok_read = await self._complete_browsing_or_media(
                page, frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            if not ok_read:
                self.log("当前任务范围内没有可作答的题目组")
            return ok_read

        groups = frame.locator("[data-ipublish-question-group-type]")
        handled = 0
        already_done = 0
        interactive = 0
        for idx in indices:
            if self.stop_event.is_set():
                return False
            await self._dismiss_rules_popup(page)
            group = groups.nth(idx)
            gtype = (await group.get_attribute("data-ipublish-question-group-type") or "").strip()
            if gtype == "rich_text_read_group":
                continue
            interactive += 1
            if await group.locator('button:has-text("重新作答"):visible, :text-is("重新作答"):visible').count() > 0:
                handled += 1
                already_done += 1
                continue

            await group.scroll_into_view_if_needed(timeout=6000)
            await asyncio.sleep(0.3)
            self.log(f"处理题目组: {gtype}")
            ok = await self._dispatch_group(frame, group, gtype)
            if ok:
                handled += 1
        if interactive == 0:
            quiz_res = await self._solve_quiz_paper(
                page, frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            if quiz_res is not None:
                return quiz_res
            speaking_res = await self._solve_untyped_speaking_cards(
                frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            if speaking_res is not None:
                return speaking_res
            return await self._complete_browsing_or_media(
                page, frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
        if already_done == interactive:
            self.log(f"本任务 {interactive} 个题目组均已提交过，继续补足本节阅读/音视频学习时长...")
            ok_hybrid = await self._complete_browsing_or_media(
                page, frame, task_title=task_title, task_section=task_section, title_occurrence=title_occurrence
            )
            return True if ok_hybrid or already_done == interactive else False
        self.log(f"任务处理完成，共完成 {handled}/{interactive} 个题目组")
        return handled == interactive

    async def process_selected_tasks(self, page, tasks: List[Dict[str, Any]], on_done: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        total = len(tasks)
        done_count = 0
        for idx, task in enumerate(tasks, 1):
            if self.stop_event.is_set():
                return
            title = task.get("title", "")
            section = task.get("section", "")
            occ = int(task.get("titleOccurrence", 0) or 0)
            self.log(f"[{idx}/{total}] {task.get('unit', '')} · {title}")
            dir_url = task.get("dirUrl") or ""
            task_ok = False
            for attempt in range(2):
                try:
                    await self._dismiss_rules_popup(page)
                    if dir_url and (attempt > 0 or (page.url or "").split("#")[0] != dir_url.split("#")[0]):
                        await page.goto(dir_url, wait_until="domcontentloaded", timeout=25000)
                    if await page.locator('[class*="unitTabScrollContainer"]').count() == 0:
                        try:
                            await page.wait_for_selector('[class*="unitTabScrollContainer"]', timeout=10000)
                        except Exception:
                            if dir_url:
                                await page.goto(dir_url, wait_until="domcontentloaded", timeout=25000)
                                await page.wait_for_selector('[class*="unitTabScrollContainer"]', timeout=15000)
                            else:
                                raise
                    u_tab = page.locator('[class*="unitTabScrollContainer"] > *').nth(int(task.get("unitIndex", 0)))
                    await u_tab.click()
                    await page.wait_for_timeout(800)
                    # Expand collapsed accordion headers inside the visible unit panel if any
                    await page.evaluate(r"""() => {
                        const hdrs = [...document.querySelectorAll('.ant-collapse-item:not(.ant-collapse-item-active) > .ant-collapse-header')]
                            .filter(el => el.getClientRects().length > 0);
                        for (const h of hdrs) { try { h.click(); } catch (_) {} }
                    }""")
                    await page.wait_for_timeout(350)
                    before_pages = list(page.context.pages)
                    # Match by exact (cleanSection, cleanTitle), then titleOccurrence, then visIdx
                    clicked = await page.evaluate(r"""([visIdx, expectedTitle, expectedSection, titleOccurrence]) => {
                        const clean = s => (s || '')
                            .replace(/必修|选修|不计分|非计分|计分/g, '')
                            .replace(/\b\d+\s*\/\s*\d+\b/g, '')
                            .replace(/\b\d+(?:\.\d+)?%/g, '')
                            .replace(/已完成|进行中|未开始|待完成|共\d+个任务/g, '')
                            .replace(/\s+/g, ' ')
                            .trim()
                            .toLowerCase();
                        const vis = [...document.querySelectorAll('[class*="taskItemInnerLayout"], [class*="nodeItemInnerLayout"]')]
                            .filter(el => el.getClientRects().length > 0);
                        const rows = vis.map((el, i) => {
                            const nEl = el.querySelector('[class*="taskTypeName"], [class*="nodeTypeName"]');
                            const rowTitle = clean(nEl ? nEl.innerText : el.innerText);
                            const path = [];
                            for (let p = el.parentElement; p; p = p.parentElement) {
                                const h = p.querySelector(':scope > .ant-collapse-header');
                                if (h) {
                                    const t = clean(h.innerText);
                                    if (t) path.unshift(t);
                                }
                            }
                            return { el, idx: i, title: rowTitle, section: path.join(' / ') };
                        });
                        const et = clean(expectedTitle);
                        const es = clean(expectedSection);
                        const sameTitle = rows.filter(r => r.title === et || (et && r.title.includes(et)));
                        let picked = null;
                        if (sameTitle.length && es) {
                            picked = sameTitle.find(r => r.section === es)
                                  || sameTitle.find(r => r.section.includes(es) || (r.section && es.includes(r.section)));
                        }
                        if (!picked && sameTitle.length && typeof titleOccurrence === 'number' && sameTitle[titleOccurrence]) {
                            picked = sameTitle[titleOccurrence];
                        }
                        if (!picked && rows[visIdx] && (!et || rows[visIdx].title.includes(et))) {
                            picked = rows[visIdx];
                        }
                        if (!picked && sameTitle.length) picked = sameTitle[0];
                        if (!picked) return false;
                        const nameEl = picked.el.querySelector('[class*="taskTypeName"], [class*="nodeTypeName"]') || picked.el;
                        nameEl.scrollIntoView({ block: 'center' });
                        nameEl.click();
                        return true;
                    }""", [int(task.get("domIndex", 0)), title, section, occ])
                    if not clicked:
                        self.log(f"未在目录中找到任务「{title}」，跳过")
                        break
                    await page.wait_for_timeout(1500)
                    new_pages = [p for p in page.context.pages if p not in before_pages]
                    target_page = new_pages[-1] if new_pages else page
                    ok = False
                    try:
                        ok = await self.solve_current_page(
                            target_page,
                            task_title=title,
                            task_section=section,
                            visible_only=False,
                            title_occurrence=occ,
                        )
                    finally:
                        if new_pages:
                            try:
                                await target_page.close()
                            except Exception:
                                pass
                    task_ok = bool(ok)
                    break
                except Exception as exc:
                    msg = str(exc)
                    is_transient = any(k in msg.lower() for k in ("frame was detached", "execution context was destroyed", "target page, context or browser has been closed"))
                    if attempt == 0 and is_transient and not self.stop_event.is_set():
                        self.log(f"页面上下文短暂重载（{msg[:80]}），正在自动重试当前任务...")
                        await asyncio.sleep(1.0)
                        continue
                    self.log(f"任务执行异常: {exc}")
                    break
            if task_ok:
                done_count += 1
                if callable(on_done):
                    on_done(task)
        self.log(f"本轮批量处理结束：本地确认完成 {done_count}/{total} 项")

    async def _dispatch_group(self, frame, group, gtype: str) -> bool:
        if gtype in ("single_choice_group", "multiple_choice_group", "multi_choice_group", "true_false_group", "evaluation_group"):
            return await self._solve_choice_group(frame, group, multiple=("multi" in gtype), is_evaluation=(gtype == "evaluation_group"))
        if gtype in ("fill_blanks_group", "fill_blanks_choice_group", "short_answer_group", "translation_group", "writing_group"):
            return await self._solve_input_group(frame, group)
        if gtype == "fill_blanks_dropdown_group":
            return await self._solve_dropdown_group(frame, group)
        if gtype == "text_match_group":
            return await self._solve_match_group(frame, group)
        if gtype == "sequence_group":
            return await self._solve_sequence_group(frame, group)
        if gtype == "multi_media_upload_group":
            return await self._solve_upload_group(frame, group)
        if gtype == "discussion_group":
            return await self._solve_discussion_group(frame, group)
        if gtype == "video_dubbing_group":
            if self.config.skip_record_mode in ("follow_aloud", "all"):
                self.log("按设置跳过视频配音题")
                return True
            return await self._solve_video_dubbing(frame, group)
        if gtype in ("oral_personal_state_group", "oral_sentence_scoop_group", "vocabulary_group"):
            if self.config.skip_record_mode == "all" or (self.config.skip_record_mode == "follow_aloud" and gtype == "vocabulary_group"):
                self.log(f"按设置跳过口语录音题: {gtype}")
                return True
            return await self._solve_record_group(frame, group, gtype)
        if gtype == "ai_oral_practice_group":
            if self.config.skip_record_mode == "all":
                self.log("按设置跳过 AI 实时口语对话")
                return True
            return await self._solve_ai_oral(frame, group)
        self.log(f"暂未适配题型: {gtype}")
        return False

    async def _collect_section_context(self, group, frame=None) -> str:
        """Walk backward across preceding blocks in the same section and optionally append blind-listening transcript."""
        text_ctx = ""
        try:
            text_ctx = await group.evaluate(r"""el => {
                const block = el.closest('[data-lexical-node-type="question-block"]') || el;
                const parts = [];
                let headingHits = 0;
                for (let p = block.previousElementSibling; p && parts.length < 32; p = p.previousElementSibling) {
                    const t = (p.innerText || '').replace(/\s+/g, ' ').trim();
                    if (!t) continue;
                    // Stop if we crossed into a completely different Part
                    if (/^Part\s+[IVX\d]+/i.test(t) && parts.length >= 2) break;
                    parts.unshift(t.slice(0, 900));
                    if (/^H[1-2]$/.test(p.tagName) && ++headingHits >= 3 && parts.length >= 6) break;
                }
                return parts.join('\n\n').slice(-4200);
            }""") or ""
        except Exception:
            text_ctx = ""

        if self.stt is not None and frame is not None:
            try:
                has_media = await group.evaluate(r"""el => {
                    if (el.querySelector('audio, video')) return true;
                    const block = el.closest('[data-lexical-node-type="question-block"]') || el;
                    for (let p = block.previousElementSibling, n = 0; p && n < 24; p = p.previousElementSibling, n++) {
                        if (p.querySelector && p.querySelector('audio, video')) return true;
                    }
                    return false;
                }""")
                if has_media and len(text_ctx) < 1200:
                    transcript = await self.stt.transcribe_for_scope(frame, group)
                    if transcript:
                        text_ctx = (text_ctx + f"\n\n【音视频转写原文】\n{transcript[:3000]}").strip()
            except Exception:
                pass
        return text_ctx

    async def _click_submit(self, frame, group) -> bool:
        page = group.page
        await self._dismiss_rules_popup(page)
        # Wait up to 8s if oral/dubbing AI scoring/upload is still in progress
        for _ in range(16):
            try:
                busy_txt = await group.evaluate("el => (el.innerText || '')") or ""
            except Exception:
                busy_txt = ""
            if not re.search(r"评阅中|评分中|上传中|识别中", busy_txt):
                break
            await asyncio.sleep(0.5)

        sel = (
            'button:has-text("提交"):visible, '
            '[role="button"]:has-text("提交"):visible, '
            '[class*="btns-submit"]:has-text("提交"):visible, '
            '[class*="submit"]:has-text("提交"):visible, '
            ':text-is("提交"):visible'
        )
        scopes_for_dialog = [sc for sc in (frame, page) if sc is not None]
        for submit_try in range(2):
            btn = group.locator(sel).first
            if await btn.count() == 0:
                if submit_try == 1:
                    self.log("已确认提交成功")
                    return True
                self.log("未找到可见「提交」按钮")
                return False
            try:
                disabled = await btn.is_disabled()
            except Exception:
                disabled = False
            if not disabled:
                try:
                    disabled = bool(await btn.evaluate(r"""el => {
                        const tgt = el.closest('button, [role="button"], [class*="submit"]') || el;
                        return !!(tgt.disabled || tgt.getAttribute('aria-disabled') === 'true' || /disabled/i.test(tgt.className || ''));
                    }"""))
                except Exception:
                    pass
            if disabled:
                if submit_try == 0:
                    await asyncio.sleep(2.0)
                    continue
                self.log("「提交」按钮当前不可点击（可能有小题未保存）")
                return False

            await btn.scroll_into_view_if_needed(timeout=6000)
            if submit_try == 1:
                try:
                    bb = await btn.bounding_box()
                    if bb:
                        await page.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
                    else:
                        await btn.click(timeout=6000)
                except Exception:
                    await btn.evaluate("el => (el.closest('button, [role=\"button\"], [class*=\"submit\"]') || el).click()")
            else:
                try:
                    await btn.click(timeout=6000)
                except Exception:
                    await btn.evaluate("el => (el.closest('button, [role=\"button\"], [class*=\"submit\"]') || el).click()")
            if submit_try == 0:
                self.log("已点击「提交」按钮，等待平台确认...")
            await asyncio.sleep(1.5)

            confirm_sel = (
                '.ant-modal-content:visible button:has-text("确定"), '
                '.ant-modal-content:visible button:has-text("确认"), '
                '.ant-modal-content:visible button:has-text("继续提交"), '
                '.ant-popconfirm:visible button:has-text("确定"), '
                '.ant-popconfirm:visible button:has-text("确认"), '
                '[role="dialog"]:visible button:has-text("确定"), '
                '[role="dialog"]:visible button:has-text("确认"), '
                '[role="dialog"]:visible button:has-text("提交")'
            )
            for sc in scopes_for_dialog:
                try:
                    cf = sc.locator(confirm_sel).first
                    if await cf.count() > 0 and await cf.is_visible():
                        await cf.click(timeout=4000)
                        await asyncio.sleep(1.2)
                        break
                except Exception:
                    pass

            for _ in range(10):
                if await group.locator('button:has-text("重新作答"):visible, :text-is("重新作答"):visible').count() > 0:
                    self.log("已确认提交成功")
                    return True
                if await group.locator(sel).count() == 0:
                    self.log("已确认提交成功")
                    return True
                await asyncio.sleep(0.5)

        toast = ""
        for sc in scopes_for_dialog:
            try:
                t = await sc.evaluate(r"""() => {
                    const m = document.querySelector('.ant-message-notice-content, .ant-notification-notice-message');
                    return m ? (m.innerText || '').trim() : '';
                }""") or ""
                if t:
                    toast = t
                    break
            except Exception:
                pass
        btn_info = ""
        try:
            btn_info = await group.locator(sel).first.evaluate(r"""el => {
                const t = el.closest('button, [role="button"], [class*="submit"]') || el;
                return `${t.tagName}.${(t.className || '').toString().slice(0, 40)} dis=${!!t.disabled} aria=${t.getAttribute('aria-disabled') || ''} pe=${getComputedStyle(t).pointerEvents}`;
            }""") or ""
        except Exception:
            pass
        self.log(f"点击「提交」后未确认提交状态（平台提示：{toast or '无'}；按钮：{btn_info or '无'}），请检查是否有未完成小题")
        return False

    async def _solve_choice_group(self, frame, group, multiple: bool = False, is_evaluation: bool = False) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过选择题组")
            return False
        ctx = await self._collect_section_context(group, frame=frame)
        q_data = await group.evaluate(r"""el => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const nodes = [...el.querySelectorAll('[data-question-id]')];
            return nodes.map((n, qi) => {
                const opts = [...n.querySelectorAll('[class*="strongItem"], div[class*="answer_option"], [role="radio"], [role="checkbox"], .ant-radio-wrapper, .ant-checkbox-wrapper')]
                    .filter(o => o.getBoundingClientRect().width > 0);
                const uniq = [], seen = new Set();
                for (const o of opts) {
                    const h = o.closest('label, [class*="answer_option"], [class*="strongItem"]') || o;
                    if (seen.has(h)) continue;
                    seen.add(h);
                    uniq.push(norm(h.innerText));
                }
                return { q: qi, stem: norm(n.innerText).slice(0, 600), options: uniq };
            });
        }""") or []
        if not q_data:
            return False
        prompt = (
            "你正在完成大学英语课程选择题。请结合本节上下文与题干，严格返回 JSON 数组（长度等于题目数）。\n"
            f"{'每项为选项下标数组如 [0, 2]' if multiple else '每项为整数选项下标（0开始）'}。只输出 JSON，不要解释。\n\n"
            f"本节上下文：\n{ctx[:3500]}\n\n题目：\n{json.dumps(q_data, ensure_ascii=False)}"
        )
        raw = await self.llm.ask(prompt)
        parsed = _extract_json_block(raw)
        if not isinstance(parsed, list):
            parsed = []
        if parsed and not is_evaluation and self.config.target_accuracy < 100:
            option_counts = [len(q.get("options") or []) for q in q_data]
            parsed, flipped = apply_accuracy_cap(parsed, option_counts, self.config.target_accuracy)
            if flipped > 0:
                self.log(f"已按目标正确率 {self.config.target_accuracy}% 受控调整 {flipped}/{len(q_data)} 道客观题")
        await self._dismiss_rules_popup(group.page)
        for qi, ans in enumerate(parsed):
            if qi >= len(q_data):
                break
            idxs = ans if isinstance(ans, list) else [ans]
            idxs = [int(x) for x in idxs if isinstance(x, (int, float)) or (isinstance(x, str) and x.isdigit())]
            await group.evaluate(r"""(el, payload) => {
                const [qIdx, choiceIdxs] = payload;
                const n = el.querySelectorAll('[data-question-id]')[qIdx];
                if (!n) return;
                const opts = [...n.querySelectorAll('[class*="strongItem"], div[class*="answer_option"], [role="radio"], [role="checkbox"], .ant-radio-wrapper, .ant-checkbox-wrapper')]
                    .filter(o => o.getBoundingClientRect().width > 0);
                const holders = [], seen = new Set();
                for (const o of opts) {
                    const h = o.closest('label, [class*="answer_option"], [class*="strongItem"]') || o;
                    if (seen.has(h)) continue;
                    seen.add(h);
                    holders.push(h);
                }
                for (const ci of choiceIdxs) {
                    if (holders[ci]) { holders[ci].scrollIntoView({ block: 'center' }); holders[ci].click(); }
                }
            }""", [qi, idxs])
            await asyncio.sleep(0.15)
        return await self._click_submit(frame, group)

    async def _solve_input_group(self, frame, group) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过填空/写作题组")
            return False
        inputs = group.locator(
            'input:not([type=file]):not([type=hidden]):not([readonly]):visible, '
            'textarea:not([readonly]):visible, '
            '[contenteditable="true"]:not([aria-readonly="true"]):visible'
        )
        cnt = await inputs.count()
        if cnt == 0:
            return False
        ctx = await self._collect_section_context(group, frame=frame)
        stem = ((await group.inner_text()) or "")[:2500]
        if cnt == 1:
            prompt = (
                "请结合本节前面的听力/阅读上下文，完整回答下面的英文简答/表格汇总题。\n"
                "要求：紧扣上下文主题与细节，语言自然清晰，直接输出纯英文答案正文（不要输出中文说明或 Markdown 代码块）：\n\n"
                f"【本节上下文】\n{ctx[:3500]}\n\n【本题要求】\n{stem}"
            )
            raw = (await self.llm.ask(prompt)).strip()
            answers = [raw] if raw else []
        else:
            prompt = (
                f"请结合本节上下文，按顺序完成以下 {cnt} 个英文填空/简答题。\n"
                f"严格返回长度为 {cnt} 的 JSON 字符串数组，不要输出解释：\n\n"
                f"【本节上下文】\n{ctx[:3500]}\n\n【题目】\n{stem}"
            )
            raw = await self.llm.ask(prompt)
            parsed = _extract_json_block(raw)
            answers = [str(x).strip() for x in parsed] if isinstance(parsed, list) else []
            if not answers:
                answers = [re.sub(r"^\d+[.、:：)\]]\s*", "", ln).strip() for ln in (raw or "").splitlines() if ln.strip()]

        await self._dismiss_rules_popup(group.page)
        filled = 0
        for i in range(min(cnt, len(answers))):
            val = answers[i]
            if not val:
                continue
            await self._dismiss_rules_popup(group.page)
            fld = inputs.nth(i)
            await fld.scroll_into_view_if_needed(timeout=6000)
            await fld.click(timeout=6000)
            try:
                await fld.fill(val, timeout=6000)
            except Exception:
                await fld.type(val, delay=3)
            filled += 1
        if filled == 0:
            return False
        return await self._click_submit(frame, group)

    async def _solve_dropdown_group(self, frame, group) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过下拉选词题组")
            return False
        ctx = await self._collect_section_context(group, frame=frame)
        native_selects = group.locator("select:visible")
        n_native = await native_selects.count()
        if n_native > 0:
            items = []
            for i in range(n_native):
                opts = await native_selects.nth(i).evaluate(
                    "el => [...el.options].map((o, j) => ({ idx: j, val: o.value, text: (o.innerText || '').trim() })).filter(x => x.text)"
                ) or []
                items.append({"blank": i, "options": [o["text"] for o in opts], "meta": opts})
            stem = ((await group.inner_text()) or "")[:2500]
            prompt = (
                f"请结合上下文完成以下 {len(items)} 处下拉完形填空，返回严格 JSON 整数数组（每项为选中选项在 options 中的 0 开始下标）。只输出 JSON：\n\n"
                f"【本节上下文】\n{ctx[:3000]}\n\n【题目】\n{stem}\n\n【下拉选项】\n"
                f"{json.dumps([{'blank': x['blank'], 'options': x['options']} for x in items], ensure_ascii=False)}"
            )
            parsed = _extract_json_block(await self.llm.ask(prompt))
            if not isinstance(parsed, list):
                return False
            for item, pick in zip(items, parsed):
                try:
                    pi = int(pick)
                    if 0 <= pi < len(item["meta"]):
                        await native_selects.nth(item["blank"]).select_option(item["meta"][pi]["val"])
                except Exception:
                    continue
            return await self._click_submit(frame, group)

        ant_selects = group.locator('.ant-select:visible, [role="combobox"]:visible')
        n_ant = await ant_selects.count()
        if n_ant == 0:
            return False
        items = []
        for i in range(n_ant):
            sel = ant_selects.nth(i)
            await sel.scroll_into_view_if_needed(timeout=6000)
            await sel.click(timeout=6000)
            await asyncio.sleep(0.35)
            opts = await frame.evaluate(r"""() => {
                const dd = [...document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden), [role="listbox"]')]
                    .find(d => d.getBoundingClientRect().height > 10);
                if (!dd) return [];
                return [...dd.querySelectorAll('.ant-select-item-option, [role="option"]')]
                    .map(o => (o.innerText || '').replace(/\s+/g, ' ').trim()).filter(Boolean);
            }""") or []
            items.append({"blank": i, "options": opts})
            try:
                await frame.page.keyboard.press("Escape")
            except Exception:
                pass
            await asyncio.sleep(0.15)

        stem = ((await group.inner_text()) or "")[:2500]
        prompt = (
            f"请结合上下文完成以下 {n_ant} 处下拉选词题，返回严格 JSON 整数数组（每项为选中选项在对应 options 中的 0 开始下标）。只输出 JSON：\n\n"
            f"【本节上下文】\n{ctx[:3000]}\n\n【题目】\n{stem}\n\n【下拉选项】\n{json.dumps(items, ensure_ascii=False)}"
        )
        parsed = _extract_json_block(await self.llm.ask(prompt))
        if not isinstance(parsed, list):
            return False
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
            await asyncio.sleep(0.35)
            clicked = await frame.evaluate(r"""optIdx => {
                const dd = [...document.querySelectorAll('.ant-select-dropdown:not(.ant-select-dropdown-hidden), [role="listbox"]')]
                    .find(d => d.getBoundingClientRect().height > 10);
                if (!dd) return false;
                const opts = [...dd.querySelectorAll('.ant-select-item-option, [role="option"]')];
                if (!opts[optIdx]) return false;
                opts[optIdx].scrollIntoView({ block: 'nearest' });
                opts[optIdx].click();
                return true;
            }""", pi)
            if not clicked:
                try:
                    await frame.page.keyboard.press("Escape")
                except Exception:
                    pass
            await asyncio.sleep(0.25)
        return await self._click_submit(frame, group)

    async def _solve_match_group(self, frame, group) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过连线配对题组")
            return False
        ctx = await self._collect_section_context(group, frame=frame)
        nodes = []
        for _ in range(12):
            nodes = await group.evaluate(r"""el => {
                const norm = s => (s || '').replace(/\s+/g, ' ').trim();
                const list = [...el.querySelectorAll('.react-flow__node')];
                if (!list.length) return [];
                return list.map((n, idx) => {
                    const h = n.querySelector('.react-flow__handle');
                    const r = n.getBoundingClientRect();
                    return {
                        index: idx,
                        id: n.getAttribute('data-id') || '',
                        side: h ? (h.getAttribute('data-handlepos') || '') : '',
                        cx: r.x + r.width / 2,
                        text: norm(n.innerText),
                    };
                });
            }""") or []
            if nodes and all(n.get("text") for n in nodes):
                break
            await asyncio.sleep(0.5)
        if not nodes:
            return False

        left_items = [n for n in nodes if n.get("side") == "right"]
        right_items = [n for n in nodes if n.get("side") == "left"]
        if not left_items or not right_items:
            xs = sorted(n["cx"] for n in nodes)
            mid_x = xs[len(xs) // 2]
            left_items = [n for n in nodes if n["cx"] <= mid_x]
            right_items = [n for n in nodes if n["cx"] > mid_x]
        if not left_items or not right_items:
            return False

        payload = {
            "left": [{"i": i, "text": it["text"]} for i, it in enumerate(left_items)],
            "right": [{"i": i, "text": it["text"]} for i, it in enumerate(right_items)],
        }
        prompt = (
            "请完成以下左右连线配对题，结合上下文返回严格 JSON 数组，每项格式为 {\"left\": 左下标, \"right\": 右下标}。只输出 JSON：\n\n"
            f"【本节上下文】\n{ctx[:2500]}\n\n【配对内容】\n{json.dumps(payload, ensure_ascii=False)}"
        )
        parsed = _extract_json_block(await self.llm.ask(prompt))
        if not isinstance(parsed, list):
            return False

        rf_nodes = group.locator(".react-flow__node")
        for pair in parsed:
            if not isinstance(pair, dict):
                continue
            li, ri = pair.get("left"), pair.get("right")
            if not (isinstance(li, int) and isinstance(ri, int)):
                continue
            if not (0 <= li < len(left_items) and 0 <= ri < len(right_items)):
                continue
            ln = rf_nodes.nth(int(left_items[li]["index"]))
            rn = rf_nodes.nth(int(right_items[ri]["index"]))
            lh = ln.locator(".react-flow__handle").first
            rh = rn.locator(".react-flow__handle").first
            lbox = await (lh if await lh.count() > 0 else ln).bounding_box()
            rbox = await (rh if await rh.count() > 0 else rn).bounding_box()
            if not lbox or not rbox:
                continue
            x1, y1 = lbox["x"] + lbox["width"] / 2, lbox["y"] + lbox["height"] / 2
            x2, y2 = rbox["x"] + rbox["width"] / 2, rbox["y"] + rbox["height"] / 2
            await frame.page.mouse.move(x1, y1)
            await frame.page.mouse.down()
            await frame.page.mouse.move(x2, y2, steps=12)
            await frame.page.mouse.up()
            await asyncio.sleep(0.3)
        return await self._click_submit(frame, group)

    async def _solve_sequence_group(self, frame, group) -> bool:
        if await group.locator('input:not([type=file]):not([type=hidden]):not([readonly]):visible').count() > 0:
            return await self._solve_input_group(frame, group)
        if await group.locator('.ant-select:visible, select:visible, [role="combobox"]:visible').count() > 0:
            return await self._solve_dropdown_group(frame, group)
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过排序题组")
            return False

        ctx = await self._collect_section_context(group, frame=frame)
        item_sel = '[draggable="true"]:visible, [data-rbd-draggable-id]:visible, [class*="sort"][class*="item"]:visible, [class*="sequence"][class*="item"]:visible, ul > li:visible'
        items_loc = group.locator(item_sel)
        n = await items_loc.count()
        if n < 2:
            return False
        orig_texts = []
        for i in range(n):
            orig_texts.append(" ".join(((await items_loc.nth(i).inner_text()) or "").split()).strip())

        prompt = (
            f"请结合上下文将下面 {n} 项按正确顺序排列，返回严格 JSON 整数数组（表示最终顺序中每个位置对应的原下标 0..{n - 1}）。只输出 JSON：\n\n"
            f"【本节上下文】\n{ctx[:2500]}\n\n【待排序列表】\n"
            + "\n".join(f"{i}: {t}" for i, t in enumerate(orig_texts))
        )
        parsed = _extract_json_block(await self.llm.ask(prompt))
        if not isinstance(parsed, list):
            return False
        target_order = [int(x) for x in parsed if isinstance(x, (int, float)) or (isinstance(x, str) and x.isdigit())]
        if len(target_order) != n or any(x < 0 or x >= n for x in target_order):
            return False

        for pos, orig_idx in enumerate(target_order):
            want_text = orig_texts[orig_idx]
            cur_idx = None
            for j in range(await items_loc.count()):
                t = " ".join(((await items_loc.nth(j).inner_text()) or "").split()).strip()
                if t == want_text:
                    cur_idx = j
                    break
            if cur_idx is None or cur_idx == pos:
                continue
            src_box = await items_loc.nth(cur_idx).bounding_box()
            dst_box = await items_loc.nth(pos).bounding_box()
            if not src_box or not dst_box:
                continue
            x1, y1 = src_box["x"] + src_box["width"] / 2, src_box["y"] + src_box["height"] / 2
            x2, y2 = dst_box["x"] + dst_box["width"] / 2, dst_box["y"] + dst_box["height"] / 2
            await frame.page.mouse.move(x1, y1)
            await frame.page.mouse.down()
            await frame.page.mouse.move(x2, y2, steps=12)
            await frame.page.mouse.up()
            await asyncio.sleep(0.35)
        return await self._click_submit(frame, group)

    async def _solve_upload_group(self, frame, group) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过附件上传题")
            return False
        # Walk backward across preceding Unit Project headings, instructions & rubric tables
        context_text = await group.evaluate(r"""el => {
            const block = el.closest('[data-lexical-node-type="question-block"]') || el;
            const parts = [];
            let hCount = 0;
            for (let p = block.previousElementSibling; p && parts.length < 24; p = p.previousElementSibling) {
                if (p.querySelector && p.querySelector('[data-ipublish-question-group-type]') && parts.length >= 6) break;
                const t = (p.innerText || '').trim();
                if (t) parts.unshift(t.slice(0, 700));
                if (/^H[1-2]$/.test(p.tagName) && ++hCount >= 2) break;
            }
            const selfTxt = (el.innerText || '').trim().slice(0, 800);
            if (selfTxt) parts.push(selfTxt);
            return parts.join('\n\n').slice(0, 3500);
        }""") or ""
        prompt = (
            "【附件上传任务】请根据下面的单元项目要求与评分标准，直接输出一段 120-180 词流畅、高质量的英文口头汇报/演讲稿。\n"
            "严格限制：绝对不要回复“请提供题目/材料”或任何元说明，直接输出英文正文：\n\n" + context_text
        )
        answer = await self.llm.ask(prompt)
        if not answer:
            return False
        ta = group.locator("textarea:not([readonly])").first
        if await ta.count() > 0 and await ta.is_visible():
            await ta.fill(answer[:1500])
        file_inputs = group.locator('input[type="file"]')
        for i in range(await file_inputs.count()):
            inp = file_inputs.nth(i)
            accept = (await inp.get_attribute("accept")) or ""
            path, desc = await create_attachment_file(answer, accept, tts_engine=self.tts)
            await inp.set_input_files(path)
            self.log(f"附件位 {i + 1}: 已上传 {desc}")
            await asyncio.sleep(1.5)
        return await self._click_submit(frame, group)

    async def _solve_discussion_group(self, frame, group) -> bool:
        if not self.llm.ready:
            self.log("未配置 AI 接口，跳过讨论区")
            return False
        nodes = group.locator("[data-question-id]")
        n_count = await nodes.count()
        scopes = [nodes.nth(i) for i in range(n_count)] if n_count else [group]
        ctx = await self._collect_section_context(group, frame=frame)

        posted = 0
        box_selectors = (
            '.ds-discussion-bottom-textarea-container textarea:visible, .ds-discussion-bottom textarea:visible',
            'textarea:not([readonly]):visible',
            '[contenteditable]:not([contenteditable="false"]):not([aria-readonly="true"]):visible, [role="textbox"]:not([aria-readonly="true"]):visible',
        )

        async def _find_comment_box(sr):
            for sel in box_selectors:
                cand = sr.locator(sel).first
                if await cand.count() > 0:
                    return cand
            return None
        opener_sel = (
            'button:has-text("评论"), button:has-text("讨论"), button:has-text("回复"), '
            ':text("我来评论"), :text("写评论"), :text("发表评论"), :text("说点什么"), :text("参与讨论"), '
            '[placeholder*="评论"], [data-placeholder*="评论"], [class*="comment-input"], [class*="editor-placeholder"]'
        )
        direct_pub_sel = (
            '.btns-submit button.submit-btn:visible, '
            '.ds-discussion-bottom button.submit-btn:visible, '
            '.btns-submit button:visible'
        )
        pub_sel = (
            'button:visible, '
            '[role="button"]:visible, '
            '[class*="btns-submit"]:visible, '
            '[class*="submit"]:visible'
        )

        async def _find_enabled_publish(root_loc, target_index: int = 0):
            # 1) Fast direct selector for bbs.unipus.cn (.ds-discussion-bottom / .btns-submit button.submit-btn)
            direct_cands = root_loc.locator(direct_pub_sel)
            d_cnt = await direct_cands.count()
            for k in range(d_cnt):
                el = direct_cands.nth(k)
                try:
                    ok = await el.evaluate(r"""n => {
                        const r = n.getBoundingClientRect();
                        if (r.width < 16 || r.height < 14) return false;
                        for (let p = n, d = 0; p && d < 4; p = p.parentElement, d++) {
                            if (p.disabled || p.getAttribute('aria-disabled') === 'true') return false;
                            if (/disabled/i.test(p.className || '')) return false;
                            if (getComputedStyle(p).pointerEvents === 'none') return false;
                        }
                        return true;
                    }""")
                    if ok:
                        return el
                except Exception:
                    continue

            # 2) Uncapped fallback across all buttons/submit controls in root_loc
            cands = root_loc.locator(pub_sel)
            cnt = await cands.count()
            valid = []
            for k in range(cnt):
                el = cands.nth(k)
                try:
                    ok = await el.evaluate(r"""n => {
                        if (n.querySelector('button, [role="button"]')) return false;
                        const txt = (n.innerText || '').replace(/\s+/g, '').trim();
                        if (!/^(发布|发表|发送|提交回复|发布评论)$/.test(txt)) return false;
                        const r = n.getBoundingClientRect();
                        if (r.width < 16 || r.height < 14) return false;
                        for (let p = n, d = 0; p && d < 4; p = p.parentElement, d++) {
                            if (p.disabled || p.getAttribute('aria-disabled') === 'true') return false;
                            if (/disabled/i.test(p.className || '')) return false;
                            if (getComputedStyle(p).pointerEvents === 'none') return false;
                        }
                        return true;
                    }""")
                    if ok:
                        valid.append(el)
                except Exception:
                    continue
            if not valid:
                return None
            return valid[target_index] if 0 <= target_index < len(valid) else valid[0]

        for idx, sc in enumerate(scopes, 1):
            if self.stop_event.is_set():
                return False
            await self._dismiss_rules_popup(frame.page)
            await sc.scroll_into_view_if_needed(timeout=6000)
            await asyncio.sleep(0.5)

            # Check if discussion editor sits inside a nested <iframe> (prefer bbs.unipus.cn)
            nested_frame = None
            ifr_sel = 'iframe[src*="bbs.unipus.cn"], iframe[src*="discuss"], iframe'
            ifr_loc = sc.locator(ifr_sel)
            if await ifr_loc.count() == 0:
                grp_ifrs = group.locator(ifr_sel)
                if await grp_ifrs.count() >= idx:
                    ifr_loc = grp_ifrs.nth(idx - 1)
            if await ifr_loc.count() > 0:
                handle = await ifr_loc.first.element_handle()
                if handle is not None:
                    for _ in range(10):
                        nested_frame = await handle.content_frame()
                        if nested_frame is not None:
                            try:
                                if await nested_frame.locator("body").count() > 0:
                                    break
                            except Exception:
                                pass
                        await asyncio.sleep(0.4)

            sc_text = ((await sc.inner_text()) or "").split("全部评论")[0]
            nf_text = ""
            if nested_frame is not None:
                try:
                    nf_text = ((await nested_frame.locator("body").inner_text()) or "").split("全部评论")[0]
                except Exception:
                    nf_text = ""
            stem_txt = (sc_text + ("\n" + nf_text if nf_text and nf_text not in sc_text else "")).strip()[:1400]

            prompt = (
                f"请结合本节上下文，用自然流畅的英文写一条 45-70 词的讨论区回复（不超过 400 字符，无 Markdown，无中文）：\n"
                f"【本节上下文】\n{ctx[:2200]}\n\n【讨论题】\n{stem_txt}"
            )
            reply = (await self.llm.ask(prompt)).strip()[:400]
            if not reply:
                continue

            # Restrict search to nested_frame/sc when multiple prompts exist so prompt 2 never grabs prompt 1
            search_roots = ([nested_frame] if nested_frame is not None else []) + ([sc] if n_count > 1 else [sc, group])
            active_root = None
            box = None
            for sr in search_roots:
                cand = await _find_comment_box(sr)
                if cand is not None:
                    box, active_root = cand, sr
                    break
                opener = sr.locator(opener_sel).first
                if await opener.count() > 0 and await opener.is_visible():
                    try:
                        await opener.click(timeout=5000)
                        await asyncio.sleep(0.5)
                        cand = await _find_comment_box(sr)
                        if cand is not None:
                            box, active_root = cand, sr
                            break
                    except Exception:
                        pass
                # Activate Lexical editor if aria-readonly="true" until clicked
                ro_ed = sr.locator('[contenteditable][aria-readonly="true"]:visible, [role="textbox"][aria-readonly="true"]:visible').first
                if await ro_ed.count() > 0:
                    try:
                        await ro_ed.click(timeout=4000)
                        await asyncio.sleep(0.4)
                        cand = await _find_comment_box(sr)
                        if cand is not None:
                            box, active_root = cand, sr
                            break
                    except Exception:
                        pass

            if box is None or active_root is None:
                self.log(f"讨论区第 {idx}/{len(scopes)} 处未找到可输入评论框（已排查嵌套 iframe），跳过")
                continue

            await box.scroll_into_view_if_needed(timeout=6000)
            await box.click(timeout=6000)
            try:
                await box.focus()
            except Exception:
                pass
            is_ce = bool(await box.evaluate("el => el.isContentEditable || el.getAttribute('role') === 'textbox'"))
            if not is_ce:
                try:
                    await box.fill(reply, timeout=6000)
                except Exception:
                    await box.press_sequentially(reply, delay=4)
            else:
                await box.press("Control+a")
                await box.press("Backspace")
                await box.press_sequentially(reply, delay=4)
            await asyncio.sleep(0.45)

            async def _locate_pub():
                roots = [active_root]
                if active_root is not sc:
                    roots.append(sc)
                for r in roots:
                    p = await _find_enabled_publish(r, 0)
                    if p is not None:
                        return p
                if active_root is not nested_frame:
                    p = await _find_enabled_publish(group, idx - 1)
                    if p is not None:
                        return p
                return None

            async def _read_counter_text() -> str:
                try:
                    return await active_root.locator(".ds-discussion-bottom-textarea-container").first.inner_text()
                except Exception:
                    return ""

            before_val = (await box.evaluate("el => ((el.value ?? el.innerText) || '').trim()")) or ""
            pub = await _locate_pub()
            counter_txt = await _read_counter_text()
            if len(before_val) < 10 or pub is None or re.search(r"^\s*0\s*/", counter_txt or ""):
                await box.click(timeout=4000)
                await box.press_sequentially(" ", delay=15)
                await box.press("Backspace")
                await asyncio.sleep(0.45)
                before_val = (await box.evaluate("el => ((el.value ?? el.innerText) || '').trim()")) or ""
                pub = await _locate_pub()
                counter_txt = await _read_counter_text()

            if len(before_val) < 10 or pub is None or re.search(r"^\s*0\s*/", counter_txt or ""):
                await box.click(timeout=4000)
                await box.press("Control+a")
                await box.press("Backspace")
                await box.press_sequentially(reply, delay=5)
                if not is_ce:
                    try:
                        await box.evaluate(r"""(el, val) => {
                            const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                            if (setter) setter.call(el, val);
                            else el.value = val;
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }""", reply)
                    except Exception:
                        pass
                await asyncio.sleep(0.45)
                before_val = (await box.evaluate("el => ((el.value ?? el.innerText) || '').trim()")) or ""
                pub = await _locate_pub()
                counter_txt = await _read_counter_text()

            if len(before_val) < 10:
                self.log(f"讨论区第 {idx}/{len(scopes)} 处输入框未能写入内容（当前长度={len(before_val)}, 计数={counter_txt.strip() or '无'}），跳过")
                return False

            if pub is None:
                try:
                    dbg_loc = active_root.locator("body") if active_root is nested_frame else active_root
                    dbg = await dbg_loc.evaluate(r"""el => [...el.querySelectorAll('button, [role="button"], [class*="submit"]')]
                        .slice(-8)
                        .map(n => `${n.tagName}.${(n.className || '').toString().slice(0, 35)}[dis=${!!n.disabled}]:${(n.innerText || '').replace(/\s+/g, '').slice(0, 12)}`)
                        .join(' | ')""")
                except Exception:
                    dbg = ""
                self.log(f"讨论区第 {idx}/{len(scopes)} 处未找到可用「发布」按钮（计数={counter_txt.strip() or '无'}, 候选: {dbg or '无'}）")
                return False

            async def _read_comments_state():
                check_roots = [active_root]
                if active_root is not sc:
                    check_roots.append(sc)
                if n_count <= 1 and group not in check_roots:
                    check_roots.append(group)
                for cr in check_roots:
                    try:
                        txt = await (cr.locator("body").inner_text() if cr is nested_frame else cr.inner_text()) or ""
                        if "全部评论" not in txt:
                            continue
                        tail = txt.split("全部评论", 1)[1]
                        m_cnt = re.search(r"^\s*[（(]\s*(\d+)\s*条?\s*[）)]", tail)
                        return (int(m_cnt.group(1)) if m_cnt else None), tail.strip()
                    except Exception:
                        continue
                return None, ""

            before_count, _ = await _read_comments_state()
            req_logs: List[str] = []
            post_logs: List[Dict[str, Any]] = []

            async def _capture_post_body(resp, entry: Dict[str, Any]):
                try:
                    body = await resp.text()
                    entry["body"] = (body or "").replace("\n", " ")[:160]
                except Exception:
                    pass

            def _on_req(req):
                try:
                    if req.method in ("POST", "PUT"):
                        req_logs.append(f"{req.method} {(req.url or '').split('?', 1)[0][-60:]}")
                except Exception:
                    pass

            def _on_resp(resp):
                try:
                    req = resp.request
                    if req.method in ("POST", "PUT"):
                        entry = {"method": req.method, "status": resp.status, "url": (resp.url or "").split("?", 1)[0][-60:], "body": ""}
                        post_logs.append(entry)
                        asyncio.create_task(_capture_post_body(resp, entry))
                except Exception:
                    pass

            frame.page.on("request", _on_req)
            frame.page.on("response", _on_resp)
            confirmed = False
            snippet = reply[:20]
            after_count = before_count
            last_val = before_val
            try:
                await pub.scroll_into_view_if_needed(timeout=6000)
                await pub.click(timeout=6000)

                for tick in range(20):
                    last_val = ((await box.evaluate("el => ((el.value ?? el.innerText) || '').trim()")) or "")
                    after_count, after_tail = await _read_comments_state()
                    has_2xx_post = any(200 <= int(p.get("status", 0)) < 300 for p in post_logs)
                    if before_count is not None and after_count is not None and after_count > before_count:
                        confirmed = True
                        break
                    if snippet and snippet in after_tail:
                        confirmed = True
                        break
                    if before_count is None and has_2xx_post and (not last_val or last_val == "我来评论"):
                        confirmed = True
                        break
                    if tick == 4 and not req_logs and (before_count is None or after_count == before_count):
                        try:
                            await pub.evaluate("el => el.click()")
                        except Exception:
                            pass
                    if tick == 8 and not req_logs and (before_count is None or after_count == before_count):
                        try:
                            bb = await pub.bounding_box()
                            if bb:
                                await frame.page.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
                        except Exception:
                            pass
                    await asyncio.sleep(0.4)
            finally:
                try:
                    frame.page.remove_listener("request", _on_req)
                except Exception:
                    pass
                try:
                    frame.page.remove_listener("response", _on_resp)
                except Exception:
                    pass

            if not confirmed:
                toast_msg = ""
                for sc_t in [r for r in (nested_frame, frame, frame.page) if r is not None]:
                    try:
                        tm = await sc_t.evaluate(r"""() => {
                            const m = document.querySelector('.ant-message-notice-content, .ant-notification-notice-message, .ual-bbs-ant-message-notice-content, [class*="toast"], [class*="message"]');
                            return m ? (m.innerText || '').trim() : '';
                        }""") or ""
                        if tm:
                            toast_msg = tm
                            break
                    except Exception:
                        pass
                post_summary = "; ".join(f"{p['status']} {p['url']}({p['body'][:60]})" for p in post_logs[-2:]) or ("; ".join(req_logs[-2:]) if req_logs else "无")
                try:
                    pub_desc = await pub.evaluate("n => `${n.tagName}.${(n.className || '').toString().slice(0, 40)} dis=${!!n.disabled}`")
                except Exception:
                    pub_desc = ""
                try:
                    box_desc = await box.evaluate("n => `${n.tagName}.${(n.className || '').toString().slice(0, 40)}`")
                except Exception:
                    box_desc = ""
                self.log(f"讨论区第 {idx}/{len(scopes)} 处未确认发布成功（评论数: {before_count}->{after_count}, 框余长={len(last_val)}, 计数={counter_txt.strip() or '无'}, 框={box_desc}, 按钮={pub_desc}, POST={post_summary}, 提示={toast_msg or '无'}）")
                return False
            await asyncio.sleep(1.5)
            self.log(f"讨论区第 {idx}/{len(scopes)} 处评论已确认发布{'（iframe 穿透）' if nested_frame is active_root else ''}")
            posted += 1
            await asyncio.sleep(0.6)
        if posted == len(scopes) and await group.locator('button:has-text("提交"):visible').count() > 0:
            return await self._click_submit(frame, group)
        return posted == len(scopes)

    async def _solve_video_dubbing(self, frame, group) -> bool:
        lines = await group.evaluate(r"""el => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const sels = ['[data-question-id]', '[class*="dubbing"][class*="item"]', '[class*="dialogue"][class*="item"]', '[class*="sentence"][class*="item"]'];
            let nodes = [];
            for (const s of sels) {
                const found = [...el.querySelectorAll(s)].filter(n => !n.querySelector(s) && norm(n.innerText).length >= 2);
                if (found.length >= 2) { nodes = found; break; }
            }
            if (!nodes.length) {
                const hdr = [...el.querySelectorAll('div,p,span')].find(n => norm(n.innerText) === '对话及作答');
                if (hdr && hdr.parentElement) {
                    const lists = [...hdr.parentElement.querySelectorAll('ul,ol,div')].filter(b => b !== hdr && !b.contains(hdr) && b.children.length >= 2);
                    lists.sort((a, b) => b.children.length - a.children.length);
                    if (lists.length) nodes = [...lists[0].children];
                }
            }
            return nodes.map((n, i) => ({
                index: i,
                text: norm(n.innerText),
                recorded: /\d+\s*分/.test(n.innerText || '') || !!n.querySelector('[class*="score"], [class*="done"]')
            })).filter(x => x.text.length >= 2);
        }""") or []
        if not lines:
            return False

        cleaned = [_clean_dubbing_text(ln["text"]) for ln in lines]
        self.log(f"视频配音：共 {len(lines)} 句，正在并发预合成 TTS...")
        await self.tts.prefetch([t for t, ln in zip(cleaned, lines) if t and not ln.get("recorded")], concurrency=4)
        await self._dismiss_rules_popup(frame.page)

        rec_btn = group.locator('[class*="answer_vd-record-btn"]:visible, [class*="i-record_record-wave-wrapper"]:visible').first
        for idx, (ln, spoken) in enumerate(zip(lines, cleaned)):
            if self.stop_event.is_set():
                return False
            if ln.get("recorded") or not spoken:
                continue
            _, audio = await self.tts.synthesize(spoken)
            if not audio:
                return False

            ok = False
            for retry in range(3):
                await self._dismiss_rules_popup(frame.page)
                # Select line by DOM index (never breaks on quotes in English text!)
                await group.evaluate(r"""(el, targetIdx) => {
                    const norm = s => (s || '').replace(/\s+/g, ' ').trim();
                    const sels = ['[data-question-id]', '[class*="dubbing"][class*="item"]', '[class*="dialogue"][class*="item"]', '[class*="sentence"][class*="item"]'];
                    let nodes = [];
                    for (const s of sels) {
                        const found = [...el.querySelectorAll(s)].filter(n => !n.querySelector(s) && norm(n.innerText).length >= 2);
                        if (found.length >= 2) { nodes = found; break; }
                    }
                    if (!nodes.length) {
                        const hdr = [...el.querySelectorAll('div,p,span')].find(n => norm(n.innerText) === '对话及作答');
                        if (hdr && hdr.parentElement) {
                            const lists = [...hdr.parentElement.querySelectorAll('ul,ol,div')].filter(b => b !== hdr && !b.contains(hdr) && b.children.length >= 2);
                            lists.sort((a, b) => b.children.length - a.children.length);
                            if (lists.length) nodes = [...lists[0].children];
                        }
                    }
                    if (nodes[targetIdx]) { nodes[targetIdx].scrollIntoView({ block: 'center' }); nodes[targetIdx].click(); }
                }""", idx)
                await asyncio.sleep(0.25)

                dur = await self.session.load_mic_audio(frame, audio)
                calls_before = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")
                await rec_btn.click()

                started = False
                for _ in range(25):
                    calls_now = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")
                    if calls_now > calls_before:
                        started = True
                        break
                    await asyncio.sleep(0.25)
                if not started:
                    if retry < 2:
                        await asyncio.sleep(1.2)
                        continue
                    self.log(f"第 {idx + 1} 句录音器未启动")
                    return False

                await asyncio.sleep(max(1.2, dur + 0.6))
                await rec_btn.click()
                await asyncio.sleep(0.45)
                ok = True
                break
            if not ok:
                return False
            self.log(f"[配音 {idx + 1}/{len(lines)}] {spoken[:50]}")
        return await self._click_submit(frame, group)

    async def _solve_record_group(self, frame, group, gtype: str) -> bool:
        if not self.tts.enabled:
            return False
        btn_sel = (
            '[class*="i-record_record-wave-wrapper"]:visible, '
            '[class*="oral-record"]:visible, '
            '[class*="re-record"]:visible, '
            '[class*="record-btn"]:visible, '
            ':text-is("点击开始"):visible, '
            ':text-is("开始录音"):visible, '
            ':text-is("开始作答"):visible, '
            'button:has-text("重录"):visible'
        )
        # Fast-check before synthesizing any LLM/TTS: if no visible record button exists in this group, exit immediately.
        if await group.locator(btn_sel).count() == 0:
            if gtype == "vocabulary_group":
                self.log("词汇学习卡无需录音，已浏览")
                return True
            self.log(f"{gtype} 当前无可见录音按钮，跳过")
            return False

        # Collect preceding section context ONCE so oral summaries & speaking responses stay 100% on-topic (90+ score!)
        section_ctx = await self._collect_section_context(group, frame=frame) if gtype == "oral_personal_state_group" else ""

        # Detect carousel-style oral group ("1 / 3" with "下一个" button) vs flat multi-item list
        is_carousel = await group.locator(':text("下一个"):visible').count() > 0
        if is_carousel:
            # Prefer exact slide counter adjacent to 上一个/下一个 so video timestamps (00:00 / 03:25) never collide
            total_steps = await group.evaluate(r"""el => {
                const nav = [...el.querySelectorAll('button, a, span, div')].find(n =>
                    n.children.length === 0 && /^(上一个|下一个)$/.test((n.innerText || '').trim()) && n.getBoundingClientRect().width > 0
                );
                const scope = nav ? (nav.closest('[class*="pager"], [class*="step"], [class*="header"], [class*="bar"]') || nav.parentElement) : null;
                const txt = scope ? (scope.innerText || '') : '';
                const m = txt.match(/(?<![:\d])(\d+)\s*\/\s*(\d+)(?![:\d])/);
                if (m) {
                    const cur = Number(m[1]), tot = Number(m[2]);
                    if (cur >= 1 && cur <= tot && tot <= 30) return tot;
                }
                return null;
            }""")
            if not total_steps:
                txt_hdr = (await group.inner_text()) or ""
                total_steps = _parse_carousel_total(txt_hdr) or 6
            recorded = 0
            for step in range(1, total_steps + 1):
                if self.stop_event.is_set():
                    return False
                await self._dismiss_rules_popup(frame.page)

                # Only treat as already recorded if "重录" is visible AND "点击开始/开始录音" is NOT visible
                in_view_saved = await group.evaluate(r"""el => {
                    const gr = el.getBoundingClientRect();
                    const inBox = n => {
                        const r = n.getBoundingClientRect();
                        return r.width > 0 && r.height > 0 && r.left >= gr.left - 8 && r.right <= gr.right + 8;
                    };
                    const texts = [...el.querySelectorAll('button, span, div, p')]
                        .filter(n => n.children.length === 0 && inBox(n))
                        .map(n => (n.innerText || '').trim());
                    const hasStart = texts.some(t => /^(点击开始|开始录音|开始作答)$/.test(t));
                    const hasRerecord = texts.some(t => t === '重录');
                    return hasRerecord && !hasStart;
                }""")
                if in_view_saved:
                    recorded += 1
                    self.log(f"口语第 {step}/{total_steps} 题已有录音，跳过重录")
                else:
                    saved_this = False
                    for attempt in range(2):
                        stem = await group.evaluate(r"""el => {
                            const gr = el.getBoundingClientRect();
                            const parts = [...el.querySelectorAll('p, div, span, h3, h4')].filter(n => {
                                if (n.children.length > 0) return false;
                                const r = n.getBoundingClientRect();
                                return r.width > 20 && r.height > 10 && r.left >= gr.left - 8 && r.right <= gr.right + 8;
                            }).map(n => (n.innerText || '').trim()).filter(Boolean);
                            return [...new Set(parts)].join(' ').slice(0, 1000);
                        }""") or ((await group.inner_text()) or "")[:1000]
                        if gtype == "oral_personal_state_group" and self.llm.ready and not re.search(r"释义|pronounce", stem, re.I):
                            spoken = await self.llm.ask(
                                "请结合本节前面的听力/阅读上下文，针对下面的口语题写一段 60-90 词紧扣材料细节、自然流畅适合朗读的英文口语稿（只输出纯英文正文，不要序号或中文）：\n\n"
                                f"【本节上下文】\n{section_ctx[:3000]}\n\n【口语题】\n{stem}"
                            )
                        elif gtype == "vocabulary_group" or re.search(r"释义|pronounce", stem, re.I):
                            spoken = _extract_vocab_word(stem)
                        else:
                            spoken = _clean_dubbing_text(stem)
                        if not (spoken or "").strip():
                            spoken = "One major challenge is maintaining regular communication despite busy schedules and distractions."
                        fmt, audio = await self.tts.synthesize(spoken)
                        if not audio:
                            self.log(f"口语第 {step}/{total_steps} 题 TTS 合成失败，跳过")
                            break
                        dur = await self.session.load_mic_audio(frame, audio)
                        self.log(f"口语第 {step}/{total_steps} 题 TTS 已就绪（{fmt}, 约 {dur:.1f}s），开始录音...")
                        await self._dismiss_rules_popup(frame.page)
                        calls_before = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")

                        clicked_start = await group.evaluate(r"""el => {
                            const gr = el.getBoundingClientRect();
                            const inBox = n => {
                                const r = n.getBoundingClientRect();
                                return r.width > 12 && r.height > 12 && r.left >= gr.left - 8 && r.right <= gr.right + 8;
                            };
                            const cap = [...el.querySelectorAll('button, span, div, p')].find(n =>
                                n.children.length === 0 && /^(点击开始|开始录音|开始作答)$/.test((n.innerText || '').trim()) && inBox(n)
                            );
                            if (cap) {
                                const prev = cap.previousElementSibling;
                                if (prev && inBox(prev) && prev.getBoundingClientRect().width >= 36) { prev.click(); return true; }
                                cap.click();
                                if (cap.parentElement) cap.parentElement.click();
                                return true;
                            }
                            const rec = [...el.querySelectorAll('[class*="oral-record"], [class*="record-btn"], [class*="i-record_record-wave-wrapper"]')].find(n => {
                                if (!inBox(n)) return false;
                                const txt = (n.parentElement ? n.parentElement.innerText : n.innerText) || '';
                                return !/回放/.test(txt);
                            });
                            if (rec) { rec.click(); return true; }
                            return false;
                        }""")
                        if not clicked_start:
                            self.log(f"口语第 {step}/{total_steps} 题未找到当前页「点击开始」按钮")
                            break

                        started = False
                        for _ in range(50):
                            calls_now = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")
                            if calls_now > calls_before:
                                started = True
                                break
                            await asyncio.sleep(0.3)
                        if started:
                            await asyncio.sleep(max(2.0, dur + 1.0))
                        else:
                            self.log(f"口语第 {step}/{total_steps} 题未检测到麦克风调用，按音频时长等待后结束")
                            await asyncio.sleep(max(3.0, dur + 1.0))

                        # Click ONLY the active stop button visually INSIDE group's rect (never off-screen Slide 1's 回放!)
                        await group.evaluate(r"""el => {
                            const gr = el.getBoundingClientRect();
                            const inBox = n => {
                                const r = n.getBoundingClientRect();
                                return r.width > 12 && r.height > 12 && r.left >= gr.left - 8 && r.right <= gr.right + 8;
                            };
                            const stopCap = [...el.querySelectorAll('button, span, div, p')].find(n =>
                                n.children.length === 0 && /^(点击结束|点击完成|点击停止|结束录音|停止录音|停止|完成录音|完成作答|结束作答|正在录音)$/.test((n.innerText || '').trim()) && inBox(n)
                            );
                            if (stopCap) {
                                const prev = stopCap.previousElementSibling;
                                if (prev && inBox(prev) && prev.getBoundingClientRect().width >= 36) { prev.click(); return true; }
                                stopCap.click();
                                if (stopCap.parentElement) stopCap.parentElement.click();
                                return true;
                            }
                            const wave = [...el.querySelectorAll('[class*="i-record_record-wave-wrapper"], [class*="stop"], [class*="oral-record"], [class*="record-btn"]')].find(n => {
                                if (!inBox(n)) return false;
                                const txt = (n.parentElement ? n.parentElement.innerText : n.innerText) || '';
                                return !/回放|重录/.test(txt);
                            });
                            if (wave) { wave.click(); return true; }
                            return false;
                        }""")

                        # Wait up to 20s for U校园 to upload/score and show "重录" INSIDE the active slide!
                        for _ in range(40):
                            saved_this = await group.evaluate(r"""el => {
                                const gr = el.getBoundingClientRect();
                                const inBox = n => {
                                    const r = n.getBoundingClientRect();
                                    return r.width > 0 && r.height > 0 && r.left >= gr.left - 8 && r.right <= gr.right + 8;
                                };
                                return [...el.querySelectorAll('button, span, div, p')].some(n =>
                                    n.children.length === 0 && (n.innerText || '').trim() === '重录' && inBox(n)
                                );
                            }""")
                            if saved_this:
                                break
                            await asyncio.sleep(0.5)
                        if saved_this:
                            break
                        if attempt == 0:
                            self.log(f"口语第 {step}/{total_steps} 题未检测到「重录」保存状态，重试一次...")
                    if saved_this:
                        recorded += 1
                        self.log(f"口语录音第 {step}/{total_steps} 题已确认保存")
                    else:
                        self.log(f"口语录音第 {step}/{total_steps} 题未能确认保存")

                if step < total_steps:
                    moved = await group.evaluate(r"""el => {
                        const nxt = [...el.querySelectorAll('button, a, span, div')].find(n =>
                            n.children.length === 0 && (n.innerText || '').trim() === '下一个' &&
                            n.getBoundingClientRect().width > 0
                        );
                        if (!nxt) return false;
                        const st = getComputedStyle(nxt);
                        if (nxt.disabled || st.pointerEvents === 'none' || Number(st.opacity) < 0.6 || /disabled/i.test(nxt.className || '')) return false;
                        nxt.click();
                        return true;
                    }""")
                    if not moved:
                        break
                    await asyncio.sleep(0.7)
            if recorded < total_steps:
                self.log(f"口语轮播题仅完成 {recorded}/{total_steps} 题，保留未完成状态")
                return False
            await asyncio.sleep(1.5)
            return await self._click_submit(frame, group)

        nodes = group.locator("[data-question-id]")
        n_count = await nodes.count()
        items = [nodes.nth(i) for i in range(n_count)] if n_count else [group]
        recorded = 0
        expected = 0
        for idx, item in enumerate(items, 1):
            if self.stop_event.is_set():
                return False
            # Already recorded only if "重录" is visible AND start button is NOT visible
            if await item.locator(':text-is("重录"):visible').count() > 0 and await item.locator(':text-is("点击开始"):visible, :text-is("开始录音"):visible, :text-is("开始作答"):visible').count() == 0:
                expected += 1
                recorded += 1
                self.log(f"口语第 {idx}/{len(items)} 题已有录音，跳过重录")
                continue
            btn = item.locator(btn_sel).first
            if await btn.count() == 0:
                continue
            expected += 1
            saved = False
            for attempt in range(2):
                stem = ((await item.inner_text()) or "")[:1000]
                if gtype == "oral_personal_state_group" and self.llm.ready:
                    spoken = await self.llm.ask(
                        "请结合本节前面的听力/阅读上下文，针对下面的口语题写一段 60-90 词紧扣材料细节、自然流畅适合朗读的英文口语稿（只输出纯英文正文，不要序号或中文）：\n\n"
                        f"【本节上下文】\n{section_ctx[:3000]}\n\n【口语题】\n{stem}"
                    )
                else:
                    spoken = _clean_dubbing_text(stem)
                if not (spoken or "").strip():
                    break
                fmt, audio = await self.tts.synthesize(spoken)
                if not audio:
                    break
                dur = await self.session.load_mic_audio(frame, audio)
                self.log(f"口语第 {idx}/{len(items)} 题 TTS 已就绪（{fmt}, 约 {dur:.1f}s），开始录音...")
                await self._dismiss_rules_popup(frame.page)
                calls_before = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")
                cur_btn = item.locator(btn_sel).first
                if await cur_btn.count() == 0:
                    break
                await cur_btn.scroll_into_view_if_needed(timeout=6000)
                await cur_btn.click(timeout=6000)
                if ((await cur_btn.inner_text()) or "").strip() in ("点击开始", "开始录音", "开始作答"):
                    await asyncio.sleep(0.35)
                    if await cur_btn.is_visible():
                        await cur_btn.evaluate(r"""el => {
                            const prev = el.previousElementSibling;
                            if (prev && prev.getBoundingClientRect().width >= 36) prev.click();
                            else if (el.parentElement) el.parentElement.click();
                        }""")
                for _ in range(50):
                    calls_now = await frame.evaluate("() => (window.__u5Mic && window.__u5Mic.calls) || 0")
                    if calls_now > calls_before:
                        break
                    await asyncio.sleep(0.3)
                await asyncio.sleep(max(2.0, dur + 1.0))
                await item.evaluate(r"""el => {
                    const stopCap = [...el.querySelectorAll('button, span, div, p')].find(n =>
                        n.children.length === 0 && /^(点击结束|点击完成|点击停止|结束录音|停止录音|停止|完成录音|完成作答|结束作答|正在录音)$/.test((n.innerText || '').trim()) &&
                        n.getBoundingClientRect().width > 0
                    );
                    if (stopCap) {
                        const prev = stopCap.previousElementSibling;
                        if (prev && prev.getBoundingClientRect().width >= 36) { prev.click(); return; }
                        stopCap.click(); return;
                    }
                    const w = [...el.querySelectorAll('[class*="i-record_record-wave-wrapper"], [class*="stop"], [class*="oral-record"]')].find(n => {
                        if (n.getBoundingClientRect().width <= 0) return false;
                        return !/回放|重录/.test((n.parentElement ? n.parentElement.innerText : n.innerText) || '');
                    });
                    if (w) w.click();
                }""")
                # Wait up to 20s for U校园 to upload/score and display "重录" BEFORE clicking submit!
                for _ in range(40):
                    if await item.locator(':text-is("重录"):visible').count() > 0:
                        saved = True
                        break
                    await asyncio.sleep(0.5)
                if saved:
                    break
                if attempt == 0:
                    self.log(f"口语第 {idx}/{len(items)} 题未检测到「重录」保存状态，重试一次...")
            if saved:
                recorded += 1
                self.log(f"口语录音第 {idx}/{len(items)} 题已确认保存")
            else:
                self.log(f"口语录音第 {idx}/{len(items)} 题未能确认保存")
        return (await self._click_submit(frame, group)) if (expected > 0 and recorded == expected) else False

    async def _solve_ai_oral(self, frame, group) -> bool:
        if not self.llm.ready or not self.tts.enabled:
            self.log("AI 口语对话需要大模型与 TTS，跳过")
            return False
        start_btn = group.locator('button:has-text("开始对话"), button:has-text("开始练习"), button:has-text("进入对话")').first
        if await start_btn.count() > 0 and await start_btn.is_visible():
            await start_btn.click()
            await asyncio.sleep(1.5)
        for turn in range(1, self.config.ai_oral_max_turns + 1):
            if self.stop_event.is_set():
                return False
            # Prefer open modal/drawer if dialogue opened in a dialog overlay
            modal = frame.locator('.ant-modal-content:visible, .ant-drawer-content:visible, [role="dialog"]:visible').last
            scope = modal if await modal.count() > 0 else group
            body = ((await scope.inner_text()) or "")[:2000]
            if any(k in body for k in ("查看报告", "评估报告", "对话结束", "已完成对话")):
                break
            reply = await self.llm.ask(f"你正在进行英文口语对话第 {turn} 轮，请用 1-2 句自然英文回复（仅输出英文）：\n{body}")
            _, audio = await self.tts.synthesize(reply)
            if audio:
                dur = await self.session.play_mic_now(frame, audio)
                if dur <= 0:
                    dur = await self.session.load_mic_audio(frame, audio)
                rec = scope.locator('[class*="record"], [class*="mic"], button:has-text("说话")').first
                if await rec.count() > 0 and await rec.is_visible():
                    await rec.click()
                    await asyncio.sleep(max(1.5, dur + 0.6))
                    await rec.click()
            await asyncio.sleep(2.5)
        modal = frame.locator('.ant-modal-content:visible, .ant-drawer-content:visible, [role="dialog"]:visible').last
        scope = modal if await modal.count() > 0 else group
        finish_btn = scope.locator('button:has-text("结束对话"), button:has-text("提交")').first
        if await finish_btn.count() > 0 and await finish_btn.is_visible():
            await finish_btn.click()
        return True
