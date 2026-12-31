from apps.analyst.pipeline import analyze
from services.analysis.evidence_validator import verify
from tests.test_data import DataCase


class MetricsTests(DataCase):
    def setUp(self):
        super().setUp()
        self.ds = self.upload(
            b"Date,Invoice,Customer ID,Quantity,Price,Product,Country\n2024-01-01,A,1,4,10,P,US\n2024-01-31,B,2,3,20,K,UK\n2024-02-10,D,1,3,10,P,UK\n2024-02-29,C3,3,-2,5,K,US\n"
        )

    def query(self, q):
        conv = self.ds.conversations.create(title=q)
        return list(analyze(self.ds, conv, q, {}))[-1]["result"]["blocks"]

    def test_reconcile(self):
        blocks = self.query("Why did revenue decrease last month?")
        self.assertEqual(blocks[0]["rows"][0][:4], [100, 20, -80, -80])
        for b in blocks[1:]:
            self.assertEqual(sum(row[1] for row in b["rows"]), -80)
        with self.assertRaises(ValueError):
            verify([[1]], [dict(row=0, col=0, value=2)])

    def test_metrics(self):
        for q, expected in [
            ("net revenue", 120),
            ("gross revenue", 130),
            ("total orders", 3),
            ("unique customers", 2),
            ("repeat purchase rate", 50),
        ]:
            self.assertEqual(self.query(q)[0]["rows"][0][0], expected)
        for q in [
            "cohort",
            "retention",
            "rfm analysis",
            "pareto",
            "top 10 customers",
            "monthly revenue",
            "which products generate the most revenue?",
        ]:
            self.assertTrue(self.query(q)[0]["rows"])
