import base64
import hashlib
import json

import pandas as pd
import psycopg
from cryptography.fernet import Fernet
from django.conf import settings
from psycopg import sql


def vault():
    return Fernet(
        base64.urlsafe_b64encode(
            hashlib.sha256(("insight/source/" + settings.SECRET_KEY).encode()).digest()
        )
    )


def encrypt(spec: dict):
    return vault().encrypt(json.dumps(spec).encode())


def snapshot(encrypted):
    spec = json.loads(vault().decrypt(bytes(encrypted)))
    table = spec.pop("table")
    schema = spec.pop("schema")
    if not spec["host"] or spec["host"] not in settings.SOURCE_HOSTS:
        raise ValueError("Source host is not enabled. Ask your administrator to configure SOURCE_HOSTS.")
    with psycopg.connect(
        **spec,
        connect_timeout=5,
        sslmode=settings.SOURCE_SSLMODE,
        options="-c default_transaction_read_only=on -c statement_timeout=12000 -c search_path=pg_catalog",
    ) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                """SELECT EXISTS(SELECT FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                WHERE n.nspname=%s AND c.relname=%s AND relkind IN ('r','p','m')
                AND has_table_privilege(c.oid,'SELECT') AND NOT has_table_privilege(c.oid,'INSERT,UPDATE,DELETE,TRUNCATE'))""",
                (schema, table),
            )
            if not cur.fetchone()[0]:
                raise ValueError("Use an accessible table and a SELECT-only account.")
        with conn.cursor(name="insight_snapshot") as cur:
            cur.execute(sql.SQL("SELECT * FROM {} LIMIT 100001").format(sql.Identifier(schema, table)))
            rows = cur.fetchmany(100001)
            if len(rows) > 100000:
                raise ValueError("Publish a table of up to 100,000 rows.")
            return pd.DataFrame(rows, columns=[c.name for c in cur.description]).convert_dtypes()
