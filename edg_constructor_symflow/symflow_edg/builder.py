from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from .graph import EDG, Node, Edge
from .config import EDGConfig
from .iac_parsers.sam import parse_sam_template
from .iac_parsers.serverless_yml import parse_serverless_yml
from .iac_parsers.terraform import parse_terraform_dir
from .iac_parsers.common import HandlerSpec, TriggerSpec, ResourceSpec, normalize_resource_id
from .code_analyzers.python_analyzer import analyze_python_handler

def _res_id(rtype: str, rid: str) -> str:
    return f"res:{rtype}:{rid}"

def _hid(h: str) -> str:
    return f"h:{h}"

@dataclass
class BuildArtifacts:
    edg: EDG
    handler_analyses: Dict[str, Any]
    iac_summary: Dict[str, Any]

def discover_iac(root: Path, cfg: EDGConfig) -> Dict[str, Any]:
    handlers: List[HandlerSpec] = []
    triggers: List[TriggerSpec] = []
    resources: List[ResourceSpec] = []

    for name in ["template.yaml", "template.yml", "sam.yaml", "sam.yml"]:
        p = root / name
        if p.exists():
            out = parse_sam_template(p, keep_raw=cfg.keep_raw_iac_snippets)
            handlers += out["handlers"]
            triggers += out["triggers"]
            resources += out["resources"]

    for name in ["serverless.yml", "serverless.yaml"]:
        p = root / name
        if p.exists():
            out = parse_serverless_yml(p, keep_raw=cfg.keep_raw_iac_snippets)
            handlers += out["handlers"]
            triggers += out["triggers"]
            resources += out["resources"]

    if any(root.rglob("*.tf")):
        out = parse_terraform_dir(root, keep_raw=cfg.keep_raw_iac_snippets)
        handlers += out["handlers"]
        triggers += out["triggers"]
        resources += out["resources"]

    return {"handlers": handlers, "triggers": triggers, "resources": resources}

def _infer_code_root(root: Path, hs: HandlerSpec) -> Path:
    if hs.code_uri:
        p = (root / hs.code_uri).resolve()
        if p.exists():
            return p
    return root

def build_edg(project_root: str, config_path: Optional[str] = None) -> BuildArtifacts:
    root = Path(project_root).resolve()
    cfg = EDGConfig.load(config_path)
    iac = discover_iac(root, cfg)

    handlers: List[HandlerSpec] = iac["handlers"]
    triggers: List[TriggerSpec] = iac["triggers"]
    resources: List[ResourceSpec] = iac["resources"]

    edg = EDG()

    for hs in handlers:
        edg.upsert_node(Node(
            id=_hid(hs.name),
            kind="handler",
            name=hs.name,
            attrs={"runtime": hs.runtime, "handler": hs.handler, "src": False, "sink": False, "evt": None}
        ))

    for r in resources:
        edg.upsert_node(Node(
            id=_res_id(r.resource_type, r.resource_id),
            kind="resource",
            name=f"{r.resource_type}:{r.resource_id}",
            attrs={"resource_type": r.resource_type, "resource_id": r.resource_id}
        ))

    for t in triggers:
        hid = _hid(t.handler_name)
        if hid in edg.nodes:
            cur = edg.nodes[hid].attrs.get("evt")
            ev_obj = {"type": t.resource_type, "id": t.resource_id}
            if cur is None:
                edg.nodes[hid].attrs["evt"] = ev_obj
            else:
                if isinstance(cur, dict) and "multiple" not in cur:
                    edg.nodes[hid].attrs["evt"] = {"multiple": [cur, ev_obj]}
                elif isinstance(cur, dict) and "multiple" in cur:
                    cur["multiple"].append(ev_obj)

    analyses: Dict[str, Any] = {}
    emits: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}

    for hs in handlers:
        code_root = _infer_code_root(root, hs)
        ha = analyze_python_handler(hs.name, code_root, cfg)

        hid = _hid(hs.name)
        if hid in edg.nodes:
            if ha.sources:
                edg.nodes[hid].attrs["src"] = True
            if ha.sinks:
                edg.nodes[hid].attrs["sink"] = True

        for a in ha.accesses:
            rid = normalize_resource_id(a.resource_id_hint or a.resource_type).strip('"').strip("'")
            rnode = _res_id(a.resource_type, rid)

            edg.upsert_node(Node(
                id=rnode,
                kind="resource",
                name=f"{a.resource_type}:{rid}",
                attrs={"resource_type": a.resource_type, "resource_id": rid, "inferred": True}
            ))

            if a.op_kind in ["write", "emit", "invoke"]:
                edg.add_edge(Edge(hid, rnode, "data", f"{a.resource_type}:{a.op_kind}",
                                  {"file": a.file, "line": a.lineno, "callee": a.callee}))
            if a.op_kind == "read":
                edg.add_edge(Edge(rnode, hid, "data", f"{a.resource_type}:{a.op_kind}",
                                  {"file": a.file, "line": a.lineno, "callee": a.callee}))
            if a.op_kind == "emit":
                emits.setdefault((a.resource_type, rid), []).append({"handler": hs.name, "file": a.file, "line": a.lineno})

        analyses[hs.name] = {
            "sources": [ss.__dict__ for ss in ha.sources],
            "sinks": [ss.__dict__ for ss in ha.sinks],
            "accesses": [ac.__dict__ for ac in ha.accesses],
        }

    for t in triggers:
        tkey = (t.resource_type, normalize_resource_id(t.resource_id))
        candidates: List[Dict[str, Any]] = []
        candidates += emits.get(tkey, [])
        for (rtype, rid), lst in emits.items():
            if rtype != t.resource_type:
                continue
            if rid in t.resource_id or t.resource_id in rid:
                candidates += lst

        for meta in candidates:
            src = _hid(meta["handler"])
            dst = _hid(t.handler_name)
            if src in edg.nodes and dst in edg.nodes:
                edg.add_edge(Edge(
                    src, dst, "call", f"{t.resource_type}.trigger",
                    {"via": {"type": t.resource_type, "id": t.resource_id}, "filters": t.filters or {}, "plugin": {}, "file": meta["file"], "line": meta["line"]}
                ))

    return BuildArtifacts(
        edg=edg,
        handler_analyses=analyses,
        iac_summary={
            "handlers": [hs.__dict__ for hs in handlers],
            "triggers": [t.__dict__ for t in triggers],
            "resources": [r.__dict__ for r in resources],
        }
    )
