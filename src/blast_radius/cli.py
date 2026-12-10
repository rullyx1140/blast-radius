"""Command line interface for Blast Radius (synthetic demo data)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import BlastRadius, BlastRadiusError, DEFAULT_DB

DEFAULT_DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic_topology.json"


def _print(obj: object) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _print_analysis(result: dict) -> None:
    failed = result["failed"]
    print(f"BLAST RADIUS — {failed['name']} ({failed['id']})  severity={result['severity']}")
    print("Synthetic demo data — not live/production.")
    print(f"Impacted: {result['impacted_count']} components, "
          f"{result['customer_facing_impacted']} customer-facing, "
          f"max risk {result['max_risk_score']}")
    print()
    print(f"{'risk':>6}  {'band':<8} {'hops':>4}  component (owner)  strongest path")
    for item in result["impacted"]:
        print(f"{item['risk_score']:>6.3f}  {item['band']:<8} {item['hops']:>4}  "
              f"{item['name']} ({item['owner']})  {' -> '.join(item['strongest_path'])}")
    print()
    print("Recommendations:")
    for rec in result["recommendations"]:
        print(f"  - {rec}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blast-radius",
                                     description="Incident blast-radius analysis on Relate (synthetic demo data).")
    parser.add_argument("--db", default=DEFAULT_DB,
                        help=f"Relate store path (default: {DEFAULT_DB})")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="seed the synthetic topology into the Relate store")
    p_init.add_argument("--data", default=str(DEFAULT_DATA))
    p_init.add_argument("--reset", action="store_true", help="delete existing graph first")

    p_an = sub.add_parser("analyze", help="blast radius if a component fails")
    p_an.add_argument("node")
    p_an.add_argument("--severity", default="sev1", help="sev1-sev4 or 0..1")
    p_an.add_argument("--json", action="store_true")

    p_path = sub.add_parser("path", help="shortest dependency path between two components")
    p_path.add_argument("source")
    p_path.add_argument("target")

    p_spof = sub.add_parser("spof", help="rank single points of failure")
    p_spof.add_argument("--min-customer-facing", type=int, default=1)

    sub.add_parser("graph", help="dump the graph as JSON")
    sub.add_parser("counts", help="node/relationship counts in the store")

    p_inc = sub.add_parser("record-incident", help="persist an incident node in the store")
    p_inc.add_argument("incident_id")
    p_inc.add_argument("node")
    p_inc.add_argument("--severity", default="sev1")
    p_inc.add_argument("--title", default="Synthetic incident")

    sub.add_parser("incidents", help="list persisted incidents")

    p_serve = sub.add_parser("serve", help="serve the local web UI")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        with BlastRadius(args.db) as app:
            if args.command == "init":
                counts = app.seed_file(args.data, reset=args.reset)
                _print({"store": args.db, "seeded": counts, "synthetic": True})
            elif args.command == "analyze":
                result = app.analyze(args.node, args.severity)
                _print(result) if args.json else _print_analysis(result)
            elif args.command == "path":
                _print(app.dependency_path(args.source, args.target))
            elif args.command == "spof":
                _print(app.single_points_of_failure(args.min_customer_facing))
            elif args.command == "graph":
                _print(app.graph())
            elif args.command == "counts":
                _print({"store": args.db, **app.counts()})
            elif args.command == "record-incident":
                _print(app.record_incident(args.incident_id, args.node,
                                           args.severity, args.title))
            elif args.command == "incidents":
                _print(app.incidents())
            elif args.command == "serve":
                from .web import serve
                serve(app, args.host, args.port)
    except BlastRadiusError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
