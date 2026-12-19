"""Saved presets and the last-used settings, kept in the user's app-data folder."""
import json
import os
import sys
from dataclasses import asdict, fields
from pathlib import Path

from engine import Settings


def default_path():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "StockTagger" / "settings.json"


class Store:
    def __init__(self, path=None):
        self.path = Path(path) if path else default_path()
        self.presets, self.last, self.custom_themes = {}, Settings(), []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.presets = {str(n): _settings(v) for n, v in data.get("presets", {}).items()}
            self.last = _settings(data.get("last", {}))
            self.custom_themes = [str(t) for t in data.get("custom_themes", [])]
        except FileNotFoundError:
            pass
        except (ValueError, AttributeError, TypeError, OSError):
            # Unreadable: keep the file for repair and start fresh
            try:
                os.replace(self.path, self.path.with_suffix(".damaged.json"))
            except OSError:
                pass

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "presets": {n: asdict(s) for n, s in self.presets.items()},
            "last": asdict(self.last),
            "custom_themes": self.custom_themes,
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)


def _settings(data):
    """Ignore unknown or wrong-typed values, so that old files keep working."""
    default = Settings()
    return Settings(**{f.name: data[f.name] for f in fields(Settings)
                       if type(data.get(f.name)) is type(getattr(default, f.name))})
