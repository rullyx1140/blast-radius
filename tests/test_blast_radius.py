import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from blast_radius import BlastRadius, BlastRadiusError  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data" / "synthetic_topology.json"


class BlastRadiusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "test.rl")
        self.app = BlastRadius(self.db_path)
        self.counts = self.app.seed_file(DATA)

    def tearDown(self):
        self.app.close()
        self.tmp.cleanup()

    def test_seed_counts_and_idempotent(self):
        self.assertEqual(self.counts["components"], 24)
        self.assertEqual(self.counts["teams"], 5)
        self.assertEqual(self.counts["dependencies"], 25)
        again = self.app.seed_file(DATA)
        self.assertEqual(again, self.counts)

    def test_store_persists_across_reopen(self):
        self.app.record_incident("inc-test", "payments-db", "sev1", "Synthetic outage")
        self.app.close()
        self.assertTrue(Path(self.db_path).is_file())
        self.assertGreater(Path(self.db_path).stat().st_size, 0)
        self.app = BlastRadius(self.db_path)
        self.assertEqual(self.app.counts()["components"], 24)
        incidents = self.app.incidents()
        self.assertEqual(len(incidents), 1)
        self.assertEqual(incidents[0]["node"], "payments-db")

    def test_analyze_payments_db(self):
        result = self.app.analyze("payments-db", "sev1")
        ids = [x["id"] for x in result["impacted"]]
        self.assertIn("payment-service", ids)
        self.assertIn("order-service", ids)
        self.assertIn("web-storefront", ids)
        self.assertEqual(result["customer_facing_impacted"], 2)
        scores = [x["risk_score"] for x in result["impacted"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        top = result["impacted"][0]
        self.assertEqual(top["id"], "payment-service")
        self.assertEqual(top["band"], "critical")
        self.assertTrue(result["recommendations"])
        self.assertIn("payments", result["owners_to_notify"])

    def test_severity_scales_risk(self):
        sev1 = self.app.analyze("identity-db", "sev1")["max_risk_score"]
        sev4 = self.app.analyze("identity-db", "sev4")["max_risk_score"]
        self.assertGreater(sev1, sev4)

    def test_dependency_path(self):
        path = self.app.dependency_path("web-storefront", "payments-db")
        self.assertTrue(path["found"])
        self.assertEqual(path["path"][0], "web-storefront")
        self.assertEqual(path["path"][-1], "payments-db")
        self.assertEqual(path["hops"], len(path["path"]) - 1)
        missing = self.app.dependency_path("payments-db", "web-storefront")
        self.assertFalse(missing["found"])

    def test_spof_ranking(self):
        spof = self.app.single_points_of_failure()
        self.assertTrue(spof)
        self.assertTrue(all(x["customer_facing_impacted"] >= 1 for x in spof))
        counts = [x["customer_facing_impacted"] for x in spof]
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_unknown_node_and_bad_severity(self):
        with self.assertRaises(BlastRadiusError):
            self.app.analyze("nope")
        with self.assertRaises(BlastRadiusError):
            self.app.analyze("payments-db", "sev9")

    def test_graph_shape(self):
        graph = self.app.graph()
        self.assertTrue(graph["synthetic"])
        self.assertEqual(len(graph["nodes"]), 24)
        self.assertEqual(len(graph["edges"]), 25)


if __name__ == "__main__":
    unittest.main()
