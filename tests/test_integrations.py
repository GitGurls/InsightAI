from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.analyst.pipeline import analyze
from services.database.postgres_connector import encrypt, vault
from services.gemini.chart_recommender import Choice
from services.gemini.client import Unavailable
from services.gemini.insight_generator import Guidance
from services.gemini.sql_generator import Draft
from tests.test_data import DataCase


class IntegrationTests(DataCase):
    def setUp(self):
        super().setUp()
        self.ds = self.upload(
            b"Country,Revenue,Email,Date\nDE,3,person@example.org,2024-01-01\nUS,8,user@example.org,2024-08-31"
        )
        self.conv = self.ds.conversations.create(title="Questions")

    def chat(self, q, filters=None):
        return list(analyze(self.ds, self.conv, q, filters or {}))[-1]

    @override_settings(GEMINI_API_KEY="mock")
    def test_structured_retry_and_minimization(self):
        responses = [
            Draft(sql="SELECT SUM(missing) FROM data", missing=""),
            Draft(
                sql="SELECT country,SUM(line_net) AS total FROM data GROUP BY country ORDER BY total DESC",
                missing="",
            ),
            Choice(kind="bar"),
            Guidance(focus=1, investigation="mix"),
        ]
        with patch("services.gemini.client.Analyst.ask", side_effect=responses) as ask:
            out = self.chat("Which market has the smallest turnover?")
        result = out["result"]["blocks"][0]
        self.assertEqual(result["rows"][1], ["DE", 3])
        self.assertEqual(result["claims"][0]["value"], 3)
        self.assertNotIn("person@example.org", str(ask.call_args_list))
        self.assertNotIn("email", ask.call_args_list[0].args[1]["columns"])
        self.assertEqual(ask.call_count, 4)

    @override_settings(GEMINI_API_KEY="mock")
    def test_api_failure(self):
        with patch("services.gemini.client.Analyst.ask", side_effect=Unavailable):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                self.chat("Explain turnover")
            self.assertEqual(self.chat("total revenue")["result"]["blocks"][0]["rows"], [[11]])

    def test_follow_up(self):
        self.chat("Monthly revenue")
        self.chat("Break that down by country")
        out = self.chat("Turn that into a bar chart")
        self.assertEqual(out["result"]["blocks"][0]["chart"], "bar")
        out = self.chat("Show only the last six months")
        self.assertEqual(out["result"]["blocks"][0]["rows"], [["US", 8]])

    def test_cross_workspace(self):
        reply = self.chat("net revenue")
        base = f"/api/{self.ds.pk}/"
        res = self.client.get(base + f"export/{reply['id']}/csv/")
        self.assertEqual(res.status_code, 200)
        report = self.ds.reports.first()
        self.client.force_login(User.objects.create_user("someone"))
        for path in [f"history/{self.conv.pk}/", f"reports/{report.pk}/", f"export/{reply['id']}/csv/"]:
            self.assertEqual(self.client.get(base + path).status_code, 404)
        for path in ["ask/", "boards/", "anomalies/"]:
            self.assertEqual(self.client.post(base + path, {"question": "net revenue"}).status_code, 404)
        self.assertEqual(self.client.get(f"/app/?data={self.ds.pk}").status_code, 404)

    def test_upload_inspect_and_override(self):
        payload = b"Account,Cost\n012,10"
        url = "/api/upload/"
        res = self.client.post(url, dict(file=SimpleUploadedFile("file.csv", payload), inspect="1"))
        self.assertEqual(res.json()["columns"]["cost"], "Cost")
        ds = self.upload(payload, options='{"account":"text"}')
        self.assertEqual(ds.profile["preview"][0]["account"], "012")

    def test_filter_parameter(self):
        with self.assertRaisesRegex(ValueError, "No matching"):
            self.chat("net revenue", dict(column="country", value="DE' OR TRUE --"))
        self.assertNotIn("OR TRUE", self.ds.queries.first().sql)

    def test_connection_encryption(self):
        encrypted = encrypt({"password": "demo-test"})
        self.assertNotIn(b"demo-test", encrypted)
        self.assertIn(b"demo-test", vault().decrypt(encrypted))

    def test_guest_sessions(self):
        import pandas as pd

        from apps.accounts.models import Workspace
        from apps.datasets.models import Dataset
        from services.database.duckdb_engine import build_database

        source = User.objects.create_user("__insight_demo_source__", is_active=False)
        ds = Dataset.objects.create(
            workspace=Workspace.objects.create(owner=source),
            state="ready",
            source="demo",
            name="Demo",
            profile=self.ds.profile,
        )
        build_database(ds.path, pd.DataFrame({"x": [1]}))
        self.client.logout()
        self.assertEqual(self.client.post("/demo/").status_code, 302)
        self.assertEqual(self.client.post("/api/upload/", {}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/data/{ds.pk}/").status_code, 404)
        self.assertNotEqual(self.client.session["_auth_user_id"], str(source.pk))
