from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import json
from pathlib import Path

@dataclass
class EDGNode:
    id: str
    kind: str  # handler|resource
    name: str
    attrs: Dict[str, Any]

@dataclass
class EDGEdge:
    src: str
    dst: str
    kind: str  # call|data
    label: str
    attrs: Dict[str, Any]

class EDG:
    def __init__(self, nodes: Dict[str, EDGNode], edges: List[EDGEdge]) -> None:
        self.nodes = nodes
        self.edges = edges

    @staticmethod
    def load(path: str) -> "EDG":
        p = Path(path)
        obj = json.loads(p.read_text(encoding="utf-8"))
        nodes = {n["id"]: EDGNode(n["id"], n["kind"], n.get("name",""), n.get("attrs", {})) for n in obj.get("nodes", [])}
        edges = [EDGEdge(e["src"], e["dst"], e["kind"], e.get("label",""), e.get("attrs", {})) for e in obj.get("edges", [])]
        return EDG(nodes, edges)

    def handler_ids(self) -> List[str]:
        return [nid for nid, n in self.nodes.items() if n.kind == "handler"]

    def resource_ids(self) -> List[str]:
        return [nid for nid, n in self.nodes.items() if n.kind == "resource"]

    def sources(self) -> List[str]:
        return [nid for nid, n in self.nodes.items() if n.kind == "handler" and bool(n.attrs.get("src"))]

    def sinks(self) -> List[str]:
        return [nid for nid, n in self.nodes.items() if n.kind == "handler" and bool(n.attrs.get("sink"))]

    def handler_event(self, hid: str) -> Any:
        n = self.nodes.get(hid)
        return None if not n else n.attrs.get("evt")

    def outgoing(self, nid: str, kind: Optional[str]=None) -> List[EDGEdge]:
        return [e for e in self.edges if e.src == nid and (kind is None or e.kind == kind)]

    def incoming(self, nid: str, kind: Optional[str]=None) -> List[EDGEdge]:
        return [e for e in self.edges if e.dst == nid and (kind is None or e.kind == kind)]

def build_handler_graph(edg: EDG) -> Tuple[Dict[str, List[str]], Dict[Tuple[str,str], Dict[str,Any]]]:
    # Build a handler-only graph merging:
    #   - explicit invocations: EDG call edges (handler->handler)
    #   - implicit ordering: resource-mediated writer->reader (handler->handler), derived from EDG data edges
    handlers = set(edg.handler_ids())

    adj: Dict[str, List[str]] = {h: [] for h in handlers}
    edge_meta: Dict[Tuple[str,str], Dict[str,Any]] = {}

    for e in edg.edges:
        if e.kind == "call" and e.src in handlers and e.dst in handlers:
            adj[e.src].append(e.dst)
            edge_meta[(e.src, e.dst)] = {
                "type": "call",
                "via": e.attrs.get("via"),
                "filters": e.attrs.get("filters", {}),
                "plugin": e.attrs.get("plugin", {}),
                "label": e.label,
            }

    writes_by_res: Dict[str, List[str]] = {}
    reads_by_res: Dict[str, List[str]] = {}

    for e in edg.edges:
        if e.kind != "data":
            continue
        if e.src in handlers and e.dst in edg.nodes and edg.nodes[e.dst].kind == "resource":
            writes_by_res.setdefault(e.dst, []).append(e.src)
        if e.dst in handlers and e.src in edg.nodes and edg.nodes[e.src].kind == "resource":
            reads_by_res.setdefault(e.src, []).append(e.dst)

    for rid, writers in writes_by_res.items():
        readers = reads_by_res.get(rid, [])
        if not readers:
            continue
        for u in set(writers):
            for v in set(readers):
                if u == v:
                    continue
                if v not in adj[u]:
                    adj[u].append(v)
                edge_meta.setdefault((u, v), {"type": "implicit", "resource": rid})

    return adj, edge_meta
