"""Opt-in end-to-end check for the local Compose deployment. Uses a disposable owner."""

import json
import time
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings

from apps.datasets.models import Dataset


@override_settings(GEMINI_API_KEY="")
def smoke_test():
    client = Client(HTTP_HOST="localhost")
    owner = User.objects.create_user("check_" + uuid4().hex)
    client.force_login(owner)
    try:
        response = client.post(
            "/api/upload/",
            dict(file=SimpleUploadedFile("check.csv", b"Country,Quantity,Price\nUK,3,5\nFR,6,7")),
        )
        assert response.status_code == 200, response.status_code
        pk = response.json()["id"]
        for _ in range(60):
            status = client.get(f"/api/data/{pk}/").json()
            if status["state"] not in ("pending", "processing"):
                break
            time.sleep(1)
        assert status["state"] == "ready", status["state"]
        print("Upload and worker OK")
        assert client.post("/demo/").status_code == 302
        ds = Dataset.objects.get(workspace__owner=owner, source="demo")
        base = f"/api/{ds.pk}/"
        board = client.post(base + "boards/", {}, content_type="application/json").json()
        assert len(board["blocks"]) >= 8 and not any(b.get("error") for b in board["blocks"])
        ask = client.post(
            base + "ask/",
            dict(question="Why did revenue change last month?"),
            content_type="application/json",
        )
        reply = [json.loads(x) for x in ask.streaming_content][-1]
        assert len(reply["result"]["blocks"]) == 3
        for mid, ext in [
            (reply["id"], "pdf"),
            (reply["id"], "xlsx"),
            (0, "pdf"),
            (0, "xlsx"),
            (0, "csv"),
        ]:
            response = client.get(base + f"export/{mid}/{ext}/?board={board['id']}")
            assert response.status_code == 200, (ext, response.status_code)
            print("Analysis" if mid else "Board", ext, len(response.content), "bytes")
        print("Demo, comparison, dashboard and export checks passed")
    finally:
        for ds in Dataset.objects.filter(workspace__owner=owner).exclude(source="demo"):
            ds.original.delete(save=False)
            ds.path.unlink(missing_ok=True)
        client.logout()
        owner.delete()


if __name__ == "__main__":
    smoke_test()
