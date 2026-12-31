import os
from contextlib import contextmanager
from threading import Timer
from uuid import uuid4

import duckdb
import numpy as np
import pandas as pd

CONFIG = {
    "threads": 2,
    "memory_limit": "512MB",
    "lock_configuration": True,
    "enable_external_access": False,
    "autoinstall_known_extensions": False,
    "autoload_known_extensions": False,
    "allow_unsigned_extensions": False,
    "max_temp_directory_size": "0B",
}


def build_database(path, frame: pd.DataFrame):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(uuid4().hex + ".duckdb")
    try:
        with duckdb.connect(str(temp), config={"threads": 2, "memory_limit": "1GB"}) as db:
            db.register("source_frame", frame)
            db.execute("CREATE TABLE data AS SELECT * FROM source_frame")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def reader(dataset):
    if dataset.state != "ready" or not dataset.path.is_file():
        raise ValueError("This dataset is not ready.")
    with duckdb.connect(str(dataset.path), read_only=True, config=CONFIG) as db:
        yield db


def run(db, sql: str, params=(), limit=500):
    timer = Timer(12, db.interrupt)
    timer.daemon = True
    timer.start()
    try:
        result = db.execute(sql, params)
        cols = [d[0] for d in result.description]
        rows = result.fetchmany(limit + 1)
        if sum(len(v) for row in rows for v in row if isinstance(v, str)) > 3000000:
            raise ValueError("Text results are too large. Select fewer records.")
        if len(rows) > limit:
            raise ValueError("Too many groups. Narrow the date range or filters.")
        return pd.DataFrame(rows, columns=cols).replace([np.inf, -np.inf], np.nan)
    finally:
        timer.cancel()
