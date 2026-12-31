import json
import shutil
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import pandas as pd
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Workspace
from apps.dashboards.service import create_board, render_board
from apps.datasets.tasks import persist

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"


class Command(BaseCommand):
    help = "Import both UCI Online Retail II worksheets and cache the public preview."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path)
        parser.add_argument("--preview-only", action="store_true")

    def handle(self, *args, **opts):
        folder = settings.MEDIA_ROOT / "demo"
        folder.mkdir(parents=True, exist_ok=True)
        archive = folder / "retail.zip"
        user, created = User.objects.get_or_create(
            username="__insight_demo_source__", defaults={"is_active": False}
        )
        if user.is_active:
            raise CommandError("Reserved demo source user is in use.")
        ws, _ = Workspace.objects.get_or_create(owner=user, defaults={"name": "Retail demo"})
        ds, _ = ws.datasets.get_or_create(source="demo", defaults={"name": "Online Retail II"})
        if not opts["preview_only"]:
            if opts["file"]:
                path = opts["file"].resolve()
                dest = folder / ("original" + path.suffix)
                if path != dest.resolve():
                    shutil.copyfile(path, dest)
                path = dest
            else:
                if not archive.exists():
                    with urlopen(URL, timeout=180) as r, archive.with_suffix(".part").open("wb") as f:
                        shutil.copyfileobj(r, f)
                    archive.with_suffix(".part").replace(archive)
                path = archive
            if path.suffix.lower() == ".zip":
                with ZipFile(path) as z:
                    source = BytesIO(z.read("online_retail_II.xlsx"))
            else:
                source = path
            sheets = []
            with pd.ExcelFile(source, engine="calamine") as book:
                for name in ["Year 2009-2010", "Year 2010-2011"]:
                    frame = book.parse(name)
                    frame["source_sheet"] = name
                    self.stdout.write(f"{name}: {len(frame):,} rows")
                    sheets.append(frame)
            combined = pd.concat(sheets, ignore_index=True)
            del sheets, frame
            persist(ds, combined, True)
            self.stdout.write(str(ds.profile["notes"]))
        board = create_board(ds, "Overview")
        result = render_board(ds, board, {})
        if any(b.get("error") for b in result["blocks"]):
            raise CommandError("Unable to build demo preview.")
        public = {
            b["key"]: {k: b[k] for k in ("title", "rows", "columns", "chart")} for b in result["blocks"]
        }
        from apps.analytics.metrics import local
        from services.database.duckdb_engine import reader
        from services.database.query import execute

        with reader(ds) as db:
            for key, metric in [
                ("revenue", "revenue"),
                ("orders", "orders"),
                ("customers", "customers"),
                ("aov", "average order value"),
            ]:
                plan = local(ds, "monthly " + metric, {})
                df, _ = execute(ds, db, plan, {})
                public[key]["series"] = json.loads(df.to_json(orient="values", date_format="iso"))
        (folder / "preview.json").write_text(json.dumps(public), encoding="utf8")
        self.stdout.write(
            self.style.SUCCESS(f"Imported {ds.profile['rows']:,} rows. {result['summary']}")
        )
