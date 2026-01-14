# SymFlow Explorer (Part 2)

This package implements **SymFlow Part 2**:

- **Algorithm 1**: EDG-guided **event-chain generation** (order-consistent chains that respect
  explicit invocations and implicit resource-mediated dependencies)
- **Algorithm 2 (scaffold)**: **trigger-input synthesis** for a target chain, producing
  minimal, constraint-aware payload skeletons.

**Key design point (paper-aligned):**
Input synthesis only fills **structurally necessary** parts of the triggering payload
(e.g., fields implied by EDG-encoded event filters / plugin constraints).
All other event fields are left as **symbolic placeholders** (e.g., `${SYM:body}`),
and should be interpreted as symbolic variables by Part 3.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
```

## Run

### 1) Generate EDG-consistent chains

`--edg` should point to the `edg.json` produced by Part 1.

```bash
symflow-explore --edg edg.json --max-len 8 --out chains.json
```

### 2) Also synthesize per-handler trigger inputs

```bash
symflow-explore --edg edg.json --max-len 8 --with-inputs --out chains_with_inputs.json
```

## Output

Each chain record contains:

- `handlers`: an ordered list of handler node IDs
- `meta`:
  - `pair`: (source, sink) handler IDs
  - `backbone`: the backbone path that initiated this chain
  - `implicit`: implicit ordering constraints derived from shared resources
  - `filled_paths`: explicit-call paths used to reach dependent handlers

If `--with-inputs` is enabled, it also contains:

- `inputs`: a list of per-handler triggering events, each with:
  - `trigger_type`, `trigger_id`
  - `payload`: a JSON object containing concrete fields + symbolic placeholders

