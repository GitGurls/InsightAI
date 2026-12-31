import pandas as pd

from services.analysis.anomaly_detection import detect
from tests.test_data import DataCase


class DetectionTests(DataCase):
    def test_alerts(self):
        self.assertEqual(detect(pd.DataFrame({"x": [1], "y": [20]})), [])
        df = pd.DataFrame({"x": range(40), "y": [10] * 39 + [1000]})
        self.assertEqual(detect(df)[-1][4], "High")
        ds = self.upload(df.rename(columns={"y": "Revenue"}).to_csv(index=False).encode())
        r = self.client.post(
            f"/api/{ds.pk}/anomalies/", {"mode": "transactions"}, content_type="application/json"
        )
        self.assertEqual(r.json()["block"]["rows"][0][1], 1000)
