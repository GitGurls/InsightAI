import tempfile
from io import BytesIO
from pathlib import Path

import pandas as pd
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.datasets.models import Dataset
from services.analysis.data_profiler import profile_frame
from services.database.duckdb_engine import reader, run


class DataCase(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        opts = override_settings(
            MEDIA_ROOT=Path(tmp.name), GEMINI_API_KEY="", CELERY_TASK_ALWAYS_EAGER=True
        )
        opts.enable()
        self.addCleanup(opts.disable)
        self.owner = User.objects.create_user("owner")
        self.client.force_login(self.owner)

    def upload(self, content, name="test.csv", **kw):
        res = self.client.post("/api/upload/", dict(file=SimpleUploadedFile(name, content), **kw))
        self.assertEqual(res.status_code, 200, res.content)
        ds = Dataset.objects.get(pk=res.json()["id"])
        self.assertEqual(ds.state, "ready", ds.error)
        return ds


class UploadTests(DataCase):
    def test_csv(self):
        ds = self.upload(
            b"Date,Quantity,Price,Invoice,Customer ID\n2024-01-01,3,5,1,001\n2024-01-03,-2,5,C2,\n"
        )
        self.assertEqual(ds.profile["columns"]["date"]["kind"], "date")
        self.assertEqual(ds.profile["missing"], 1)
        with reader(ds) as db:
            self.assertEqual(run(db, "select sum(line_net) from data").iloc[0, 0], 5)
        self.client.force_login(User.objects.create_user("other"))
        self.assertEqual(self.client.get(f"/api/data/{ds.pk}/").status_code, 404)

    def test_excel(self):
        buf = BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as book:
            for key in ["one", "two"]:
                pd.DataFrame({"a": [key]}).to_excel(book, sheet_name=key, index=False)
        ds = self.upload(buf.getvalue(), "test.xlsx", sheet="two")
        self.assertEqual(ds.profile["preview"][0]["a"], "two")

    def test_duplicates(self):
        frame, meta = profile_frame(pd.DataFrame({"Quantity": [2, 2, 1], "UnitPrice": [2, 2, -1]}), {})
        self.assertEqual(meta["duplicates"], 1)
        self.assertEqual(frame.line_net.sum(), 8)
