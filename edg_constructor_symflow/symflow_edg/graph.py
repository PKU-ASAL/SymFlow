from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Any, Tuple
import json

@dataclass
class Node:
    id: str
    kind: str  # 'handler' or 'resource'
    name: str
    attrs: Dict[str, Any] = field(default_factory=dict)

@dataclass
class Edge:
    src: str
    dst: str
    kind: str  # 'call' or 'data'
    label: str = ""
    attrs: Dict[str, Any] = field(default_factory=dict)

class EDG:
    """Event Dependency Graph (EDG)."""

    def __init__(self) -> None:
        self.nodes: Dict[str, Node] = {}
        self.edges: List[Edge] = []

    def upsert_node(self, node: Node) -> None:
        if node.id in self.nodes:
            self.nodes[node.id].attrs.update(node.attrs)
        else:
            self.nodes[node.id] = node

    def add_edge(self, edge: Edge) -> None:
        self.edges.append(edge)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": [
                {"id": n.id, "kind": n.kind, "name": n.name, "attrs": n.attrs}
                for n in self.nodes.values()
            ],
            "edges": [
                {"src": e.src, "dst": e.dst, "kind": e.kind, "label": e.label, "attrs": e.attrs}
                for e in self.edges
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    def to_dot(self) -> str:
        lines = ["digraph EDG {", "  rankdir=LR;"]
        for n in self.nodes.values():
            shape = "box" if n.kind == "handler" else "ellipse"
            label = n.name.replace('"', '\\"')
            lines.append(f'  "{n.id}" [shape={shape}, label="{label}"];')
        for e in self.edges:
            lbl = (e.label or e.kind).replace('"', '\\"')
            style = "solid" if e.kind == "call" else "dashed"
            lines.append(f'  "{e.src}" -> "{e.dst}" [label="{lbl}", style={style}];')
        lines.append("}")
        return "\n".join(lines)

    def index_edges(self) -> Dict[Tuple[str, str, str], int]:
        counts: Dict[Tuple[str, str, str], int] = {}
        for e in self.edges:
            k = (e.src, e.dst, e.kind)
            counts[k] = counts.get(k, 0) + 1
        return counts
