from __future__ import annotations

import asyncio
import hashlib
import re
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List
from urllib.parse import urljoin, urlsplit

from .config import COVERS_DIR, HOME_URL, PORTAL_URL


def _download_cover_sync(url: str, base_url: str, cookie_header: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    COVERS_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:20]
    for ext in (".jpg", ".png", ".webp"):
        existing = COVERS_DIR / f"{digest}{ext}"
        if existing.is_file() and existing.stat().st_size > 100:
            return existing.resolve().as_uri()
    full_url = ("https:" + raw) if raw.startswith("//") else (raw if raw.startswith(("http://", "https://")) else urljoin(base_url, raw))
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://ucloud.unipus.cn/"}
    if cookie_header:
        headers["Cookie"] = cookie_header
    try:
        req = urllib.request.Request(full_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            data = resp.read()
            ctype = (resp.headers.get("Content-Type") or "").lower()
        if len(data) < 100:
            return ""
        ext = ".png" if "png" in ctype else ".webp" if "webp" in ctype else ".jpg"
        target = COVERS_DIR / f"{digest}{ext}"
        target.write_bytes(data)
        return target.resolve().as_uri()
    except Exception:
        return ""


SSO_LOGIN_URL = "https://uai.unipus.cn/sso/index.html?service=https%3A%2F%2Fucloud.unipus.cn%2Fhome"


def is_course_v2_url(url: str) -> bool:
    low = (url or "").lower()
    return ("ucontent.unipus.cn" in low) or ("course-v2:" in low) or ("_explorationpc_default" in low)


async def _is_authenticated(page) -> bool:
    """Verify real login status on ucloud.unipus.cn via API or DOM (not just URL)."""
    url = (page.url or "").lower()
    if "ucloud.unipus.cn" not in url or "sso" in url or "login" in url:
        return False
    try:
        return bool(await page.evaluate(r"""async () => {
            // If top-right "登录" button is still visible on /portal, user is NOT logged in.
            const loginBtns = [...document.querySelectorAll('a, button, div, span')].filter(el => {
                const t = (el.innerText || '').replace(/\s+/g, '').trim();
                const r = el.getBoundingClientRect();
                return t === '登录' && r.width > 20 && r.height > 16 && r.top < 120;
            });
            if (loginBtns.length > 0 && location.pathname.includes('/portal')) return false;
            try {
                const resp = await fetch('/api/account/user/info', { credentials: 'same-origin' });
                if (resp.ok) {
                    const body = await resp.json();
                    if (body && body.code === 1 && body.value && body.value.userInfo) return true;
                }
            } catch (_) {}
            return location.pathname.includes('/home') || location.pathname.includes('/app/');
        }"""))
    except Exception:
        return False


async def _accept_privacy_popups(page, log: Callable[[str], None]) -> bool:
    """Auto-check agreement boxes and click privacy/policy consent modal buttons if visible."""
    try:
        clicked = await page.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, '').trim();
            const isVis = el => {
                if (!el || !el.isConnected) return false;
                const st = getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 8 && r.height > 8;
            };
            // Check any visible unchecked consent checkboxes inside dialogs/modals or login form
            for (const cb of document.querySelectorAll('input[type="checkbox"]')) {
                if (!cb.checked && isVis(cb.parentElement || cb)) {
                    try { cb.click(); } catch (_) {}
                }
            }
            // Look for privacy/policy consent buttons inside modals/dialogs or overlays
            const dialogScopes = [...document.querySelectorAll(
                '.ant-modal-wrap:not([style*="display: none"]), .el-dialog__wrapper, [role="dialog"], [class*="modal"], [class*="popup"], [class*="privacy"], [class*="dialog"]'
            )].filter(isVis);
            const scopes = dialogScopes.length ? dialogScopes : [document.body];
            for (const sc of scopes) {
                const textAll = norm(sc.innerText || '');
                const looksLikePopup = /隐私|协议|政策|服务条款|知情同意|授权|温馨提示|不再提示|激活教程/.test(textAll);
                if (sc === document.body && !looksLikePopup) continue;
                for (const b of sc.querySelectorAll('button, a, [role="button"], [class*="btn"], div, span')) {
                    if (!isVis(b) || b.disabled || b.children.length > 2) continue;
                    const t = norm(b.innerText || '');
                    if (/^(同意并继续|同意并登录|同意|我已阅读并同意|确认同意|同意协议|接受|我知道了|知道了)$/.test(t)) {
                        const target = b.closest('button, a, [role="button"]') || b;
                        target.click();
                        return t;
                    }
                }
            }
            return '';
        }""")
        if clicked:
            log(f"已自动点击隐私/协议弹窗「{clicked}」")
            await page.wait_for_timeout(400)
            return True
    except Exception:
        pass
    return False


async def auto_fill_sso(page, username: str, password: str, log: Callable[[str], None]) -> bool:
    """Auto-fill UNIPUS 通行证 / SSO login form, check ALL consent checkboxes (including 协议), and click 登录."""
    url = (page.url or "").lower()
    if "sso" not in url and "login" not in url:
        return False
    if not (username and password):
        return False
    try:
        user_inp = page.locator('input[name="username"], input[placeholder*="账号"], input[placeholder*="手机"], input[placeholder*="邮箱"], input[type="text"]').first
        pwd_inp = page.locator('input[type="password"]').first
        if await user_inp.count() == 0 or await pwd_inp.count() == 0:
            return False
        if not (await user_inp.is_visible() and await pwd_inp.is_visible()):
            return False
        await user_inp.fill(username)
        await pwd_inp.fill(password)
        # Check EVERY visible unchecked checkbox (both "记住我" and "我已阅读并同意...")!
        cbs = page.locator('input[type="checkbox"]')
        for i in range(await cbs.count()):
            cb = cbs.nth(i)
            try:
                if not await cb.is_checked():
                    await cb.check(force=True)
            except Exception:
                try:
                    await cb.click(force=True)
                except Exception:
                    pass
        btn = page.locator('button[type="submit"], button:has-text("登"), .login-btn, input[type="submit"]').first
        if await btn.count() > 0 and await btn.is_visible():
            await btn.click()
            log("检测到 UNIPUS 通行证重新认证，已自动填写密码、勾选协议并点击登录...")
            return True
    except Exception:
        pass
    return False


async def ensure_logged_in(page, username: str, password: str, log: Callable[[str], None]) -> bool:
    """Open Unipus 5.0, verify real login state, auto-accept privacy popups, and fill SSO credentials."""
    log("正在连接 U校园 5.0...")
    await page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(1200)
    await _accept_privacy_popups(page, log)

    if await _is_authenticated(page):
        log("检测到有效登录会话，已直接登录 U校园 5.0")
        return True

    # If redirected to /portal (unauthenticated landing page), open SSO directly.
    url = (page.url or "").lower()
    if "sso" not in url and "login" not in url:
        log("当前未登录，正在跳转至 U校园统一登录页...")
        await page.goto(SSO_LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(800)

    filled_once = False
    for _ in range(180):
        await _accept_privacy_popups(page, log)
        if await _is_authenticated(page):
            log("U校园 5.0 登录成功！")
            return True

        url = (page.url or "").lower()
        if ("sso" in url or "login" in url) and username and password and not filled_once:
            if await auto_fill_sso(page, username, password, log):
                filled_once = True
        elif "ucloud.unipus.cn/portal" in url:
            # If user is still on unauthenticated portal, click top-right "登录"
            try:
                login_btn = page.get_by_text("登录", exact=True).first
                if await login_btn.count() > 0 and await login_btn.is_visible():
                    await login_btn.click()
            except Exception:
                pass
        await asyncio.sleep(1.0)
    log("等待登录超时，请检查账号密码或手动在浏览器中完成登录")
    return False


async def fetch_textbooks(page, log: Callable[[str], None]) -> List[Dict[str, Any]]:
    """Navigate to '我的课程' on U校园 5.0, extract all textbooks and cache covers concurrently."""
    url = (page.url or "").lower()
    if "ucloud.unipus.cn/home" not in url and "ucloud.unipus.cn/portal" not in url:
        await page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)

    await _accept_privacy_popups(page, log)
    try:
        nav = page.get_by_text("我的课程", exact=True).first
        if await nav.count() > 0 and await nav.is_visible():
            await nav.click()
    except Exception:
        pass

    await page.wait_for_timeout(1200)
    await _accept_privacy_popups(page, log)
    raw_books: List[Dict[str, Any]] = []
    for _ in range(16):
        raw_books = await page.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const sels = ['[class*="courseCard"]','[class*="course-card"]','[class*="bookCard"]','[class*="resourceCard"]','.ant-card'];
            let cards = [];
            for (const s of sels) {
                const found = [...document.querySelectorAll(s)].filter(e => !e.querySelector(s) && e.getBoundingClientRect().width > 80);
                if (found.length) { cards = found; break; }
            }
            const out = [], seen = new Set();
            cards.forEach((card, idx) => {
                const titleEl = card.querySelector('[class*="courseName"],[class*="bookName"],[class*="title"],[class*="name"],h3,h4');
                const title = norm(titleEl ? (titleEl.getAttribute('title') || titleEl.innerText) : (card.innerText || '').split('\n')[0]);
                if (!title || title.length < 2) return;
                // Pick the LARGEST non-badge image inside the card (skip small corner tags like "AI数字教材").
                const imgs = [...card.querySelectorAll('img')].filter(i => {
                    const r = i.getBoundingClientRect();
                    const meta = ((i.alt || '') + ' ' + (i.className || '') + ' ' + (i.src || '')).toLowerCase();
                    if (/(avatar|logo|icon|badge|tag|label|mark|qr)/.test(meta)) return false;
                    return r.width >= 80 && r.height >= 60;
                });
                imgs.sort((a, b) => {
                    const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
                    return (rb.width * rb.height) - (ra.width * ra.height);
                });
                const img = imgs[0] || null;
                const coverUrl = img ? (img.currentSrc || img.getAttribute('src') || '') : '';
                const prog = ((card.innerText || '').match(/(\d{1,3}(?:\.\d+)?%)/) || [])[1] || '';
                const a = card.tagName === 'A' ? card : card.querySelector('a[href]');
                const key = title.toLowerCase() + '|' + coverUrl;
                if (seen.has(key)) return;
                seen.add(key);
                out.push({ domIndex: idx, title, progress: prog, coverUrl, url: a ? a.href : '' });
            });
            return out;
        }""") or []
        if raw_books:
            break
        await page.wait_for_timeout(500)

    cookies = await page.context.cookies()
    cookie_header = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
    base_url = page.url or HOME_URL

    cover_uris = await asyncio.gather(*(
        asyncio.to_thread(_download_cover_sync, b.get("coverUrl", ""), base_url, cookie_header)
        for b in raw_books
    ))

    books = []
    for idx, (b, uri) in enumerate(zip(raw_books, cover_uris)):
        books.append({
            "id": f"book-{idx}",
            "domIndex": b["domIndex"],
            "title": b["title"],
            "progress": b.get("progress", ""),
            "coverPath": uri,
            "url": b.get("url", ""),
        })
    log(f"已读取 {len(books)} 本教材（并发缓存 {sum(1 for x in cover_uris if x)} 张封面）")
    return books


