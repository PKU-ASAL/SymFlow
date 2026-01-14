from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple, Any, Iterable, Set
from .edg import EDG, build_handler_graph

@dataclass
class Chain:
    handlers: List[str]
    meta: Dict[str, Any]

def _dfs_paths(adj: Dict[str, List[str]], s: str, t: str, max_len: int) -> Iterable[List[str]]:
    stack = [(s, [s])]
    while stack:
        node, path = stack.pop()
        if len(path) > max_len:
            continue
        if node == t:
            yield path
            continue
        for nxt in adj.get(node, []):
            if nxt in path:
                continue
            stack.append((nxt, path + [nxt]))

def _collect_implicit_edges(path: List[str], edge_meta: Dict[Tuple[str,str], Dict[str,Any]]) -> List[Tuple[str,str]]:
    out = []
    for i in range(len(path)-1):
        u, v = path[i], path[i+1]
        if edge_meta.get((u, v), {}).get("type") == "implicit":
            out.append((u, v))
    return out

def _subgraph_from_paths(paths: List[List[str]]) -> Tuple[Set[str], Set[Tuple[str,str]]]:
    nodes: Set[str] = set()
    edges: Set[Tuple[str,str]] = set()
    for p in paths:
        nodes.update(p)
        for i in range(len(p)-1):
            edges.add((p[i], p[i+1]))
    return nodes, edges

def _all_paths(adj: Dict[str, List[str]], start: str, target: str, max_len: int) -> List[List[str]]:
    return list(_dfs_paths(adj, start, target, max_len))

def _enumerate_topo_orders(nodes: Set[str], edges: Set[Tuple[str,str]], limit: int) -> List[List[str]]:
    from collections import defaultdict, deque

    out: List[List[str]] = []
    nodes = set(nodes)
    succ: Dict[str, List[str]] = defaultdict(list)
    indeg: Dict[str, int] = {n: 0 for n in nodes}

    for u, v in edges:
        if u not in nodes or v not in nodes:
            continue
        succ[u].append(v)
        indeg[v] += 1

    # cycle check
    q = deque([n for n in nodes if indeg[n] == 0])
    indeg_tmp = indeg.copy()
    seen = 0
    while q:
        x = q.popleft()
        seen += 1
        for y in succ.get(x, []):
            indeg_tmp[y] -= 1
            if indeg_tmp[y] == 0:
                q.append(y)
    if seen != len(nodes):
        return []

    def backtrack(order: List[str], indeg_local: Dict[str,int]) -> None:
        if len(out) >= limit:
            return
        if len(order) == len(nodes):
            out.append(order[:])
            return
        zeros = sorted([n for n in nodes if indeg_local[n] == 0 and n not in order])
        if not zeros:
            return
        for z in zeros:
            order.append(z)
            indeg_local[z] = -1
            changed = []
            for v in succ.get(z, []):
                if indeg_local[v] >= 0:
                    indeg_local[v] -= 1
                    changed.append(v)
            backtrack(order, indeg_local)
            for v in changed:
                indeg_local[v] += 1
            indeg_local[z] = 0
            order.pop()

    backtrack([], indeg.copy())
    return out

def generate_chains(edg: EDG, max_len: int = 8, max_chains_per_pair: int = 200, max_topo_orders: int = 200) -> List[Chain]:
    # Algorithm 1:
    # 1) Build handler graph = explicit calls + implicit resource-mediated order.
    # 2) Enumerate source-to-sink backbone paths (bounded length).
    # 3) For each implicit edge on a backbone, collect explicit-call paths that reach the dependent handler.
    # 4) Merge into a subgraph and enumerate topological orders as feasible chains.

    adj, meta = build_handler_graph(edg)

    call_adj: Dict[str, List[str]] = {h: [] for h in edg.handler_ids()}
    for (u, v), m in meta.items():
        if m.get("type") == "call":
            call_adj[u].append(v)

    chains: List[Chain] = []
    per_pair: Dict[Tuple[str,str], int] = {}

    for s in edg.sources():
        for t in edg.sinks():
            pair = (s, t)
            for backbone in _dfs_paths(adj, s, t, max_len=max_len):
                if per_pair.get(pair, 0) >= max_chains_per_pair:
                    break

                implicit_edges = _collect_implicit_edges(backbone, meta)

                if not implicit_edges:
                    chains.append(Chain(backbone, {"pair": pair, "backbone": backbone, "implicit": [], "filled_paths": []}))
                    per_pair[pair] = per_pair.get(pair, 0) + 1
                    continue

                fill_paths: List[List[str]] = []
                for (_, v) in implicit_edges:
                    paths_to_v = _all_paths(call_adj, s, v, max_len=max_len)
                    fill_paths.extend(paths_to_v if paths_to_v else [[v]])

                b_nodes, b_edges = _subgraph_from_paths([backbone])
                f_nodes, f_edges = _subgraph_from_paths(fill_paths)
                nodes = b_nodes | f_nodes
                edges = b_edges | f_edges | set(implicit_edges)

                for order in _enumerate_topo_orders(nodes, edges, limit=max_topo_orders):
                    if per_pair.get(pair, 0) >= max_chains_per_pair:
                        break
                    chains.append(Chain(order, {"pair": pair, "backbone": backbone, "implicit": implicit_edges, "filled_paths": fill_paths}))
                    per_pair[pair] = per_pair.get(pair, 0) + 1

    return chains
