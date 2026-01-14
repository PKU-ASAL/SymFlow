from __future__ import annotations
import argparse
from pathlib import Path
from .builder import build_edg

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="symflow-edg", description="Construct EDG from IaC + source code.")
    ap.add_argument("project_root", help="Serverless project root path")
    ap.add_argument("-c", "--config", default=None, help="Optional YAML/JSON config")
    ap.add_argument("-o", "--out", default="edg.json", help="Output EDG JSON path")
    ap.add_argument("--dot", default=None, help="Optional Graphviz DOT path")
    ap.add_argument("--dump-analysis", default=None, help="Optional per-handler analysis JSON path")
    ap.add_argument("--dump-iac", default=None, help="Optional parsed IaC summary JSON path")
    args = ap.parse_args(argv)

    artifacts = build_edg(args.project_root, args.config)

    outp = Path(args.out)
    outp.write_text(artifacts.edg.to_json(indent=2), encoding="utf-8")
    print(f"[symflow-edg] EDG JSON -> {outp}")

    if args.dot:
        Path(args.dot).write_text(artifacts.edg.to_dot(), encoding="utf-8")
        print(f"[symflow-edg] DOT -> {args.dot}")

    if args.dump_analysis:
        import json
        Path(args.dump_analysis).write_text(json.dumps(artifacts.handler_analyses, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[symflow-edg] Handler analysis -> {args.dump_analysis}")

    if args.dump_iac:
        import json
        Path(args.dump_iac).write_text(json.dumps(artifacts.iac_summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[symflow-edg] IaC summary -> {args.dump_iac}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
