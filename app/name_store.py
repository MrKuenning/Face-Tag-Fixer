"""
Persistent name store for remembering family member names across sessions.
Stores names with usage counts and last-used timestamps in remembered_names.json.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Dict, List


def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


DEFAULT_STORE_PATH = os.path.join(_app_dir(), "remembered_names.json")


class NameStore:
    def __init__(self, store_path: str = DEFAULT_STORE_PATH):
        self.store_path = store_path
        # name -> {"count": int, "last_used": float}
        self._names: Dict[str, Dict[str, float]] = {}
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.store_path):
            self._names = {}
            return
        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cleaned: Dict[str, Dict[str, float]] = {}
                for k, v in data.items():
                    name = str(k).strip()
                    if not name:
                        continue
                    if isinstance(v, dict):
                        cleaned[name] = {
                            "count": int(v.get("count", 1)),
                            "last_used": float(v.get("last_used", 0.0)),
                        }
                    else:
                        cleaned[name] = {"count": 1, "last_used": 0.0}
                self._names = cleaned
        except Exception:
            self._names = {}

    def save(self) -> None:
        try:
            with open(self.store_path, "w", encoding="utf-8") as f:
                json.dump(self._names, f, indent=2, ensure_ascii=False)
        except OSError:
            pass

    def record_name(self, name: str, bump_count: bool = True) -> None:
        clean = name.strip()
        if not clean:
            return
        entry = self._names.get(clean, {"count": 0, "last_used": 0.0})
        if bump_count:
            entry["count"] = int(entry.get("count", 0)) + 1
            entry["last_used"] = time.time()
        elif clean not in self._names:
            entry["count"] = 1
        self._names[clean] = entry
        self.save()

    def learn_from_list(self, names: List[str]) -> None:
        changed = False
        for n in names:
            clean = n.strip()
            if clean and clean not in self._names:
                self._names[clean] = {"count": 1, "last_used": 0.0}
                changed = True
        if changed:
            self.save()

    def remove_name(self, name: str) -> None:
        clean = name.strip()
        if clean in self._names:
            del self._names[clean]
            self.save()

    def get_all_names(self, sort_by: str = "recent") -> List[str]:
        """Return remembered names sorted by 'recent', 'frequent', or 'alpha'."""
        items = list(self._names.items())
        if sort_by == "alpha":
            items.sort(key=lambda kv: kv[0].lower())
        elif sort_by == "frequent":
            items.sort(key=lambda kv: (-int(kv[1].get("count", 0)), kv[0].lower()))
        else:  # recent
            items.sort(key=lambda kv: (-float(kv[1].get("last_used", 0.0)), -int(kv[1].get("count", 0)), kv[0].lower()))
        return [kv[0] for kv in items]