async def open_textbook(page, book: Dict[str, Any], log: Callable[[str], None]):
    """Open textbook directory and return the active Page (handles new tabs & intermediate course pages)."""
    await _accept_privacy_popups(page, log)
    title = (book.get("title") or "").strip()

    async def _check_nav(before_url: str, before_pages: list):
        for _ in range(10):
            new_pages = [p for p in page.context.pages if p not in before_pages]
            if new_pages:
                p = new_pages[-1]
                await p.wait_for_load_state("domcontentloaded")
                return p, True
            if (page.url or "") != before_url or await page.locator('[class*="unitTabScrollContainer"]').count() > 0:
                return page, True
            await page.wait_for_timeout(300)
        return page, False

    if book.get("url"):
        await page.goto(book["url"], wait_until="domcontentloaded", timeout=30000)
    else:
        cur_low = (page.url or "").lower()
        if "ucloud.unipus.cn" not in cur_low or "resource-detail" in cur_low:
            await page.goto(HOME_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1000)
            await _accept_privacy_popups(page, log)
        # Ensure we are on "我的课程" so all textbooks (not just the rotating carousel on /home) are visible.
        if "/home" in (page.url or "").lower():
            try:
                my_c = page.get_by_text("我的课程", exact=True).first
                if await my_c.count() > 0 and await my_c.is_visible():
                    await my_c.click()
                    await page.wait_for_timeout(1200)
            except Exception:
                pass
        navigated = False
        for step in range(2):
            if step == 1:
                try:
                    my_c = page.get_by_text("我的课程", exact=True).first
                    if await my_c.count() > 0 and await my_c.is_visible():
                        await my_c.click()
                        await page.wait_for_timeout(1200)
                except Exception:
                    pass
            before_url = page.url or ""
            before_pages = list(page.context.pages)
            try:
                loc = page.get_by_text(title, exact=False).first
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.scroll_into_view_if_needed()
                    await loc.click()
                    page, navigated = await _check_nav(before_url, before_pages)
                    if navigated:
                        break
            except Exception:
                pass

            # Fallback: click the card wrapper via mouse coordinates
            before_url = page.url or ""
            before_pages = list(page.context.pages)
            box = await page.evaluate(r"""([targetTitle, domIdx]) => {
                const norm = s => (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
                const sels = ['[class*="courseCard"]','[class*="course-card"]','[class*="bookCard"]','[class*="resourceCard"]','.ant-card'];
                let cards = [];
                for (const s of sels) {
                    const f = [...document.querySelectorAll(s)].filter(e => !e.querySelector(s) && e.getBoundingClientRect().width > 80);
                    if (f.length) { cards = f; break; }
                }
                const card = cards.find(c => norm(c.innerText).includes(norm(targetTitle))) || cards[domIdx];
                if (!card) return null;
                card.scrollIntoView({ block: 'center' });
                const r = card.getBoundingClientRect();
                return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
            }""", [title, int(book.get("domIndex", 0))])
            if box:
                await page.mouse.click(box["x"], box["y"])
                page, navigated = await _check_nav(before_url, before_pages)
                if navigated:
                    break

        if not navigated:
            raise RuntimeError(f"未能点开教材「{title}」（仍停留在 {page.url}），请先在浏览器中点进「我的课程」或手动打开教材后再扫描")

    # Wait for unit directory (course-v3) or courseware player (course-v2).
    for step in range(18):
        if is_course_v2_url(page.url or ""):
            await _dismiss_onboarding_tour(page, log)
            log(f"已进入教材（course-v2 引擎）：{title}")
            return page
        await _accept_privacy_popups(page, log)
        if await page.locator('[class*="unitTabScrollContainer"]').count() > 0:
            log(f"已进入教材目录（course-v3 引擎）：{title}")
            return page
        if step in (3, 7):
            try:
                btn = page.locator('button:has-text("进入学习"), button:has-text("开始学习"), button:has-text("继续学习"), a:has-text("进入学习")').first
                if await btn.count() > 0 and await btn.is_visible():
                    before_pages = list(page.context.pages)
                    await btn.click()
                    await page.wait_for_timeout(1200)
                    new_pages = [p for p in page.context.pages if p not in before_pages]
                    if new_pages:
                        page = new_pages[-1]
                        await page.wait_for_load_state("domcontentloaded")
            except Exception:
                pass
        await page.wait_for_timeout(500)

    log(f"已跳转到教材页面（{page.url}）")
    return page


