from __future__ import annotations
import argparse
import json
from pathlib import Path
from .edg import EDG, build_handler_graph
from .chains import generate_chains
from .inputs import build_trigger_inputs_for_chain

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="symflow-explore", description="SymFlow Part 2: EDG-guided chain generation + input synthesis.")
    ap.add_argument("--edg", required=True, help="EDG JSON file (output of Part 1)")
    ap.add_argument("--max-len", type=int, default=8, help="Max chain length (handlers)")
    ap.add_argument("--max-chains-per-pair", type=int, default=200, help="Cap per (source,sink) pair")
    ap.add_argument("--max-topo-orders", type=int, default=200, help="Cap topo orders per backbone")
    ap.add_argument("--out", default="chains.json", help="Output chains JSON")
    ap.add_argument("--with-inputs", action="store_true", help="Also synthesize trigger inputs for each chain")
    args = ap.parse_args(argv)

    edg = EDG.load(args.edg)
    chains = generate_chains(edg, max_len=args.max_len, max_chains_per_pair=args.max_chains_per_pair, max_topo_orders=args.max_topo_orders)

    _, meta = build_handler_graph(edg)
    def lookup(u, v):
        return meta.get((u, v))

    out = []
    for c in chains:
        obj = {"handlers": c.handlers, "meta": c.meta}
        if args.with_inputs:
            ins = build_trigger_inputs_for_chain(edg, c.handlers, lookup)
            obj["inputs"] = [{"handler": ti.handler_id, "trigger_type": ti.trigger_type, "trigger_id": ti.trigger_id, "payload": ti.payload, "required_only": ti.required_only} for ti in ins]
        out.append(obj)

    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[symflow-explore] wrote {len(out)} chains -> {args.out}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
