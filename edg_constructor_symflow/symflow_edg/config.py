from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
import json
import yaml
from pathlib import Path

DEFAULT_SOURCE_VARS = ["event", "req", "request"]
DEFAULT_SINK_FUNCS = [
    "os.system",
    "subprocess.call",
    "subprocess.run",
    "subprocess.Popen",
    "eval",
    "exec",
]

@dataclass
class EDGConfig:
    source_vars: List[str] = field(default_factory=lambda: list(DEFAULT_SOURCE_VARS))
    sink_funcs: List[str] = field(default_factory=lambda: list(DEFAULT_SINK_FUNCS))
    keep_raw_iac_snippets: bool = False
    max_files: int = 5000

    @staticmethod
    def load(path: Optional[str]) -> "EDGConfig":
        cfg = EDGConfig()
        if not path:
            return cfg
        p = Path(path)
        if p.suffix.lower() in [".yml", ".yaml"]:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        elif p.suffix.lower() == ".json":
            data = json.loads(p.read_text(encoding="utf-8"))
        else:
            raise ValueError(f"Unsupported config format: {p}")
        if isinstance(data.get("source_vars"), list):
            cfg.source_vars = [str(x) for x in data["source_vars"]]
        if isinstance(data.get("sink_funcs"), list):
            cfg.sink_funcs = [str(x) for x in data["sink_funcs"]]
        if "keep_raw_iac_snippets" in data:
            cfg.keep_raw_iac_snippets = bool(data["keep_raw_iac_snippets"])
        if "max_files" in data:
            cfg.max_files = int(data["max_files"])
        return cfg