async def _dismiss_onboarding_tour(page, log: Callable[[str], None]) -> int:
    """Silently dismiss overlay onboarding tooltips ('我知道了'/'跳过') strictly inside modal/guide overlays."""
    steps = 0
    for _ in range(8):
        clicked = await page.evaluate(r"""() => {
            const norm = s => (s || '').replace(/\s+/g, '').trim();
            const isVis = el => {
                if (!el || !el.isConnected) return false;
                const st = getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 16 && r.height > 14 && r.width < 280 && r.height < 80;
            };
            const overlays = [...document.querySelectorAll(
                '.ant-modal-wrap:not([style*="display: none"]), .ant-popover:not(.ant-popover-hidden), [role="dialog"], [class*="guide"], [class*="tour"], [class*="introjs"], [class*="driver"], [class*="modal"]'
            )].filter(el => {
                const st = getComputedStyle(el);
                const r = el.getBoundingClientRect();
                return st.display !== 'none' && st.visibility !== 'hidden' && r.width > 40 && r.height > 30;
            });
            for (const ov of overlays) {
                for (const b of ov.querySelectorAll('button, a, [role="button"], span, div')) {
                    if (!isVis(b) || b.disabled || b.children.length > 2) continue;
                    const t = norm(b.innerText || '');
                    if (/^(我知道了|知道了|跳过引导|跳过|不再提示)$/.test(t)) {
                        (b.closest('button, a, [role="button"]') || b).click();
                        return t;
                    }
                }
            }
            return '';
        }""")
        if not clicked:
            break
        steps += 1
        await page.wait_for_timeout(250)
    if steps:
        log(f"已自动关闭新手引导/提示弹窗（{steps} 步）")
    return steps


