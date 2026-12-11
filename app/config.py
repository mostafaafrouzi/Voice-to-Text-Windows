import json
import math
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

from .languages import SPEECH_LANGUAGES

DEFAULT_CONFIG = {
    "ui_language": "system",
    "follow_keyboard": False,
    "favorites": ["fa-IR", "en-US"],
    "shortcuts": {"next": "ctrl+alt+l"},
    "language": "fa-IR",
    "hotkey": "ctrl+alt+v",
    "microphone_index": None,
    "microphone_name": "",
    "audio_feedback": True,
    "enable_persian_punctuation": True,
    "enable_half_space": True,
    "persian_digits": False,
    "injection_method": "direct",
    "theme": "system",
    "widget_x": -1,
    "widget_y": -1,
    "silence_timeout": 1.20,
    "stream_chunk_secs": 3.0,
    "recognition_mode": "live",
    "auto_stop_on_silence": True,
    "autostart": False,
    "check_updates_on_start": True,
    "proxy": "",
}



def get_config_dir() -> Path:
    """Returns the persistent configuration directory in AppData or user home."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        base_dir = Path(appdata) / "VoiceToTextWindows"
    else:
        base_dir = Path.home() / ".voicetotext_windows"
    return base_dir


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


class ConfigManager:
    """Manages application settings with JSON file persistence."""

    def __init__(self, config_path: Path | str | None = None):
        self._path = Path(config_path) if config_path is not None else get_config_path()
        self._lock = threading.RLock()
        self._data = dict(DEFAULT_CONFIG)
        self.load()

    def load(self):
        if self._path.exists():
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    user_data = json.load(f)
                    if isinstance(user_data, dict):
                        for key, default in DEFAULT_CONFIG.items():
                            value = user_data.get(key, default)
                            if key == "microphone_index":
                                if value is None or (type(value) is int and value >= 0):
                                    self._data[key] = value
                            elif type(default) is float:
                                if type(value) in (float, int) and 0 < value < 60 and math.isfinite(value):
                                    self._data[key] = value
                            elif type(value) is type(default):
                                self._data[key] = value
                        if "ui_language" not in user_data:
                            self._data["ui_language"] = "fa"
                        favorites = self._data["favorites"]
                        self._data["favorites"] = list(dict.fromkeys(
                            code for code in favorites if isinstance(code, str) and code in SPEECH_LANGUAGES
                        )) or ["fa-IR", "en-US"]
                        supported = {"next", "cancel", "widget", "copy", *SPEECH_LANGUAGES}
                        self._data["shortcuts"] = {key: value for key, value in self._data["shortcuts"].items()
                                                   if key in supported and isinstance(value, str)}
                        if self._data["language"] not in SPEECH_LANGUAGES:
                            self._data["language"] = DEFAULT_CONFIG["language"]
                        if self._data["recognition_mode"] not in ("live", "live_fast", "cloud", "complete"):
                            self._data["recognition_mode"] = "live"
                        if not valid_proxy(self._data["proxy"]):
                            self._data["proxy"] = ""
            except Exception as e:
                print(f"[Config] Error loading config, using defaults: {e}")

    def save(self):
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            with temporary.open("w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
            temporary.replace(self._path)
        except Exception as e:
            print(f"[Config] Error saving config: {e}")

    def get(self, key, default=None):
        return self._data.get(key, default if default is not None else DEFAULT_CONFIG.get(key))

    def set(self, key, value):
        self.update({key: value})

    def update(self, new_data: dict):
        with self._lock:
            self._data.update(new_data)
            self.save()

    def all(self) -> dict:
        with self._lock:
            return dict(self._data)


def valid_proxy(value):
    if not value.strip():
        return True
    try:
        proxy = urlsplit(value)
        return (
            proxy.scheme in ("http", "https")
            and bool(proxy.hostname)
            and (proxy.port is None or 0 < proxy.port < 65536)
            and not (proxy.query or proxy.fragment)
            and proxy.path in ("", "/")
            and not any(character.isspace() for character in value)
        )
    except ValueError:
        return False


config = ConfigManager()
