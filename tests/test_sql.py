from services.database.duckdb_engine import reader
from services.database.query import Plan, execute
from services.database.sql_validator import validate
from tests.test_data import DataCase


class QueryTests(DataCase):
    def test_sql(self):
        ds = self.upload(b"Region,Revenue\nNorth,42\nSouth,8")
        sql, p = validate(
            "WITH x AS (SELECT region, SUM(revenue) AS total FROM data WHERE revenue > 5 GROUP BY region) SELECT region,total FROM x ORDER BY total DESC",
            ds.profile["columns"],
        )
        self.assertEqual(p, [5])
        with reader(ds) as db:
            with reader(ds) as second:
                self.assertEqual(second.execute("SELECT COUNT(*) FROM data").fetchone()[0], 2)
                self.assertTrue(
                    second.execute("SELECT current_setting('lock_configuration')").fetchone()[0]
                )
            frame, _ = execute(ds, db, Plan("Test", sql, p), {"column": "region", "value": "South"})
            self.assertEqual(frame.iloc[0, 1], 8)
            with self.assertRaises(Exception):
                db.execute("DELETE FROM data")

    def test_block(self):
        for sql in [
            "UPDATE data SET x=2",
            "SELECT SUM(x) FROM other",
            "SELECT sum(secret) FROM data",
            "SELECT COUNT(*) FROM data; DROP TABLE data",
            "SELECT COUNT(*) FROM read_csv('x')",
            "SELECT SUM(x),version() FROM data",
            "ATTACH 'a' AS a",
            "SELECT COUNT(*) FROM main.data",
            "COPY data TO 'x'",
            "SELECT sum(x) FROM data JOIN data z USING(x)",
            "INSTALL httpfs",
            "LOAD httpfs",
        ]:
            with self.subTest(sql=sql), self.assertRaises(ValueError):
                validate(sql, {"x": {"kind": "number"}})
