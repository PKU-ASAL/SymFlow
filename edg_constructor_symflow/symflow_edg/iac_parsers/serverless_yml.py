from __future__ import annotations
from typing import Dict, List, Any
from pathlib import Path
import yaml
from .common import HandlerSpec, TriggerSpec, ResourceSpec, normalize_resource_id

def parse_serverless_yml(path: Path, keep_raw: bool = False) -> Dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    funcs = doc.get("functions", {}) or {}

    handlers: List[HandlerSpec] = []
    triggers: List[TriggerSpec] = []
    res_specs: List[ResourceSpec] = []

    for fname, fdef in funcs.items():
        if isinstance(fdef, str):
            fdef = {"handler": fdef}
        if not isinstance(fdef, dict):
            continue
        hs = HandlerSpec(
            name=str(fname),
            runtime=(doc.get("provider", {}) or {}).get("runtime"),
            code_uri=".",
            handler=fdef.get("handler"),
        )
        handlers.append(hs)

        for ev in (fdef.get("events", []) or []):
            if not isinstance(ev, dict) or not ev:
                continue
            ev_type = next(iter(ev.keys()))
            ev_props = ev.get(ev_type) or {}
            filters: Dict[str, Any] = {}

            resource_type, resource_id = str(ev_type), normalize_resource_id(str(ev_props))

            if ev_type in ["http", "httpApi"]:
                resource_type = "http"
                if isinstance(ev_props, dict):
                    pth = str(ev_props.get("path", "/"))
                    meth = str(ev_props.get("method", "any")).upper()
                    resource_id = normalize_resource_id(f"{meth}:{pth}")
            elif ev_type == "s3":
                resource_type = "s3"
                if isinstance(ev_props, dict):
                    resource_id = normalize_resource_id(str(ev_props.get("bucket", "S3")))
                    if "rules" in ev_props:
                        filters["rules"] = ev_props.get("rules")
            elif ev_type == "schedule":
                resource_type = "schedule"
                resource_id = normalize_resource_id(str(ev_props.get("rate", ev_props)))
            elif ev_type == "sns":
                resource_type = "sns"
                resource_id = normalize_resource_id(str(ev_props.get("topicName", ev_props)))
            elif ev_type == "sqs":
                resource_type = "sqs"
                resource_id = normalize_resource_id(str(ev_props.get("arn", ev_props)))
                if isinstance(ev_props, dict) and "filterPatterns" in ev_props:
                    filters["filterPatterns"] = ev_props.get("filterPatterns")
            elif ev_type in ["eventBridge", "eventbridge"]:
                resource_type = "eventbridge"
                if isinstance(ev_props, dict):
                    resource_id = normalize_resource_id(str(ev_props.get("eventBus", "eventbridge")))
                    if "pattern" in ev_props:
                        filters["pattern"] = ev_props.get("pattern")

            triggers.append(TriggerSpec(resource_type, resource_id, hs.name, filters, ev if keep_raw else None))
            res_specs.append(ResourceSpec(resource_type, resource_id, ev if keep_raw else None))

    seen = set()
    uniq: List[ResourceSpec] = []
    for r in res_specs:
        k = (r.resource_type, r.resource_id)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    return {"handlers": handlers, "triggers": triggers, "resources": uniq}
