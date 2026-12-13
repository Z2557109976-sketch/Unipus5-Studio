from __future__ import annotations

import asyncio
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class AsyncTTSEngine:
    """Async TTS synthesizer with in-memory cache, concurrent prefetch, and Windows SAPI fallback."""

    def __init__(self, engine: str = "auto", voice: str = "en-US-AriaNeural", proxy: str = ""):
        self.engine = (engine or "auto").strip().lower()
        self.voice = (voice or "en-US-AriaNeural").strip()
        self.proxy = (proxy or "").strip()
        self._cache: Dict[str, Tuple[str, bytes]] = {}
        self._edge_failures = 0

    @property
    def enabled(self) -> bool:
        return self.engine != "off"

    async def synthesize(self, text: str) -> Tuple[str, bytes]:
        clean = " ".join((text or "").split()).strip()
        if not clean or not self.enabled:
            return "", b""
        key = hashlib.sha1(f"{self.voice}:{clean}".encode("utf-8")).hexdigest()
        if key in self._cache:
            return self._cache[key]

        if self.engine in ("auto", "edge") and self._edge_failures < 3:
            data = await self._synth_edge(clean)
            if data:
                self._edge_failures = 0
                self._cache[key] = ("mp3", data)
                return "mp3", data
            self._edge_failures += 1

        if self.engine in ("auto", "sapi") and sys.platform == "win32":
            data = await asyncio.to_thread(self._synth_sapi, clean)
            if data:
                self._cache[key] = ("wav", data)
                return "wav", data
        return "", b""

    async def prefetch(self, texts: List[str], concurrency: int = 4) -> None:
        sem = asyncio.Semaphore(max(1, concurrency))

        async def _one(t: str) -> None:
            async with sem:
                await self.synthesize(t)

        await asyncio.gather(*(_one(t) for t in texts if (t or "").strip()), return_exceptions=True)

    async def _synth_edge(self, text: str) -> bytes:
        try:
            import edge_tts
            kwargs = {"proxy": self.proxy} if self.proxy else {}
            comm = edge_tts.Communicate(text, voice=self.voice, **kwargs)

            async def _collect() -> bytes:
                chunks = bytearray()
                async for chunk in comm.stream():
                    if chunk.get("type") == "audio":
                        chunks.extend(chunk["data"])
                return bytes(chunks)

            return await asyncio.wait_for(_collect(), timeout=15.0)
        except Exception:
            return b""

    @staticmethod
    def _synth_sapi(text: str) -> bytes:
        uid = abs(hash(text))
        tmp_wav = Path(tempfile.gettempdir()) / f"u5_sapi_{uid}.wav"
        tmp_txt = Path(tempfile.gettempdir()) / f"u5_sapi_{uid}.txt"
        try:
            tmp_txt.write_text(" ".join((text or "").split()), encoding="utf-8")
            ps = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$t = [System.IO.File]::ReadAllText('{tmp_txt}', [System.Text.Encoding]::UTF8); "
                f"$s.SetOutputToWaveFile('{tmp_wav}'); $s.Speak($t); $s.Dispose();"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                check=True,
                capture_output=True,
                timeout=25,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if tmp_wav.is_file():
                data = tmp_wav.read_bytes()
                return data
        except Exception:
            pass
        finally:
            tmp_wav.unlink(missing_ok=True)
            tmp_txt.unlink(missing_ok=True)
        return b""