async def scan_course_v2_units(page, log: Callable[[str], None]) -> List[Dict[str, Any]]:
    """Scan all units & tasks from a Unipus course-v2 (ucontent.unipus.cn) page via API discovery or DOM sidebar."""
    await _dismiss_onboarding_tour(page, log)
    await page.wait_for_timeout(800)

    cur_url = page.url or ""
    base_url = cur_url.split("#", 1)[0]
    m_cid = re.search(r"#/(course-v2:[^/]+)", cur_url)
    course_key = m_cid.group(1) if m_cid else ""

    # Mode 1: Fast course tree extraction via ucontent authenticated API (discovered from live network or standard path)
    api_tasks = await page.evaluate(r"""async ([courseKey, baseUrl]) => {
        const clean = s => (s || '').replace(/\s+/g, ' ').trim();
        const urls = [];
        try {
            for (const e of performance.getEntriesByType('resource')) {
                const u = e.name || '';
                if (/ucontent\.unipus\.cn\/course\/api\//i.test(u) && /(default|tree|catalog|outline|courseware|structure)/i.test(u)) {
                    urls.push(u);
                }
            }
        } catch (_) {}
        if (courseKey) {
            urls.push(`https://ucontent.unipus.cn/course/api/course/${encodeURIComponent(courseKey)}/default/`);
            urls.push(`https://ucontent.unipus.cn/course/api/course/${courseKey}/default/`);
        }
        const seenUrls = new Set();
        let treeData = null;
        for (const u of urls) {
            if (!u || seenUrls.has(u)) continue;
            seenUrls.add(u);
            try {
                const resp = await fetch(u, { credentials: 'include' });
                if (!resp.ok) continue;
                const js = await resp.json();
                const body = js && (js.course || js.data || js.result || js);
                if (body && (Array.isArray(body.units) || Array.isArray(body.children) || Array.isArray(body.chapters))) {
                    treeData = body;
                    break;
                }
            } catch (_) {}
        }
        if (!treeData) return [];

        // Try loading progress map from performance entries if available
        const progressMap = {};
        try {
            const pUrls = performance.getEntriesByType('resource')
                .map(e => e.name || '')
                .filter(u => /ucontent\.unipus\.cn\/course\/api\//i.test(u) && /progress/i.test(u));
            for (const pu of pUrls.slice(0, 3)) {
                try {
                    const pr = await fetch(pu, { credentials: 'include' });
                    if (!pr.ok) continue;
                    const pj = await pr.json();
                    const pdata = pj && (pj.rt && pj.rt.units ? pj.rt.units : (pj.data || pj.units || pj));
                    if (pdata && typeof pdata === 'object') {
                        const walkP = (obj) => {
                            if (!obj || typeof obj !== 'object') return;
                            if (Array.isArray(obj)) { obj.forEach(walkP); return; }
                            for (const [k, v] of Object.entries(obj)) {
                                if (v && typeof v === 'object') {
                                    if (typeof v.state === 'number' || typeof v.status === 'number' || typeof v.finished === 'boolean') {
                                        progressMap[k] = v;
                                    }
                                    walkP(v);
                                }
                            }
                        };
                        walkP(pdata);
                    }
                } catch (_) {}
            }
        } catch (_) {}

        const units = treeData.units || treeData.children || treeData.chapters || [];
        const out = [];
        const collectLeaves = (node, unitName, uIdx, pathNames, idPath) => {
            if (!node || typeof node !== 'object') return;
            const nid = node.url || node.id || node.code || '';
            const nextIds = nid ? [...idPath, nid] : idPath;
            const title = clean(node.name || node.title || node.display_name || '');
            const kids = node.children || node.nodes || node.sections || node.items || [];
            if (Array.isArray(kids) && kids.length > 0) {
                const nextPath = title ? [...pathNames, title] : pathNames;
                for (const k of kids) collectLeaves(k, unitName, uIdx, nextPath, nextIds);
                return;
            }
            if (!title) return;
            const pInfo = progressMap[nid] || {};
            let status = 'unknown', statusText = '待确认';
            if (pInfo.state === 1 || pInfo.status === 2 || pInfo.finished === true || node.finished === true) {
                status = 'done'; statusText = '已完成';
            } else if (pInfo.state === 0 || pInfo.status === 1) {
                status = 'doing'; statusText = '进行中';
            } else if (pInfo.state === -1 || pInfo.status === 0) {
                status = 'todo'; statusText = '未开始';
            }
            const req = Boolean(node.required || node.is_required || node.must || node.score_required);
            const route = (courseKey && nextIds.length) ? `${baseUrl}#/${courseKey}/courseware/${nextIds.join('/')}` : '';
            out.push({
                unit: unitName,
                unitIndex: uIdx,
                section: pathNames.join(' / ') || '课程任务',
                title,
                required: req,
                status,
                statusText,
                taskUrl: route,
            });
        };

        units.forEach((u, uIdx) => {
            const rawName = clean(u.name || u.title || '');
            const m = rawName.match(/unit\s*(\d+)/i);
            const unitName = m ? `Unit ${m[1]}` : (rawName || `Unit ${uIdx + 1}`);
            const uid = u.url || u.id || u.code || '';
            const kids = u.children || u.nodes || u.sections || u.items || [];
            if (Array.isArray(kids) && kids.length) {
                for (const k of kids) collectLeaves(k, unitName, uIdx, [], uid ? [uid] : []);
            } else if (rawName) {
                collectLeaves(u, unitName, uIdx, [], []);
            }
        });
        return out;
    }""", [course_key, base_url]) or []

    # Mode 2: Universal Left Sidebar DOM Fallback if API JSON was not directly available
    if not api_tasks:
        # Try opening sidebar if collapsed
        try:
            toggle = page.locator('[class*="collapse-btn"], [class*="fold"], [class*="menu-trigger"], button:has-text("目录")').first
            if await toggle.count() > 0 and await toggle.is_visible():
                box = await toggle.bounding_box()
                if box and box["x"] < 120:
                    await toggle.click()
                    await page.wait_for_timeout(500)
        except Exception:
            pass

        api_tasks = await page.evaluate(r"""() => {
            const clean = s => (s || '').replace(/\s+/g, ' ').trim();
            const sidebar = document.querySelector('[class*="pc-slider-menu"],[class*="slider-menu"],[class*="pc-menu"],[class*="courseware-menu"],aside,.ant-menu');
            if (!sidebar) return [];
            const out = [];
            let curUnit = 'Unit 1';
            let curSection = '课程任务';
            let uIdx = 0;
            const seen = new Set();
            const items = [...sidebar.querySelectorAll('li, a, [class*="menu-item"], [class*="node-item"], [class*="task-item"]')];
            for (const el of items) {
                const r = el.getBoundingClientRect();
                if (r.width < 20 || r.height < 14 || r.left > 420) continue;
                const txt = clean(el.innerText);
                if (!txt || txt.length > 140) continue;
                const um = txt.match(/^unit\s*(\d+)/i);
                if (um) {
                    curUnit = `Unit ${um[1]}`;
                    uIdx = Math.max(0, Number(um[1]) - 1);
                    continue;
                }
                if (el.querySelector('ul, [class*="submenu"], [class*="children"]')) {
                    const firstLine = txt.split('\n')[0].trim();
                    if (firstLine && firstLine.length < 60) curSection = firstLine;
                    continue;
                }
                const key = `${curUnit}|${txt}`;
                if (seen.has(key)) continue;
                seen.add(key);
                const cls = ((el.className || '') + ' ' + (el.innerHTML || '')).toLowerCase();
                const done = /(complete|finish|done|passed|success|check-circle)/.test(cls);
                const req = /必修|required/.test(txt + ' ' + cls);
                const href = el.tagName === 'A' ? (el.getAttribute('href') || '') : '';
                out.push({
                    unit: curUnit,
                    unitIndex: uIdx,
                    section: curSection,
                    title: txt.replace(/必修|选修/g, '').trim(),
                    required: req,
                    status: done ? 'done' : 'unknown',
                    statusText: done ? '已完成' : '待确认',
                    taskUrl: href.startsWith('#') ? (location.href.split('#')[0] + href) : href,
                });
            }
            return out;
        }""") or []

    tasks: List[Dict[str, Any]] = []
    v2_occ_counters: Dict[str, Dict[str, int]] = {}
    for idx, t in enumerate(api_tasks):
        gr = t.get("graded") or "unknown"
        u_name = t.get("unit") or "Unit 1"
        t_title = t.get("title") or f"任务 {idx + 1}"
        norm_key = " ".join(t_title.split()).casefold()
        u_occ = v2_occ_counters.setdefault(u_name, {})
        occ = u_occ.get(norm_key, 0)
        u_occ[norm_key] = occ + 1
        raw_sec = t.get("section") or "课程任务"
        clean_sec = re.sub(r"\b\d+\s*/\s*\d+\b|\b\d+(?:\.\d+)?%|已完成|进行中|未开始|待完成|共\d+个任务", "", raw_sec)
        clean_sec = " ".join(clean_sec.split()).strip() or "课程任务"
        tasks.append({
            "id": f"task-{idx}",
            "engine": "course-v2",
            "unit": u_name,
            "unitIndex": int(t.get("unitIndex", 0)),
            "section": clean_sec,
            "title": t_title,
            "titleOccurrence": occ,
            "required": bool(t.get("required", False)),
            "graded": gr,
            "gradedText": "计分" if gr == "yes" else ("不计分" if gr == "no" else ""),
            "status": t.get("status") or "unknown",
            "statusText": t.get("statusText") or "待确认",
            "domIndex": idx,
            "dirUrl": cur_url,
            "taskUrl": t.get("taskUrl") or "",
        })

    unit_count = len(set(t["unit"] for t in tasks))
    if tasks:
        done_c = sum(1 for t in tasks if t["status"] == "done")
        todo_c = sum(1 for t in tasks if t["status"] == "todo")
        doing_c = sum(1 for t in tasks if t["status"] == "doing")
        unk_c = sum(1 for t in tasks if t["status"] == "unknown")
        log(f"course-v2 扫描完成：{unit_count} 个单元，共 {len(tasks)} 项任务（已完成 {done_c} / 进行中 {doing_c} / 未开始 {todo_c} / 待确认 {unk_c}）")
    else:
        log("course-v2 页面暂未解析到目录项（可先在浏览器展开左侧目录后重试扫描，或直接使用「处理当前页」）")
    return tasks


