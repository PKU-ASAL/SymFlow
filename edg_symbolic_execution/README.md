SymFlow Part 3: EDG-Guided Event-Aware Symbolic Execution

This module implements the third (core) component of SymFlow: an EDG-guided, event-aware symbolic execution engine
for serverless applications. Given an Event Dependency Graph (EDG), feasible event chains, and (optionally) LLM-filled
trigger inputs, the engine validates semantic reachability and produces verified security-sensitive data-flow reports.

At a high level, the engine:
1) Executes serverless handlers in the EDG-consistent order of a target event chain.
2) Treats key event fields and resource states as symbolic variables, enabling systematic reasoning over content-dependent branches.
3) Simulates essential cloud host-API semantics (Table X in the paper) to preserve cross-service data-flow continuity.
4) Runs synchronous taint tracking during symbolic execution and reports a flow when tainted data reaches a sink,
   together with chain witnesses and path constraints.

Prerequisites
To run SymFlow Part 3, ensure you have Python 3.9 or later installed. Then, install dependencies:

python3 -m pip install -r requirements.txt

(Optional) To enable an SMT solver backend, install z3:

pip install z3-solver

To verify everything is set up correctly, run:

python3 -m pytest -vv

This runs unit tests over the symbolic execution core, EDG constraint checking, cloud API simulation stubs,
and reporting format validation.

Inputs
SymFlow Part 3 consumes the following inputs:

1) EDG file (JSON)
   The EDG JSON is produced by Part 1 (EDG constructor) and encodes:
   - handler nodes with source/sink annotations and triggering event types
   - explicit invocation edges (IaC-defined)
   - implicit data-flow edges via shared cloud resources
   - edge attributes for event filters and plugin-related constraints

2) Event chains (JSON)
   The chain file is produced by Part 2 (explorer). Each chain is an ordered list of handlers and its meta data.

3) Trigger inputs (optional, JSON)
   Trigger inputs can be produced by Part 2 using --with-inputs.
   Important: Part 2 fills only the structurally necessary fields. The remaining fields are kept as symbolic placeholders
   (e.g., ${SYM:body}). Part 3 interprets these placeholders as symbolic variables.

4) Serverless source code & configuration
   The executor loads the corresponding handler entrypoints and runs symbolic execution over handler logic.
   (The exact loader depends on your artifact: Python/Node.js, etc. See "Project Layout" below.)

Configuration
SymFlow Part 3 supports a configuration file to define:
- security-sensitive sources (untrusted event inputs, request context fields, etc.)
- security-critical sinks (command execution, dangerous library calls, sensitive writes, etc.)
- cloud service models to enable (DynamoDB/S3/SQS/SNS/EventBridge/Step Functions, etc.)
- symbolic field policies (which event/resource fields are symbolized, and which are concretized)

Example:

source:
  - http.body
  - http.queryStringParameters.*
sink:
  - os.system
  - subprocess.Popen
  - eval
cloud_models:
  - dynamodb
  - s3
  - sqs
  - sns
symbolic_policy:
  default: symbolic
  concretize:
    - http.version

Run (Event-Aware Symbolic Execution)
The main entrypoint runs symbolic execution for the selected chain(s):

python3 executor.py \
  --edg edg.json \
  --chains chains_with_inputs.json \
  --project PATH_TO_SERVERLESS_APP \
  --out output/ \
  --max-time 600 \
  --max-states 5000 \
  --search dfs

If the chain file does not include inputs, you can provide a separate trigger input file:

python3 executor.py \
  --edg edg.json \
  --chains chains.json \
  --inputs inputs.json \
  --project PATH_TO_SERVERLESS_APP \
  --out output/

EDG-Guided Execution and Constraint Checks
Before executing each handler in a chain, the engine checks EDG-encoded constraints:
- Event filters: payload must satisfy filter rules to be considered a valid trigger
- Plugin logic: permission/Step-Function related constraints must be satisfied

If a check fails, the executor records a diagnostic and produces a feedback JSON file
for Part 2 to refine trigger inputs (missing fields / required literals).

Cloud Host-API Simulation
SymFlow does not execute proprietary cloud services. Instead, it simulates the security-relevant semantics
of common cloud host APIs as summarized in Table X (cloud_api_sim) of the paper.

The simulation is designed to preserve:
- I/O mapping and symbolic return values
- persistent resource state (read/write) across handlers
- event emission behavior where applicable

Non-critical edge cases and platform-specific implementation details are omitted.
Unknown outputs are treated symbolically.

Taint Tracking and Sensitive Flow Identification
The executor performs synchronous taint tracking during symbolic execution.

- At the beginning of execution, symbolic inputs from configured sources (and EDG-annotated source handlers)
  are marked tainted.
- Taint propagates with symbolic expressions through assignments, copies, concatenation, and modeled API I/O.
- A sensitive data flow is reported when tainted data reaches any configured sink,
  or when tainted data reaches an EDG-annotated sink handler at a sink-relevant callsite.

Output Reports
All outputs are stored in the output folder, under NAME_TIMESTAMP.

Each detected flow is reported as a JSON record:

{
  "status": "found",
  "chain": ["handlerA", "handlerB", "handlerC"],
  "source": {"handler": "handlerA", "site": "...", "field": "http.body"},
  "sink":   {"handler": "handlerC", "site": "...", "api": "os.system"},
  "path_constraints": [
    "len(body) > 0",
    "record.key == user_id || ..."
  ],
  "resource_trace": [
    {"resource": "DynamoDB:TableX", "op": "putItem", "key": "${SYM:key}", "tainted": true},
    {"resource": "S3:BucketY", "op": "getObject", "key": "${SYM:key}", "tainted": true}
  ],
  "witness": {
    "concrete_assignment": {"body": "AAAA", "key": "k1"},
    "note": "optional: one satisfiable assignment for reproduction"
  }
}

The report contains:
- the complete event chain (handlers)
- source and sink location
- path constraints (SMT constraints) that characterize feasibility
- resource access trace (for cross-service flow explanation)
- optional satisfiable witness assignment for reproducing the flow

Feedback to Part 2
If execution fails due to missing payload fields or unsatisfied EDG checks, SymFlow writes a feedback file:

output/feedback/CHAIN_ID.json

Example:
{
  "missing_keys": ["Records.0.s3.object.key"],
  "required_literals": {"detail-type": "Object Created"}
}

Part 2 can apply this feedback to refine trigger inputs for the same chain.

Options
All valid options are shown below:

Input:
  --edg EDG                 EDG JSON file
  --chains CHAINS           chains JSON from Part 2
  --inputs INPUTS           optional trigger inputs JSON
  --project PATH            serverless project root
  --config CFG              source/sink and modeling config

Execution:
  --search {dfs,bfs,random,interval}
  --max-time SECONDS
  --max-states N
  --max-depth N
  --incremental             enable incremental solving (if supported)
  -v {warning,info,debug}

Modeling:
  --cloud-models LIST       enable selected cloud API models
  --symbolic-default        treat unspecified fields as symbolic
  --concretize FIELD        concretize selected fields (repeatable)

Output:
  --out DIR                 output directory

Project Layout (Expected)
SymFlow expects a project root that contains:
- handler source code (per framework conventions)
- IaC configuration (already consumed by Part 1)
- optional event schema definitions / sample payloads

If your codebase uses Serverless Framework, the executor resolves handler entrypoints
based on serverless.yml mappings.