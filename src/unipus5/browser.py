from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Optional

from .config import AppConfig, CACHE_DIR

# Injected into every page and iframe before site JS runs via Playwright add_init_script.
# Supports both per-turn getUserMedia() and persistent WebRTC/WebSocket streams via playNow().
VIRTUAL_MIC_INIT_JS = r"""
(() => {
  if (window.__u5Mic) return;
  const md = navigator.mediaDevices || (navigator.mediaDevices = {});
  const api = { ctx: null, buf: null, dest: null, pad: 0.7, calls: 0, dur: 0 };
  const getCtx = () => {
    const c = api.ctx || (api.ctx = new AudioContext());
    try { c.resume(); } catch (_) {}
    return c;
  };
  const makePadded = (ctx, srcBuf, padSec) => {
    const sr = srcBuf.sampleRate;
    const padFrames = Math.round((padSec || 0) * sr);
    const total = srcBuf.length + padFrames;
    const out = ctx.createBuffer(srcBuf.numberOfChannels, total, sr);
    for (let ch = 0; ch < srcBuf.numberOfChannels; ch++) {
      out.getChannelData(ch).set(srcBuf.getChannelData(ch), padFrames);
    }
    return out;
  };
  api.loadBase64 = async (b64, padSec = 0.7) => {
    const ctx = getCtx();
    const bin = atob(b64);
    const u8 = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    api.buf = await ctx.decodeAudioData(u8.buffer);
    api.pad = padSec;
    api.dur = api.buf.duration + padSec;
    return { ok: true, dur: api.dur };
  };
  api.playNow = async (b64, padSec = 0.35) => {
    if (b64) await api.loadBase64(b64, padSec);
    if (!api.dest || !api.buf) return { ok: false, dur: 0 };
    const ctx = getCtx();
    const padded = makePadded(ctx, api.buf, padSec);
    const src = ctx.createBufferSource();
    src.buffer = padded;
    src.connect(api.dest);
    src.start();
    api.dur = padded.duration;
    return { ok: true, dur: padded.duration };
  };
  md.getUserMedia = async () => {
    const ctx = getCtx();
    const dest = ctx.createMediaStreamDestination();
    api.dest = dest;
    api.calls += 1;
    if (api.buf) {
      const padded = makePadded(ctx, api.buf, api.pad);
      const src = ctx.createBufferSource();
      src.buffer = padded;
      src.connect(dest);
      src.start();
      api.dur = padded.duration;
    }
    return dest.stream;
  };
  window.__u5Mic = api;
})();
"""


class BrowserSession:
    """Playwright isolated browser session (never collides with already-open Edge windows)."""

    def __init__(self, config: AppConfig):
        self.config = config
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None

    @property
    def state_file(self) -> Path:
        user = (self.config.username or "").strip().lower()
        tag = hashlib.sha1(user.encode("utf-8")).hexdigest()[:12] if user else "default"
        return CACHE_DIR / f"auth_state_{tag}.json"

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self._pw = await async_playwright().start()
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        args = [
            "--disable-blink-features=AutomationControlled",
            "--use-fake-ui-for-media-stream",
            "--autoplay-policy=no-user-gesture-required",
        ]
        if self.config.mute_browser:
            args.append("--mute-audio")

        # Using launch() + new_context() creates an isolated temp profile every time,
        # so it never collides with existing Edge windows or stale profile locks.
        self.browser = await self._pw.chromium.launch(
            channel=self.config.browser,
            headless=False,
            args=args,
        )
        ctx_kwargs = {"viewport": {"width": 1440, "height": 900}}
        if self.state_file.is_file():
            ctx_kwargs["storage_state"] = str(self.state_file)
        self.context = await self.browser.new_context(**ctx_kwargs)
        await self.context.add_init_script(VIRTUAL_MIC_INIT_JS)
        self.page = await self.context.new_page()

    async def save_auth_state(self) -> None:
        if self.context is None:
            return
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            await self.context.storage_state(path=str(self.state_file))
        except Exception:
            pass

    async def load_mic_audio(self, frame, audio_bytes: bytes, pad: float = 0.7) -> float:
        b64 = base64.b64encode(audio_bytes).decode("ascii")
        res = await frame.evaluate(
            "async ([b64, pad]) => window.__u5Mic ? await window.__u5Mic.loadBase64(b64, pad) : {ok: false, dur: 0}",
            [b64, pad],
        )
        return float((res or {}).get("dur") or 0.0)

    async def play_mic_now(self, frame, audio_bytes: bytes, pad: float = 0.35) -> float:
        b64 = base64.b64encode(audio_bytes).decode("ascii")
        res = await frame.evaluate(
            "async ([b64, pad]) => window.__u5Mic ? await window.__u5Mic.playNow(b64, pad) : {ok: false, dur: 0}",
            [b64, pad],
        )
        return float((res or {}).get("dur") or 0.0)

    async def close(self) -> None:
        try:
            if self.context:
                await self.save_auth_state()
                await self.context.close()
            if self.browser:
                await self.browser.close()
        finally:
            self.context = None
            self.browser = None
            self.page = None
            if self._pw:
                await self._pw.stop()
                self._pw = None
