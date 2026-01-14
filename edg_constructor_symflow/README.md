# SymFlow EDG Constructor (Part 1)

A standalone **EDG constructor** that builds an **Event Dependency Graph (EDG)** from:
- **IaC**: AWS SAM (`template.yaml`), Serverless Framework (`serverless.yml`), best-effort Terraform (`*.tf`)
- **Source code**: Python AST analysis for common AWS host APIs

Outputs EDG as **JSON** and optionally **Graphviz DOT**.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
```

## Run

```bash
symflow-edg /path/to/serverless-project \
  -o edg.json \
  --dot edg.dot \
  --dump-analysis handler_analysis.json \
  --dump-iac iac_summary.json
```

Render DOT:

```bash
dot -Tpng edg.dot -o edg.png
```

## Config (sources/sinks heuristics)

Default:
- sources: subscripts on `event[...]`, `request[...]`, `req[...]`
- sinks: `os.system`, `subprocess.*`, `eval`, `exec`

Customize via YAML/JSON:

```yaml
source_vars: ["event", "request"]
sink_funcs: ["os.system", "subprocess.run", "subprocess.Popen"]
keep_raw_iac_snippets: false
max_files: 5000
```

Run:

```bash
symflow-edg /path/to/project -c config.yml -o edg.json
```

## EDG edges

- `data` edges: inferred from code
  - write/emit/invoke: `handler -> resource`
  - read: `resource -> handler`

- `call` edges: derived by linking `emit` operations to IaC trigger bindings
  - edge attrs include `filters` and a reserved `plugin` slot
