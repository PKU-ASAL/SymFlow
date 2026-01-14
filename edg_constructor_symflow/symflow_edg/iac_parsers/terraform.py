from __future__ import annotations
from typing import Dict, List, Any
from pathlib import Path
import hcl2
from .common import HandlerSpec, TriggerSpec, ResourceSpec, normalize_resource_id

def parse_terraform_dir(root: Path, keep_raw: bool = False) -> Dict[str, Any]:
    handlers: List[HandlerSpec] = []
    triggers: List[TriggerSpec] = []
    res_specs: List[ResourceSpec] = []

    docs: List[Dict[str, Any]] = []
    for f in root.rglob("*.tf"):
        try:
            with f.open("r", encoding="utf-8") as fp:
                docs.append(hcl2.load(fp))
        except Exception:
            continue

    for doc in docs:
        for res in (doc.get("resource", []) or []):
            if not isinstance(res, dict):
                continue
            for rtype, blocks in res.items():
                if rtype == "aws_lambda_function":
                    for name, body in blocks.items():
                        handlers.append(HandlerSpec(
                            name=name,
                            runtime=body.get("runtime"),
                            code_uri=body.get("filename") or body.get("s3_key") or ".",
                            handler=body.get("handler"),
                        ))

    for doc in docs:
        for res in (doc.get("resource", []) or []):
            if not isinstance(res, dict):
                continue
            for rtype, blocks in res.items():
                if rtype == "aws_lambda_event_source_mapping":
                    for _, body in blocks.items():
                        fn = body.get("function_name")
                        arn = body.get("event_source_arn")
                        if fn and arn:
                            triggers.append(TriggerSpec("sqs", normalize_resource_id(str(arn)), str(fn).split(".")[-1], {}, body if keep_raw else None))
                            res_specs.append(ResourceSpec("sqs", normalize_resource_id(str(arn)), body if keep_raw else None))
                if rtype == "aws_sns_topic_subscription":
                    for _, body in blocks.items():
                        topic_arn = body.get("topic_arn")
                        endpoint = body.get("endpoint")
                        protocol = body.get("protocol")
                        if topic_arn and endpoint and protocol == "lambda":
                            triggers.append(TriggerSpec("sns", normalize_resource_id(str(topic_arn)), str(endpoint).split(".")[-1], {}, body if keep_raw else None))
                            res_specs.append(ResourceSpec("sns", normalize_resource_id(str(topic_arn)), body if keep_raw else None))

    seen = set()
    uniq: List[ResourceSpec] = []
    for r in res_specs:
        k = (r.resource_type, r.resource_id)
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)

    return {"handlers": handlers, "triggers": triggers, "resources": uniq}
