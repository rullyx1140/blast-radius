# Blast Radius

Click a failing component, see exactly who breaks, how badly, and what to do first — incident context as a graph, embedded with Relate by Neo4j.

> **Synthetic demo data.** The shipped topology (24 invented components, 25 dependencies, 5 teams) is made up for demonstration. It is not live or production data, and no real system was measured.

## Use case

When a service or datastore fails, operators and AI agents need connected context fast: which components depend on it (directly and transitively), which of those are customer-facing, who owns them, and which mitigation to try first. A flat service list cannot answer that; the relationships are the answer.

Blast Radius models a system as a graph and answers, for any component and severity (SEV1–SEV4):

- **Blast radius** — every transitive dependent, ranked by a deterministic risk score.
- **Strongest dependency path** — the highest-transmission chain from each dependent down to the failure.
- **Customer impact** — how many customer-facing components are in the radius.
- **Owners to notify** — teams owning high/critical dependents, via `OWNED_BY` relationships.
- **Mitigation recommendations** — deterministic rules based on component kind, redundancy, severity, and impact bands.
- **Single points of failure** — components ranked by customer-facing impact if they fail.
- **Incident records** — incidents persisted as nodes linked to the affected component.

Risk model (deterministic, no LLM): each `DEPENDS_ON` edge carries a `criticality` transmission factor in (0, 1]. A dependent's transmission is the maximum product of criticalities over all paths to the failed component (computed as a shortest path in −log space). Risk = severity × transmission × 1.15 if customer-facing × redundancy factor (none 1.0 / single 0.85 / multi 0.65), capped at 1. Bands: critical ≥ 0.75, high ≥ 0.5, medium ≥ 0.25, low otherwise.

## How it uses Relate

- Mode: single file
- Why this mode: one inspectable file (`store/blast-radius.rl`) ships in the repo so judges can open the exact graph the demo uses, with no server to deploy. The same file is the live store for the CLI and web UI, and incident records persist in it across runs.
- What the graph models: `(:Component)` nodes (services, datastores, queues, external systems) connected by `[:DEPENDS_ON {criticality, mode, optional}]`, `(:Team)` nodes via `[:OWNED_BY]`, and `(:Incident)-[:AFFECTS]->(:Component)`. Seeding, transitive-dependent traversal (`<-[:DEPENDS_ON*1..8]-`), shortest dependency paths, graph export, and incident writes are all Cypher executed in-process through the official Python package (`relate-db`, `import relate`, `relate.connect(path)`).

## Setup and run

Prerequisites: Python 3.10+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # relate-db==1.6.0
export PYTHONPATH=src

# Seed (or re-seed) the synthetic topology into the persistent store
.venv/bin/python -m blast_radius init

# Blast radius if the Payments DB fails at SEV1
.venv/bin/python -m blast_radius analyze payments-db --severity sev1

# Shortest dependency path
.venv/bin/python -m blast_radius path web-storefront payments-db

# Single points of failure
.venv/bin/python -m blast_radius spof

# Persist an incident, then list incidents
.venv/bin/python -m blast_radius record-incident inc-001 identity-db --severity sev2 --title "Synthetic auth degradation"
.venv/bin/python -m blast_radius incidents

# Local web UI (click components, change severity)
.venv/bin/python -m blast_radius serve --port 8765
# open http://127.0.0.1:8765
```

Tests:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

## Where the data lives

The persistent Relate store is the single file **`store/blast-radius.rl`** in this repo. It contains the seeded synthetic graph (24 components, 5 teams, 25 dependencies) plus one synthetic demo incident. The human-readable source of the topology is `data/synthetic_topology.json`; `init` loads it into the store idempotently (`MERGE`), and `init --reset` rebuilds the store from scratch.

## Project layout

- `src/blast_radius/core.py` — Relate integration, Cypher queries, risk propagation, recommendations
- `src/blast_radius/cli.py` — CLI (`init`, `analyze`, `path`, `spof`, `graph`, `counts`, `record-incident`, `incidents`, `serve`)
- `src/blast_radius/web.py` + `static/index.html` — local web UI (stdlib only, no external assets)
- `data/synthetic_topology.json` — clearly labelled synthetic topology
- `store/blast-radius.rl` — persistent single-file Relate store
- `tests/test_blast_radius.py` — unit tests, including persistence across reopen
- `docs/DEVPOST_DRAFT.md`, `docs/DEMO_SCRIPT.md` — submission draft and 1–2 minute demo script

## Honesty notes

- All data is synthetic; risk scores illustrate the model, not measured production impact.
- No LLM or paid service is used; recommendations are deterministic rules.
- Built with AI coding assistance; the author is responsible for the result.
