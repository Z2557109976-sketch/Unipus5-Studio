from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .config import AppConfig


def strip_subtitle_markup(raw: str) -> str:
    """Strip WEBVTT/SRT headers, cue numbers, timestamps, and inline tags into clean prose."""
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    lines: List[str] = []
    ts_re = re.compile(r"^\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}.*$")
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.upper().startswith("WEBVTT") or s.startswith(("NOTE ", "STYLE", "REGION", "Kind:", "Language:")):
            continue
        if s.isdigit():
            continue
        if ts_re.match(s):
            continue
        s = re.sub(r"<[^>]+>", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            lines.append(s)
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _find_ffmpeg() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found:
        return found
    local_dir = Path.home() / "AppData" / "Local" / "ffmpeg"
    if local_dir.is_dir():
        for exe in local_dir.glob("**/ffmpeg.exe"):
            if exe.is_file():
                return str(exe)
    return None


def _download_media_sync(url: str, base_url: str, cookie_header: str, suffix: str = ".bin", max_bytes: int = 40 * 1024 * 1024) -> Optional[Path]:
    full = ("https:" + url) if url.startswith("//") else (url if url.startswith(("http://", "https://")) else urljoin(base_url, url))
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://ucontent.unipus.cn/"}
    if cookie_header:
        headers["Cookie"] = cookie_header
    fd, tmp_name = tempfile.mkstemp(prefix="u5_stt_", suffix=suffix)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        req = urllib.request.Request(full, headers=headers)
        with urllib.request.urlopen(req, timeout=25.0) as resp:
            total = 0
            with tmp_path.open("wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("media exceeds max_bytes limit")
                    fh.write(chunk)
        if total < 256:
            tmp_path.unlink(missing_ok=True)
            return None
        return tmp_path
    except Exception:
        tmp_path.unlink(missing_ok=True)
        return None


def _download_text_sync(url: str, base_url: str, cookie_header: str) -> str:
    full = ("https:" + url) if url.startswith("//") else (url if url.startswith(("http://", "https://")) else urljoin(base_url, url))
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://ucontent.unipus.cn/"}
    if cookie_header:
        headers["Cookie"] = cookie_header
    try:
        req = urllib.request.Request(full, headers=headers)
        with urllib.request.urlopen(req, timeout=15.0) as resp:
            data = resp.read(2 * 1024 * 1024)
        return data.decode("utf-8", errors="replace")
    except Exception:
        return ""


def _convert_to_compact_mp3_sync(src_path: Path, ffmpeg_path: str) -> Path:
    out_path = src_path.with_name(src_path.stem + "_mono16k.mp3")
    subprocess.run(
        [ffmpeg_path, "-y", "-i", str(src_path), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "32k", str(out_path)],
        check=True,
        capture_output=True,
        timeout=90,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return out_path


class AsyncAudioTranscriber:
    """Three-tier clean-room audio/video transcriber for blind listening tasks."""

    def __init__(self, config: AppConfig, log: Callable[[str], None]):
        self.config = config
        self.log = log
        self._cache: Dict[str, str] = {}
        self._local_model: Any = None
        self._local_backend: str = ""

    @staticmethod
    def _cookie_header_and_base(frame_or_page) -> Tuple[Any, str]:
        page = getattr(frame_or_page, "page", None) or frame_or_page
        base = ""
        try:
            base = frame_or_page.url or getattr(page, "url", "") or "https://ucontent.unipus.cn/"
        except Exception:
            base = "https://ucontent.unipus.cn/"
        return page, base

    async def _get_cookie_header(self, page) -> str:
        try:
            cookies = await page.context.cookies()
            return "; ".join(f"{c['name']}={c['value']}" for c in cookies)
        except Exception:
            return ""

    def _cloud_stt_creds(self) -> Optional[Tuple[str, str, str]]:
        stt_url = (self.config.stt_base_url or "").strip()
        stt_key = (self.config.stt_api_key or "").strip() or (self.config.api_key or "").strip()
        stt_model = (self.config.stt_model or "").strip() or "whisper-1"
        if stt_url and stt_key:
            return stt_key, stt_url, stt_model
        main_url = (self.config.base_url or "").strip()
        main_key = (self.config.api_key or "").strip()
        low = main_url.lower()
        if main_key and any(host in low for host in ("openai.com", "groq.com", "siliconflow.cn")):
            return main_key, main_url, (self.config.stt_model or "").strip() or "whisper-1"
        return None

    async def _transcribe_cloud(self, audio_path: Path, creds: Tuple[str, str, str]) -> str:
        stt_key, stt_url, stt_model = creds
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=stt_key, base_url=stt_url, timeout=45.0, max_retries=0)
            with audio_path.open("rb") as f:
                resp = await client.audio.transcriptions.create(model=stt_model, file=f)
            text = getattr(resp, "text", None)
            if text is None and isinstance(resp, dict):
                text = resp.get("text")
            if text is None:
                text = str(resp)
            return " ".join(str(text).split()).strip()
        except Exception:
            return ""

    def _transcribe_local_sync(self, audio_path: Path) -> str:
        ffmpeg_path = _find_ffmpeg()
        if ffmpeg_path:
            ffmpeg_dir = str(Path(ffmpeg_path).parent)
            cur_path = os.environ.get("PATH", "")
            if ffmpeg_dir not in cur_path.split(os.pathsep):
                os.environ["PATH"] = ffmpeg_dir + os.pathsep + cur_path

        has_fw = importlib.util.find_spec("faster_whisper") is not None
        has_wh = importlib.util.find_spec("whisper") is not None
        if not has_fw and not has_wh:
            return ""

        try:
            if has_fw:
                if self._local_backend != "faster_whisper" or self._local_model is None:
                    from faster_whisper import WhisperModel
                    self._local_model = WhisperModel("base", device="auto", compute_type="int8")
                    self._local_backend = "faster_whisper"
                segments, _ = self._local_model.transcribe(str(audio_path))
                return " ".join(s.text.strip() for s in segments if getattr(s, "text", "").strip()).strip()
            if has_wh:
                if self._local_backend != "whisper" or self._local_model is None:
                    import whisper
                    self._local_model = whisper.load_model("base")
                    self._local_backend = "whisper"
                res = self._local_model.transcribe(str(audio_path))
                return " ".join(str((res or {}).get("text") or "").split()).strip()
        except Exception:
            return ""
        return ""

    async def _extract_dom_info(self, frame_or_page, scope_locator=None) -> Dict[str, Any]:
        js_for_el = r"""el => {
            const norm = s => (s || '').replace(/\s+/g, ' ').trim();
            const containers = [el];
            const block = el.closest ? (el.closest('[data-lexical-node-type="question-block"]') || el) : el;
            for (let p = block.previousElementSibling, n = 0; p && n < 24; p = p.previousElementSibling, n++) {
                const pt = norm(p.innerText || '');
                if (/^Part\s+[IVX\d]+/i.test(pt) && n >= 2) break;
                containers.unshift(p);
            }
            const transcripts = [], trackUrls = [], mediaUrls = [];
            const seenT = new Set(), seenTrk = new Set(), seenMed = new Set();
            for (const c of containers) {
                for (const tn of c.querySelectorAll('[class*="transcript"], [class*="subtitle"], [class*="caption"], [class*="audio-script"]')) {
                    const txt = norm(tn.innerText || tn.textContent || '');
                    if (txt.length >= 20 && !seenT.has(txt)) { seenT.add(txt); transcripts.push(txt); }
                }
                for (const tr of c.querySelectorAll('track')) {
                    const src = (tr.src || tr.getAttribute('src') || '').trim();
                    if (src && !src.startsWith('blob:') && !seenTrk.has(src)) { seenTrk.add(src); trackUrls.push(src); }
                }
                for (const m of c.querySelectorAll('audio, video')) {
                    const srcEl = m.querySelector('source');
                    const u = (m.currentSrc || m.src || (srcEl && srcEl.src) || '').trim();
                    if (u && !u.startsWith('blob:') && !seenMed.has(u)) {
                        seenMed.add(u);
                        mediaUrls.push({ url: u, tag: m.tagName.toLowerCase() });
                    }
                }
            }
            return { transcripts, trackUrls: trackUrls.slice(0, 2), mediaUrls: mediaUrls.slice(0, 2) };
        }"""
        try:
            if scope_locator is not None:
                return (await scope_locator.evaluate(js_for_el)) or {}
            return (await frame_or_page.evaluate(r"""() => {
                const norm = s => (s || '').replace(/\s+/g, ' ').trim();
                const transcripts = [], trackUrls = [], mediaUrls = [];
                const seenT = new Set(), seenTrk = new Set(), seenMed = new Set();
                for (const tn of document.querySelectorAll('[class*="transcript"], [class*="subtitle"], [class*="caption"], [class*="audio-script"]')) {
                    const txt = norm(tn.innerText || tn.textContent || '');
                    if (txt.length >= 20 && !seenT.has(txt)) { seenT.add(txt); transcripts.push(txt); }
                }
                for (const tr of document.querySelectorAll('track')) {
                    const src = (tr.src || tr.getAttribute('src') || '').trim();
                    if (src && !src.startsWith('blob:') && !seenTrk.has(src)) { seenTrk.add(src); trackUrls.push(src); }
                }
                for (const m of document.querySelectorAll('audio, video')) {
                    const srcEl = m.querySelector('source');
                    const u = (m.currentSrc || m.src || (srcEl && srcEl.src) || '').trim();
                    if (u && !u.startsWith('blob:') && !seenMed.has(u)) {
                        seenMed.add(u);
                        mediaUrls.push({ url: u, tag: m.tagName.toLowerCase() });
                    }
                }
                return { transcripts, trackUrls: trackUrls.slice(0, 2), mediaUrls: mediaUrls.slice(0, 2) };
            }""")) or {}
        except Exception:
            return {}

    async def transcribe_for_scope(self, frame_or_page, scope_locator=None) -> str:
        """Extract or transcribe audio/video speech for blind listening tasks."""
        if not self.config.stt_enabled:
            return ""
        try:
            info = await self._extract_dom_info(frame_or_page, scope_locator)
            page, base_url = self._cookie_header_and_base(frame_or_page)
            cookie_header = await self._get_cookie_header(page)

            # Tier 0a: DOM transcript nodes
            dom_transcripts = [t for t in (info.get("transcripts") or []) if t]
            if dom_transcripts:
                return "\n".join(dom_transcripts)[:4000]

            # Tier 0b: <track> subtitle files
            track_texts: List[str] = []
            for turl in info.get("trackUrls") or []:
                raw_sub = await asyncio.to_thread(_download_text_sync, turl, base_url, cookie_header)
                cleaned = strip_subtitle_markup(raw_sub)
                if cleaned:
                    track_texts.append(cleaned)
            if track_texts:
                return "\n".join(track_texts)[:4000]

            media_items = info.get("mediaUrls") or []
            if not media_items:
                return ""

            creds = self._cloud_stt_creds()
            has_local = (
                importlib.util.find_spec("faster_whisper") is not None
                or importlib.util.find_spec("whisper") is not None
            )

            results: List[str] = []
            for item in media_items[:2]:
                murl = (item.get("url") or "").strip()
                mtag = (item.get("tag") or "").lower()
                if not murl:
                    continue
                cache_key = hashlib.sha1(murl.encode("utf-8", errors="ignore")).hexdigest()
                if cache_key in self._cache:
                    if self._cache[cache_key]:
                        results.append(self._cache[cache_key])
                    continue

                if creds is None and not has_local:
                    continue

                ext = Path(murl.split("?")[0].split("#")[0]).suffix.lower()
                if ext not in (".mp3", ".wav", ".m4a", ".ogg", ".webm", ".mp4"):
                    ext = ".mp4" if mtag == "video" else ".mp3"

                raw_path: Optional[Path] = None
                mp3_path: Optional[Path] = None
                try:
                    raw_path = await asyncio.to_thread(_download_media_sync, murl, base_url, cookie_header, ext)
                    if raw_path is None:
                        continue

                    upload_path = raw_path
                    if ext in (".mp4", ".webm", ".mov", ".mkv") or raw_path.stat().st_size > 10 * 1024 * 1024:
                        ffmpeg_path = _find_ffmpeg()
                        if ffmpeg_path:
                            try:
                                mp3_path = await asyncio.to_thread(_convert_to_compact_mp3_sync, raw_path, ffmpeg_path)
                                if mp3_path.is_file() and mp3_path.stat().st_size > 128:
                                    upload_path = mp3_path
                            except Exception:
                                pass

                    transcript = ""
                    if creds is not None:
                        transcript = await self._transcribe_cloud(upload_path, creds)
                    if not transcript and has_local:
                        transcript = await asyncio.to_thread(self._transcribe_local_sync, upload_path)

                    self._cache[cache_key] = transcript
                    if transcript:
                        self.log(f"盲听音频已转写原文（{len(transcript)} 字）")
                        results.append(transcript)
                finally:
                    if raw_path is not None:
                        raw_path.unlink(missing_ok=True)
                    if mp3_path is not None:
                        mp3_path.unlink(missing_ok=True)

            return "\n".join(results)[:4000]
        except Exception:
            return ""
