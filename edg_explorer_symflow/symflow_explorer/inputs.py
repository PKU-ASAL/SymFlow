from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

def _deep_set(d: Dict[str, Any], path: List[str], value: Any) -> None:
    cur = d
    for k in path[:-1]:
        if k not in cur or not isinstance(cur[k], dict):
            cur[k] = {}
        cur = cur[k]
    cur[path[-1]] = value

def _mk_symbolic(name: str) -> str:
    # Placeholder: Part 3 interprets "${SYM:...}" as a symbolic variable.
    return f"${{SYM:{name}}}"

@dataclass
class TriggerInput:
    handler_id: str
    trigger_type: str
    trigger_id: str
    payload: Dict[str, Any]
    required_only: bool = True

def constraints_from_call_edge(edge_meta: Dict[str, Any]) -> Dict[str, Any]:
    return {"filters": edge_meta.get("filters", {}) or {}, "plugin": edge_meta.get("plugin", {}) or {}}

def required_fields_from_filters(filters: Dict[str, Any]) -> List[str]:
    keys: List[str] = []

    def walk(obj: Any, prefix: List[str]) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, prefix + [str(k)])
        elif isinstance(obj, list):
            if prefix:
                keys.append(".".join(prefix))
        else:
            if prefix:
                keys.append(".".join(prefix))

    walk(filters, [])
    out: List[str] = []
    seen = set()
    for k in keys:
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
    return out[:25]

def synthesize_min_payload(trigger_type: str, trigger_id: str, required_keys: Optional[List[str]] = None) -> Dict[str, Any]:
    required_keys = required_keys or []

    if trigger_type == "http":
        payload = {
            "version": "2.0",
            "routeKey": _mk_symbolic("routeKey"),
            "rawPath": _mk_symbolic("rawPath"),
            "headers": {},
            "queryStringParameters": {},
            "body": _mk_symbolic("body"),
            "isBase64Encoded": False,
        }
    elif trigger_type == "s3":
        payload = {"Records": [{"eventSource": "aws:s3", "s3": {"bucket": {"name": _mk_symbolic("bucket")}, "object": {"key": _mk_symbolic("key")}}}]}
    elif trigger_type == "dynamodb":
        payload = {"Records": [{"eventSource": "aws:dynamodb", "dynamodb": {"Keys": _mk_symbolic("Keys"), "NewImage": _mk_symbolic("NewImage"), "OldImage": _mk_symbolic("OldImage")}}]}
    elif trigger_type == "sqs":
        payload = {"Records": [{"eventSource": "aws:sqs", "body": _mk_symbolic("body"), "messageAttributes": {}}]}
    elif trigger_type == "sns":
        payload = {"Records": [{"EventSource": "aws:sns", "Sns": {"Message": _mk_symbolic("Message"), "MessageAttributes": {}}}]}
    elif trigger_type == "eventbridge":
        payload = {"version": "0", "id": _mk_symbolic("id"), "detail-type": _mk_symbolic("detail-type"), "source": _mk_symbolic("source"), "detail": {}}
    elif trigger_type == "schedule":
        payload = {"source": "aws.events", "time": _mk_symbolic("time")}
    else:
        payload = {"raw": _mk_symbolic("raw")}

    for k in required_keys:
        path = [p for p in str(k).split(".") if p]
        if path:
            _deep_set(payload, path, _mk_symbolic("_".join(path)))

    return payload

def build_trigger_inputs_for_chain(edg, chain_handlers: List[str], call_edge_meta_lookup) -> List[TriggerInput]:
    inputs: List[TriggerInput] = []
    prev = None
    for hid in chain_handlers:
        evt = edg.handler_event(hid)
        if isinstance(evt, dict) and "type" in evt and "id" in evt:
            trigger_type = str(evt["type"])
            trigger_id = str(evt["id"])
        else:
            trigger_type = "unknown"
            trigger_id = hid

        required = []
        if prev is not None:
            m = call_edge_meta_lookup(prev, hid) or {}
            required = required_fields_from_filters(constraints_from_call_edge(m).get("filters", {}))

        payload = synthesize_min_payload(trigger_type, trigger_id, required_keys=required)
        inputs.append(TriggerInput(hid, trigger_type, trigger_id, payload, required_only=True))
        prev = hid

    return inputs
