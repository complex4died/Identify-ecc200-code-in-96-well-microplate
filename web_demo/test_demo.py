import unittest
from app import app, EXAMPLE, BASE


class WebTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_page(self):
        with self.client.get("/") as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])

    def test_health_and_host_filter(self):
        expected = {"service": "MatrixMap", "status": "ok"}
        self.assertEqual(self.client.get("/api/health").get_json(), expected)
        self.assertEqual(self.client.get("/api/health", base_url="http://unrelated.invalid").status_code, 400)

    def test_invalid_file(self):
        self.assertEqual(self.client.post("/api/recognize", data=b"no").status_code, 415)
        response = self.client.post("/api/recognize", data=b"no", content_type="application/octet-stream")
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.get_json())

    def test_upload(self):
        response = self.client.post("/api/recognize", data=EXAMPLE.read_bytes(),
                                    content_type="application/octet-stream")
        self.assertEqual(response.status_code, 200)
        rows = response.get_json()["wells"]
        self.assertEqual([w["name"] for w in rows],
                         [f"{r}{c}" for r in "ABCDEFGH" for c in range(1,13)])
        self.assertGreaterEqual(sum(bool(w["id"]) for w in rows), 85)
        self.assertFalse(any(w["id"] for w in rows[-6:]))
        self.assertTrue(any(w["state"] == "recovered" for w in rows))

    def test_wrong_grid(self):
        response = self.client.post("/api/recognize",
                                    data=(BASE.parent/"datas/ecc200_demo.png").read_bytes(),
                                    content_type="application/octet-stream")
        self.assertEqual(response.status_code, 422)
