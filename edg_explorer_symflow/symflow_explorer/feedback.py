from __future__ import annotations
from typing import Any, Dict
import json
from pathlib import Path

def load_feedback(path: str) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))

def apply_feedback(payload: Dict[str, Any], feedback: Dict[str, Any]) -> Dict[str, Any]:
    def deep_set(d, path, value):
        cur = d
        for k in path[:-1]:
            if k not in cur or not isinstance(cur[k], dict):
                cur[k] = {}
            cur = cur[k]
        cur[path[-1]] = value

    for k in feedback.get("missing_keys", []) or []:
        path = [p for p in str(k).split(".") if p]
        if path:
            deep_set(payload, path, f"${{SYM:{'_'.join(path)}}}")

    for k, v in (feedback.get("required_literals", {}) or {}).items():
        path = [p for p in str(k).split(".") if p]
        if path:
            deep_set(payload, path, v)

    return payload
