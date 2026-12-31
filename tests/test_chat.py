import json

from tests.test_data import DataCase


class ChatTests(DataCase):
    def test_chat(self):
        ds = self.upload(b"Value\n3\n4\n")
        self.assertContains(self.client.get("/app/"), "New analysis")
        res = self.client.post(
            f"/api/{ds.pk}/ask/",
            {"question": "What is the average value?"},
            content_type="application/json",
        )
        events = [json.loads(x) for x in res.streaming_content]
        self.assertEqual(events[-1]["result"]["blocks"][0]["rows"], [[3.5]])
        self.assertEqual(sum("progress" in e for e in events), 7)
        self.assertIn("3.5", events[-2]["finding"])
