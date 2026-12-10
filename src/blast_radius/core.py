"""Blast Radius core: real Relate embedded graph + deterministic risk model.

All topology data shipped with this project is synthetic demo data.
"""
from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
from typing import Any

import relate

DEFAULT_DB = "store/blast-radius.rl"
SEVERITIES = {"sev1": 1.0, "sev2": 0.75, "sev3": 0.5, "sev4": 0.25}
REDUNDANCY_FACTOR = {"none": 1.0, "single": 0.85, "multi": 0.65}


class BlastRadiusError(ValueError):
    pass


def _rows(cursor: Any) -> list[dict[str, Any]]:
    return [dict(row) for row in cursor]


class BlastRadius:
    def __init__(self, db_path: str | Path = DEFAULT_DB):
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.db = relate.connect(self.db_path)

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> "BlastRadius":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def query(self, cypher: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return _rows(self.db.execute(cypher, params or {}))

    # ---------- seeding ----------
    def seed(self, topology: dict[str, Any], reset: bool = False) -> dict[str, int]:
        nodes = topology.get("nodes", [])
        teams = topology.get("teams", [])
        deps = topology.get("dependencies", [])
        ids = [n["id"] for n in nodes]
        if len(ids) != len(set(ids)):
            raise BlastRadiusError("duplicate node id in topology")
        known = set(ids)
        team_ids = {t["id"] for t in teams}
        for dep in deps:
            if dep["from"] not in known or dep["to"] not in known:
                raise BlastRadiusError(f"dependency references unknown node: {dep}")
            if not 0 < float(dep["criticality"]) <= 1:
                raise BlastRadiusError(f"criticality must be in (0,1]: {dep}")
        for node in nodes:
            if node.get("owner") not in team_ids:
                raise BlastRadiusError(f"node {node['id']} has unknown owner {node.get('owner')}")

        if reset:
            self.query("MATCH (n) DETACH DELETE n")
        self.query(
            "UNWIND $rows AS row MERGE (t:Team {id: row.id}) SET t.name = row.name",
            {"rows": teams},
        )
        self.query(
            """
            UNWIND $rows AS row
            MERGE (n:Component {id: row.id})
            SET n.name = row.name, n.kind = row.kind, n.tier = row.tier,
                n.customer_facing = row.customer_facing,
                n.redundancy = row.redundancy, n.owner = row.owner,
                n.synthetic = true
            """,
            {"rows": nodes},
        )
        self.query(
            """
            UNWIND $rows AS row
            MATCH (a:Component {id: row.from}), (b:Component {id: row.to})
            MERGE (a)-[r:DEPENDS_ON]->(b)
            SET r.criticality = row.criticality, r.mode = row.mode,
                r.optional = row.optional
            """,
            {"rows": deps},
        )
        self.query(
            """
            MATCH (n:Component)
            MATCH (t:Team)
            WHERE t.id = n.owner
            MERGE (n)-[:OWNED_BY]->(t)
            """
        )
        return self.counts()

    def seed_file(self, path: str | Path, reset: bool = False) -> dict[str, int]:
        return self.seed(json.loads(Path(path).read_text(encoding="utf-8")), reset=reset)

    def counts(self) -> dict[str, int]:
        row = self.query(
            """
            MATCH (c:Component) WITH count(c) AS components
            MATCH (t:Team) WITH components, count(t) AS teams
            MATCH ()-[r:DEPENDS_ON]->() WITH components, teams, count(r) AS dependencies
            OPTIONAL MATCH (i:Incident)
            RETURN components, teams, dependencies, count(i) AS incidents
            """
        )[0]
        return {k: int(v) for k, v in row.items()}

    # ---------- graph reads (Cypher against Relate) ----------
    def graph(self) -> dict[str, Any]:
        nodes = self.query(
            """
            MATCH (n:Component)
            RETURN n.id AS id, n.name AS name, n.kind AS kind, n.tier AS tier,
                   n.customer_facing AS customer_facing,
                   n.redundancy AS redundancy, n.owner AS owner
            ORDER BY n.tier, n.id
            """
        )
        edges = self.query(
            """
            MATCH (a:Component)-[r:DEPENDS_ON]->(b:Component)
            RETURN a.id AS from, b.id AS to, r.criticality AS criticality,
                   r.mode AS mode, r.optional AS optional
            ORDER BY a.id, b.id
            """
        )
        teams = self.query("MATCH (t:Team) RETURN t.id AS id, t.name AS name ORDER BY t.id")
        return {"synthetic": True, "nodes": nodes, "edges": edges, "teams": teams}

    def node(self, node_id: str) -> dict[str, Any]:
        rows = self.query(
            """
            MATCH (n:Component {id: $id})
            OPTIONAL MATCH (n)-[:OWNED_BY]->(t:Team)
            RETURN n.id AS id, n.name AS name, n.kind AS kind, n.tier AS tier,
                   n.customer_facing AS customer_facing,
                   n.redundancy AS redundancy, n.owner AS owner,
                   t.name AS owner_name
            """,
            {"id": node_id},
        )
        if not rows:
            raise BlastRadiusError(f"unknown component: {node_id}")
        return rows[0]

    def dependency_path(self, source: str, target: str) -> dict[str, Any]:
        self.node(source)
        self.node(target)
        rows = self.query(
            """
            MATCH p = (a:Component {id: $source})-[:DEPENDS_ON*1..8]->(b:Component {id: $target})
            RETURN [n IN nodes(p) | n.id] AS path, length(p) AS hops
            ORDER BY hops LIMIT 1
            """,
            {"source": source, "target": target},
        )
        if not rows:
            return {"source": source, "target": target, "found": False, "path": [], "hops": None}
        return {"source": source, "target": target, "found": True,
                "path": rows[0]["path"], "hops": int(rows[0]["hops"])}

    def dependents(self, node_id: str) -> list[dict[str, Any]]:
        """Transitive dependents, found by a variable-length Cypher traversal."""
        self.node(node_id)
        return self.query(
            """
            MATCH (failed:Component {id: $id})<-[:DEPENDS_ON*1..8]-(dep:Component)
            RETURN DISTINCT dep.id AS id, dep.name AS name, dep.kind AS kind,
                   dep.tier AS tier, dep.customer_facing AS customer_facing,
                   dep.redundancy AS redundancy, dep.owner AS owner
            ORDER BY dep.tier, dep.id
            """,
            {"id": node_id},
        )

    # ---------- deterministic risk propagation ----------
    @staticmethod
    def severity_value(severity: str | float) -> float:
        if isinstance(severity, str) and severity.lower() in SEVERITIES:
            return SEVERITIES[severity.lower()]
        try:
            value = float(severity)
        except (TypeError, ValueError) as exc:
            raise BlastRadiusError(f"invalid severity: {severity!r} (use sev1-sev4 or 0..1)") from exc
        if not 0 <= value <= 1:
            raise BlastRadiusError("severity must be between 0 and 1")
        return value

    def _strongest_paths_to(self, failed_id: str, edges: list[dict[str, Any]]) -> dict[str, tuple[float, list[str]]]:
        """Max-product path from every dependent down to the failed node.

        Edge criticality is a transmission factor in (0,1]; maximizing the
        product is a shortest-path problem in -log space (Dijkstra).
        """
        incoming: dict[str, list[tuple[str, float]]] = {}
        for edge in edges:
            incoming.setdefault(edge["to"], []).append((edge["from"], float(edge["criticality"])))
        dist: dict[str, float] = {failed_id: 0.0}
        prev: dict[str, str] = {}
        heap: list[tuple[float, str]] = [(0.0, failed_id)]
        while heap:
            d, current = heapq.heappop(heap)
            if d > dist.get(current, math.inf):
                continue
            for dependent, criticality in incoming.get(current, []):
                nd = d - math.log(criticality)
                if nd < dist.get(dependent, math.inf) - 1e-12:
                    dist[dependent] = nd
                    prev[dependent] = current
                    heapq.heappush(heap, (nd, dependent))
        result: dict[str, tuple[float, list[str]]] = {}
        for node_id, d in dist.items():
            if node_id == failed_id:
                continue
            path = [node_id]
            while path[-1] != failed_id:
                path.append(prev[path[-1]])
            result[node_id] = (math.exp(-d), path)
        return result

    @staticmethod
    def _band(score: float) -> str:
        if score >= 0.75:
            return "critical"
        if score >= 0.5:
            return "high"
        if score >= 0.25:
            return "medium"
        return "low"

    def analyze(self, node_id: str, severity: str | float = "sev1") -> dict[str, Any]:
        failed = self.node(node_id)
        sev = self.severity_value(severity)
        graph = self.graph()
        nodes = {n["id"]: n for n in graph["nodes"]}
        # Confirm the transitive set with Cypher, then score strongest paths.
        cypher_dependents = {row["id"] for row in self.dependents(node_id)}
        strongest = self._strongest_paths_to(node_id, graph["edges"])

        impacted = []
        for dep_id, (transmission, path) in strongest.items():
            if dep_id not in cypher_dependents:
                continue
            dep = nodes[dep_id]
            score = sev * transmission
            if dep["customer_facing"]:
                score *= 1.15
            score *= REDUNDANCY_FACTOR.get(dep["redundancy"], 1.0)
            score = min(1.0, score)
            impacted.append({
                "id": dep_id, "name": dep["name"], "kind": dep["kind"],
                "tier": dep["tier"], "customer_facing": bool(dep["customer_facing"]),
                "owner": dep["owner"], "hops": len(path) - 1,
                "transmission": round(transmission, 4),
                "risk_score": round(score, 4), "band": self._band(score),
                "strongest_path": path,
            })
        impacted.sort(key=lambda x: (-x["risk_score"], x["hops"], x["id"]))

        owners = sorted({x["owner"] for x in impacted if x["band"] in ("critical", "high")})
        customer = [x for x in impacted if x["customer_facing"]]
        recommendations = self._recommendations(failed, impacted, owners, sev)
        return {
            "synthetic": True,
            "failed": failed,
            "severity": sev,
            "impacted_count": len(impacted),
            "customer_facing_impacted": len(customer),
            "max_risk_score": impacted[0]["risk_score"] if impacted else 0.0,
            "owners_to_notify": owners,
            "impacted": impacted,
            "recommendations": recommendations,
        }

    @staticmethod
    def _recommendations(failed: dict[str, Any], impacted: list[dict[str, Any]],
                         owners: list[str], sev: float) -> list[str]:
        recs: list[str] = []
        name = failed["name"]
        if sev >= 0.75:
            recs.append(f"Declare an incident for {name} and page {failed.get('owner_name') or failed['owner']}.")
        if failed["kind"] == "external":
            recs.append(f"{name} is external: open a vendor ticket and enable the fallback/degraded mode; you cannot restart it.")
        elif failed["redundancy"] == "none":
            recs.append(f"{name} has no redundancy: treat recovery as the critical path and shed non-essential load.")
        elif failed["redundancy"] == "single":
            recs.append(f"Fail {name} over to its standby if healthy; verify replication lag before promoting.")
        else:
            recs.append(f"Check whether {name}'s redundant replicas are absorbing traffic before escalating.")
        critical = [x["name"] for x in impacted if x["band"] == "critical"]
        if critical:
            recs.append("Protect critical dependents first: " + ", ".join(critical[:4]) + ".")
        customer = [x["name"] for x in impacted if x["customer_facing"]]
        if customer:
            recs.append("Customer-facing impact expected on: " + ", ".join(customer) +
                        " — prepare a status-page update.")
        if owners:
            recs.append("Notify owning teams of high/critical dependents: " + ", ".join(owners) + ".")
        async_only = [x["name"] for x in impacted if x["band"] == "low"]
        if async_only:
            recs.append("Low-risk dependents can likely ride out the incident via retries/queues: " +
                        ", ".join(async_only[:4]) + ".")
        if not impacted:
            recs.append(f"No dependents found for {name}; blast radius is contained to the component itself.")
        return recs

    def single_points_of_failure(self, min_customer_facing: int = 1) -> list[dict[str, Any]]:
        graph = self.graph()
        results = []
        for node in graph["nodes"]:
            analysis = self.analyze(node["id"], severity=1.0)
            if analysis["customer_facing_impacted"] >= min_customer_facing:
                results.append({
                    "id": node["id"], "name": node["name"], "kind": node["kind"],
                    "redundancy": node["redundancy"], "owner": node["owner"],
                    "impacted_count": analysis["impacted_count"],
                    "customer_facing_impacted": analysis["customer_facing_impacted"],
                    "total_risk": round(sum(x["risk_score"] for x in analysis["impacted"]), 4),
                })
        results.sort(key=lambda x: (-x["customer_facing_impacted"], -x["total_risk"], x["id"]))
        return results

    # ---------- incidents (persisted in the same Relate store) ----------
    def record_incident(self, incident_id: str, node_id: str, severity: str | float,
                        title: str) -> dict[str, Any]:
        self.node(node_id)
        sev = self.severity_value(severity)
        self.query(
            """
            MATCH (n:Component {id: $node_id})
            MERGE (i:Incident {id: $incident_id})
            SET i.title = $title, i.severity = $severity, i.synthetic = true
            MERGE (i)-[:AFFECTS]->(n)
            """,
            {"incident_id": incident_id, "node_id": node_id,
             "severity": sev, "title": title},
        )
        return {"id": incident_id, "node": node_id, "severity": sev, "title": title}

    def incidents(self) -> list[dict[str, Any]]:
        return self.query(
            """
            MATCH (i:Incident)-[:AFFECTS]->(n:Component)
            RETURN i.id AS id, i.title AS title, i.severity AS severity,
                   n.id AS node, n.name AS node_name
            ORDER BY i.id
            """
        )
