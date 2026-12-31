from io import BytesIO

from openpyxl import load_workbook

from apps.analyst.pipeline import analyze
from tests.test_data import DataCase


class ReportTests(DataCase):
    def test_exports(self):
        ds = self.upload(b"Product,Revenue\nPens,10\nPaper,30\n")
        result = list(analyze(ds, ds.conversations.create(title="x"), "top products", {}))[-1]
        url = f"/api/{ds.pk}/export/{result['id']}/"
        for ext, sig in [("pdf", b"%PDF"), ("csv", b"product"), ("xlsx", b"PK")]:
            res = self.client.get(url + ext + "/")
            self.assertEqual(res.status_code, 200, res.content[:100])
            self.assertIn(sig, res.content)
        book = load_workbook(BytesIO(res.content))
        self.assertEqual(book["Result 1"]["B2"].value, 30)
        self.assertIn("SELECT", book["Query evidence"]["B2"].value)
