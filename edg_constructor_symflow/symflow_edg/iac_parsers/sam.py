from __future__ import annotations
from typing import Dict, List, Any
from pathlib import Path
import yaml
from .common import HandlerSpec, TriggerSpec, ResourceSpec, normalize_resource_id

def parse_sam_template(path: Path, keep_raw: bool = False) -> Dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    resources = doc.get("Resources", {}) or {}

    handlers: List[HandlerSpec] = []
    triggers: List[TriggerSpec] = []
    res_specs: List[ResourceSpec] = []

    for logical_id, r in resources.items():
        if not isinstance(r, dict):
            continue
        rtype = r.get("Type")
        if rtype and rtype != "AWS::Serverless::Function":
            rid = normalize_resource_id(logical_id)
            res_specs.append(ResourceSpec(str(rtype), rid, r if keep_raw else None))

    for logical_id, r in resources.items():
        if not isinstance(r, dict) or r.get("Type") != "AWS::Serverless::Function":
            continue
        props = r.get("Properties", {}) or {}
        hs = HandlerSpec(
            name=str(logical_id),
            runtime=props.get("Runtime"),
            code_uri=props.get("CodeUri") or props.get("CodeURI"),
            handler=props.get("Handler"),
        )
        handlers.append(hs)

        events = props.get("Events", {}) or {}
        for ev_name, ev in events.items():
            if not isinstance(ev, dict):
                continue
            ev_type = (ev.get("Type") or "").lower()
            ev_props = ev.get("Properties", {}) or {}

            resource_type, resource_id = "unknown", normalize_resource_id(ev_name)
            filters: Dict[str, Any] = {}

            if ev_type in ["api", "httpapi"]:
                resource_type = "http"
                pth = str(ev_props.get("Path", "/"))
                meth = str(ev_props.get("Method", ev_props.get("HttpMethod", "ANY")))
                resource_id = normalize_resource_id(f"{meth}:{pth}")
            elif ev_type == "s3":
                resource_type = "s3"
                bucket = ev_props.get("Bucket")
                resource_id = normalize_resource_id(str(bucket) if bucket else "S3")
                if "Filter" in ev_props:
                    filters["Filter"] = ev_props.get("Filter")
            elif ev_type == "dynamodb":
                resource_type = "dynamodb"
                stream = ev_props.get("Stream")
                resource_id = normalize_resource_id(str(stream) if stream else "DynamoDBStream")
                if "FilterCriteria" in ev_props:
                    filters["FilterCriteria"] = ev_props.get("FilterCriteria")
            elif ev_type == "schedule":
                resource_type = "schedule"
                resource_id = normalize_resource_id(str(ev_props.get("Schedule", ev_props.get("Rate", "schedule"))))
            elif ev_type == "sns":
                resource_type = "sns"
                topic = ev_props.get("Topic")
                resource_id = normalize_resource_id(str(topic) if topic else "SNSTopic")
            elif ev_type == "sqs":
                resource_type = "sqs"
                queue = ev_props.get("Queue")
                resource_id = normalize_resource_id(str(queue) if queue else "SQSQueue")
                if "FilterCriteria" in ev_props:
                    filters["FilterCriteria"] = ev_props.get("FilterCriteria")
            elif ev_type in ["eventbridgerule", "eventbridge"]:
                resource_type = "eventbridge"
                resource_id = normalize_resource_id(str(ev_props.get("RuleName", ev_name)))
                if "Pattern" in ev_props:
                    filters["Pattern"] = ev_props.get("Pattern")
            else:
                resource_type = ev_type or "unknown"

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