async def scan_units(page, log: Callable[[str], None], _allow_retry: bool = True) -> List[Dict[str, Any]]:
    """Scan all units on either Unipus 5.0 course-v3 directory or course-v2 (ucontent) player."""
    if is_course_v2_url(page.url or "") and await page.locator('[class*="unitTabScrollContainer"]').count() == 0:
        return await scan_course_v2_units(page, log)
    await page.wait_for_selector('[class*="unitTabScrollContainer"]', timeout=10000)
    unit_tabs = page.locator('[class*="unitTabScrollContainer"] > *')
    count = await unit_tabs.count()
    tasks: List[Dict[str, Any]] = []
    dir_url = page.url

    for u_idx in range(count):
        tab = unit_tabs.nth(u_idx)
        label = " ".join(((await tab.inner_text()) or "").split()).strip()
        m = re.search(r"unit\s*(\d+)", label, re.I)
        unit_name = f"Unit {m.group(1)}" if m else (label or f"Unit {u_idx + 1}")
        await tab.click()
        # Wait for task items AND status text hydration (up to 3.5s)
        for _ in range(14):
            hydrated = await page.evaluate(r"""() => {
                const items = [...document.querySelectorAll('[class*="taskItemInnerLayout"],[class*="nodeItemInnerLayout"]')].filter(e => e.getClientRects().length);
                return items.some(e => {
                    const st = e.querySelector('[class*="nodePassStateTip"]');
                    return st && (st.innerText || '').trim().length > 0;
                });
            }""")
            if hydrated:
                break
            await page.wait_for_timeout(250)

        unit_tasks = await page.evaluate(r"""async () => {
            const clean = s => (s || '').replace(/\s+/g, ' ').trim();
            // Fast, non-destructive lookup from already-loaded study-record / grade-rule performance entries if available
            const gradeMap = {};
            try {
                const urls = performance.getEntriesByType('resource')
                    .map(e => e.name || '')
                    .filter(u => /ucloud\.unipus\.cn|ucontent\.unipus\.cn/i.test(u) && /(record|grade|score|study|rule)/i.test(u));
                for (const u of urls.slice(0, 3)) {
                    try {
                        const ctrl = new AbortController();
                        const tm = setTimeout(() => ctrl.abort(), 800);
                        const resp = await fetch(u, { credentials: 'include', signal: ctrl.signal });
                        clearTimeout(tm);
                        if (!resp.ok) continue;
                        const js = await resp.json();
                        const walk = (obj) => {
                            if (!obj || typeof obj !== 'object') return;
                            if (Array.isArray(obj)) { obj.forEach(walk); return; }
                            const nm = clean(obj.nodeName || obj.title || obj.name || '');
                            if (nm && (typeof obj.isScore === 'boolean' || typeof obj.scored === 'boolean' || typeof obj.scoreFlag === 'number')) {
                                const yes = obj.isScore === true || obj.scored === true || obj.scoreFlag === 1;
                                const no = obj.isScore === false || obj.scored === false || obj.scoreFlag === 0;
                                if (yes) gradeMap[nm] = 'yes';
                                else if (no) gradeMap[nm] = 'no';
                            }
                            Object.values(obj).forEach(walk);
                        };
                        walk(js);
                    } catch (_) {}
                }
            } catch (_) {}

            return [...document.querySelectorAll('[class*="taskItemInnerLayout"],[class*="nodeItemInnerLayout"]')]
                .filter(el => el.getClientRects().length)
                .map((el, idx) => {
                    const name = clean((el.querySelector('[class*="taskTypeName"],[class*="nodeTypeName"]') || {}).innerText);
                    const statusText = clean((el.querySelector('[class*="nodePassStateTip"]') || {}).innerText);
                    const required = !!el.querySelector('[class*="taskRequireIcon"],[class*="nodeRequireIcon"]');
                    const path = [];
                    const headerTexts = [];
                    for (let p = el.parentElement; p; p = p.parentElement) {
                        const h = p.querySelector(':scope > .ant-collapse-header');
                        if (h) {
                            const rawH = clean(h.innerText);
                            if (rawH) headerTexts.push(rawH);
                            const t = rawH
                                .replace(/必修|选修|不计分|非计分|计分/g, '')
                                .replace(/\b\d+\s*\/\s*\d+\b/g, '')
                                .replace(/\b\d+(?:\.\d+)?%/g, '')
                                .replace(/已完成|进行中|未开始|待完成|共\d+个任务/g, '')
                                .replace(/\s+/g, ' ')
                                .trim();
                            if (t) path.unshift(t);
                        }
                    }
                    const rowBlob = clean(el.innerText || '') + ' ' + headerTexts.join(' ');
                    let graded = 'unknown';
                    if (/不计分|非计分/.test(rowBlob)) graded = 'no';
                    else if (/计分/.test(rowBlob) || el.querySelector('[class*="score"], [class*="grade"]')) graded = 'yes';
                    else if (gradeMap[name]) graded = gradeMap[name];
                    return { domIndex: idx, title: name, statusText, required, graded, section: path.join(' / ') };
                })
                .filter(t => t.title);
        }""") or []

        occ_counter: Dict[str, int] = {}
        for t in unit_tasks:
            st = t["statusText"]
            status = "done" if any(k in st for k in ("已完成", "完成", "通过", "满分")) else (
                "doing" if any(k in st for k in ("进行中", "未完成", "继续")) else (
                "todo" if any(k in st for k in ("未开始", "未学习", "未做")) else "unknown"
            ))
            gr = t.get("graded") or "unknown"
            norm_title = " ".join((t["title"] or "").split()).casefold()
            occ = occ_counter.get(norm_title, 0)
            occ_counter[norm_title] = occ + 1
            tasks.append({
                "id": f"task-{len(tasks)}",
                "engine": "course-v3",
                "unit": unit_name,
                "unitIndex": u_idx,
                "section": t["section"] or "课程任务",
                "title": t["title"],
                "titleOccurrence": occ,
                "required": bool(t["required"]),
                "graded": gr,
                "gradedText": "计分" if gr == "yes" else ("不计分" if gr == "no" else ""),
                "status": status,
                "statusText": st or "待确认",
                "domIndex": t["domIndex"],
                "dirUrl": dir_url,
            })

    unknown_c = sum(1 for t in tasks if t["status"] == "unknown")
    if _allow_retry and tasks and unknown_c > 0:
        log(f"首次扫描仍有 {unknown_c}/{len(tasks)} 项待确认，自动复扫一次...")
        await page.wait_for_timeout(600)
        return await scan_units(page, log, _allow_retry=False)

    done_c = sum(1 for t in tasks if t["status"] == "done")
    todo_c = sum(1 for t in tasks if t["status"] == "todo")
    doing_c = sum(1 for t in tasks if t["status"] == "doing")
    log(f"扫描完成：{count} 个单元，共 {len(tasks)} 项任务（已完成 {done_c} / 进行中 {doing_c} / 未开始 {todo_c} / 待确认 {unknown_c}）")
    return tasks
