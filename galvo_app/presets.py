from __future__ import annotations

import json
import re
from pathlib import Path

from galvo_app.models import AppConfig

PRESET_PREFIX = "preset_"
PRESET_SUFFIX = ".json"


class PresetManager:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.presets_dir = self.base_dir / "presets"
        self.presets_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.base_dir / "config.json"

    def sanitize_name(self, name: str) -> str:
        cleaned = re.sub(r"[^a-zA-Z0-9_\-]+", "_", name.strip())
        return cleaned.strip("_-").lower() or "default"

    def preset_filename(self, name: str) -> str:
        return f"{PRESET_PREFIX}{self.sanitize_name(name)}{PRESET_SUFFIX}"

    def preset_path(self, name: str) -> Path:
        return self.presets_dir / self.preset_filename(name)

    def list_presets(self) -> list[str]:
        names: list[str] = []
        for path in sorted(self.presets_dir.glob(f"{PRESET_PREFIX}*{PRESET_SUFFIX}")):
            stem = path.stem
            if stem.startswith(PRESET_PREFIX):
                names.append(stem[len(PRESET_PREFIX) :])
        return names

    def save_preset(self, name: str, config: AppConfig) -> str:
        sanitized = self.sanitize_name(name)
        path = self.preset_path(sanitized)
        path.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
        return sanitized

    def load_preset(self, name: str) -> AppConfig:
        path = self.preset_path(name)
        if not path.exists():
            raise FileNotFoundError(f"Preset not found: {name}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        return AppConfig.from_dict(payload)

    def delete_preset(self, name: str) -> bool:
        path = self.preset_path(name)
        if not path.exists():
            return False
        path.unlink()
        return True

    def save_default_config(self, config: AppConfig) -> None:
        self.config_path.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")

    def load_default_config(self) -> AppConfig:
        if not self.config_path.exists():
            default = AppConfig()
            self.save_default_config(default)
            return default
        payload = json.loads(self.config_path.read_text(encoding="utf-8"))
        return AppConfig.from_dict(payload)

