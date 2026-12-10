# Demo script (1-2 minutes)

Setup before recording: terminal in repo root, venv ready, `export PYTHONPATH=src`.
Say upfront: "All data here is synthetic."

0:00-0:15 — Problem + pitch
"When a component fails, the hard question is who else breaks. Blast Radius keeps the topology in an embedded Relate graph and answers that in one click. The data is synthetic."

0:15-0:40 — CLI blast radius
Run: `.venv/bin/python -m blast_radius analyze payments-db --severity sev1`
Point at: 5 impacted, 2 customer-facing, Payment/Order Service critical, strongest paths, owners to notify, mitigations.

0:40-0:55 — Path + SPOF
Run: `.venv/bin/python -m blast_radius path web-storefront payments-db`
Run: `.venv/bin/python -m blast_radius spof | head -20`
"Cypher path queries and a single-point-of-failure ranking from the same graph."

0:55-1:35 — Web UI
Run: `.venv/bin/python -m blast_radius serve --port 8765`, open http://127.0.0.1:8765
Click Identity DB, then External PSP; switch severity SEV1 -> SEV3 and show risk scores drop. Click "Show single points of failure".

1:35-1:55 — Persistence + close
Show `store/blast-radius.rl` in the repo and run:
`.venv/bin/python -m blast_radius counts`
"One file, no server. The graph and incident records persist in Relate, ready for an operator or an agent to query."
