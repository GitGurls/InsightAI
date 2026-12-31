from tests.test_data import DataCase


class BoardTests(DataCase):
    def test_board(self):
        ds = self.upload(b"Country,Revenue\nUS,20\nUK,40\n")
        url = f"/api/{ds.pk}/boards/"
        res = self.client.post(
            url,
            {"action": "create", "name": "Board", "filters": {"value": "UK", "column": "country"}},
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200, res.content)
        b = res.json()
        self.assertEqual(b["blocks"][0]["rows"][0][0], 40)
        self.client.post(
            url,
            {"board": b["id"], "action": "remove", "widget": b["blocks"][0]["widget"]},
            content_type="application/json",
        )
        self.assertEqual(ds.dashboards.get(name="Board").widgets.count(), len(b["blocks"]) - 1)

    def test_pin_recalculates(self):
        from apps.analyst.pipeline import analyze

        ds = self.upload(b"Country,Revenue\nUS,20\nUK,40\n")
        msg = list(analyze(ds, ds.conversations.create(title="test"), "revenue by country", {}))[-1]
        url = f"/api/{ds.pk}/boards/"
        response = self.client.post(
            url, {"action": "pin", "message": msg["id"], "chart": "bar"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 200)
        result = self.client.post(
            url,
            {"action": "filter", "filters": {"value": "US", "column": "country"}},
            content_type="application/json",
        )
        self.assertEqual(result.json()["blocks"][-1]["rows"], [["US", 20]])
