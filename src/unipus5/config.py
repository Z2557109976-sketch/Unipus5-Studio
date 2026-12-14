from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict

IS_FROZEN = bool(getattr(sys, "frozen", False))
PROJECT_ROOT = Path(sys.executable).resolve().parent if IS_FROZEN else Path(__file__).resolve().parents[2]
UI_DIR = (Path(getattr(sys, "_MEIPASS")) / "unipus5" / "ui") if IS_FROZEN else (Path(__file__).resolve().parent / "ui")
CONFIG_PATH = PROJECT_ROOT / "config.json"
CACHE_DIR = PROJECT_ROOT / ".cache"
COVERS_DIR = CACHE_DIR / "covers"
AUTH_STATE_PATH = CACHE_DIR / "auth_state.json"
PORTAL_URL = "https://ucloud.unipus.cn/portal"
HOME_URL = "https://ucloud.unipus.cn/home"


@dataclass
class AppConfig:
    username: str = ""
    password: str = ""
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    browser: str = "msedge"  # msedge | chrome
    mute_browser: bool = True
    theme_mode: str = "system"  # light | dark | system
    tts_engine: str = "auto"  # auto | edge | sapi | off
    tts_voice: str = "en-US-AriaNeural"
    tts_proxy: str = ""
    skip_record_mode: str = "off"  # off | follow_aloud | all
    ai_oral_max_turns: int = 10
    exclude_ungraded: bool = False
    target_accuracy: int = 100
    stt_enabled: bool = True
    stt_api_key: str = ""
    stt_base_url: str = ""
    stt_model: str = "FunAudioLLM/SenseVoiceSmall"
    hide_guide: bool = False
    debug: bool = False

    @property
    def ai_ready(self) -> bool:
        return bool(self.api_key.strip() and self.base_url.strip() and self.model.strip())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def load(cls, path: Path = CONFIG_PATH) -> "AppConfig":
        if not path.is_file():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid = {k: raw[k] for k in cls.__dataclass_fields__ if k in raw}
        cfg = cls(**valid)
        if cfg.theme_mode not in ("light", "dark", "system"):
            cfg.theme_mode = "system"
        if cfg.browser not in ("msedge", "chrome"):
            cfg.browser = "msedge"
        if cfg.skip_record_mode not in ("off", "follow_aloud", "all"):
            cfg.skip_record_mode = "off"
        cfg.ai_oral_max_turns = max(1, min(25, int(cfg.ai_oral_max_turns or 10)))
        cfg.exclude_ungraded = bool(cfg.exclude_ungraded)
        cfg.mute_browser = bool(cfg.mute_browser)
        cfg.stt_enabled = bool(cfg.stt_enabled)
        cfg.hide_guide = bool(cfg.hide_guide)
        cfg.debug = bool(cfg.debug)
        try:
            acc = int(cfg.target_accuracy if cfg.target_accuracy is not None else 100)
        except Exception:
            acc = 100
        cfg.target_accuracy = max(60, min(100, acc))
        return cfg

    def save(self, path: Path = CONFIG_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
