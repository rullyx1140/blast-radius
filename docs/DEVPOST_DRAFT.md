# Devpost draft — Blast Radius (DO NOT SUBMIT without explicit user yes)

## Title
Blast Radius — incident context graph on embedded Relate

## Tagline
Click a failing component, see who breaks, how badly, and what to do first.

## What it does
Blast Radius gives operators and AI agents connected incident context. A system topology lives in an embedded Relate graph: components (services, datastores, queues, external systems) connected by DEPENDS_ON relationships with criticality weights, teams via OWNED_BY, and incidents via AFFECTS. Pick a component and a severity and it returns every transitive dependent ranked by a deterministic risk score, the strongest dependency path for each, customer-facing impact, owners to notify, and rule-based mitigation recommendations. It also ranks single points of failure and persists incident records in the same store. A CLI and a local web UI (clickable graph) are included.

## How we built it
Python + the official relate-db package (import relate, relate.connect("store/blast-radius.rl")). Seeding, variable-length Cypher traversal for transitive dependents, shortest dependency paths, and incident writes all run in-process against a single-file persistent Relate store that ships in the repo. Risk propagation is deterministic: edge criticality is a transmission factor, a dependent's transmission is the maximum path product (Dijkstra in -log space), adjusted for severity, customer-facing status, and redundancy. No LLM, no server, no paid services. Web UI is stdlib http.server with a hand-drawn SVG graph; Relate connections are thread-affine, so the server is intentionally serial.

## Challenges
Learning Relate's Cypher dialect and Python API from the official docs (parameterized UNWIND/MERGE seeding, path queries), and discovering the thread-affinity constraint when the first threaded web server failed — fixed by serving serially.

## Accomplishments
A working, tested end-to-end project: 24-component synthetic topology, blast-radius analysis, SPOF ranking, persisted incidents, CLI + web UI, 8 unit tests including persistence across store reopen.

## What we learned
Embedded graph storage makes "context, connected" practical for agents: the graph ships as one file, queries are Cypher, and there is no infrastructure between the question and the answer.

## What's next
Import real topologies from service catalogs/OpenTelemetry, add runbook nodes linked to components, and expose the analysis over MCP so agents can query blast radius directly.

## Built with
Python, Relate by Neo4j (relate-db 1.6.0), Cypher. AI coding assistance was used; author reviewed and tested the result.

## Data honesty
All shipped data is synthetic and labelled as such. No live or production data.

## Submission checklist (for later, only on explicit yes)
- [ ] Public GitHub repo with topic `relate` (and recommended `relate-neo4j-hackathon`)
- [ ] README per template (done locally)
- [ ] Persistent store store/blast-radius.rl in repo (done locally)
- [ ] Demo video 1-2 minutes (script in docs/DEMO_SCRIPT.md)
- [ ] Submit on Devpost before deadline 12 Dec 2026 09:00 WIB
