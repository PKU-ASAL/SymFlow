from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, Optional, Any
import re

@dataclass
class HandlerSpec:
    name: str
    runtime: Optional[str] = None
    code_uri: Optional[str] = None
    handler: Optional[str] = None

@dataclass
class TriggerSpec:
    resource_type: str
    resource_id: str
    handler_name: str
    filters: Dict[str, Any] = field(default_factory=dict)
    raw: Any = None

@dataclass
class ResourceSpec:
    resource_type: str
    resource_id: str
    raw: Any = None

def normalize_resource_id(x: str) -> str:
    return re.sub(r"\s+", "", x.strip())
