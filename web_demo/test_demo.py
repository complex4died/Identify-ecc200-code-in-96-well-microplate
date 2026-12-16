import base64
import csv
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from app import app, EXAMPLE, BASE, check_dimensions, decode_photo
from function.def_alignment import suggest_grid
from function.def_grid import map_to_plate


def reading(x, y, value):
    point = SimpleNamespace(x=x, y=y)
    return SimpleNamespace(text=value, position=SimpleNamespace(
        top_left=point, top_right=point, bottom_left=point, bottom_right=point))


def sparse_fixture(indexes, magnification=1.1):
    # Raised caps and lower rack holes have different apparent pitches.
    frame = np.full((700, 1000, 3), 200, np.uint8)
    codes = []
    for i in range(96):
        row, col = divmod(i, 12)
        x, y = 120+70*col, 146+58*row
        if i in indexes:
            codes.append(reading(500+(x-500)*magnification, 350+(y-350)*magnification, str(1000-i)))
        else:
            cv2.circle(frame, (x, y), 24, (60,)*3, -1, lineType=cv2.LINE_AA)
    return frame, codes[::-1]


class WebTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_page(self):
        with self.client.get("/") as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])

    def test_demo_download_matches_bundled_photo(self):
        with self.client.get("/assets/sample_info.csv") as sheet:
            self.assertEqual(sheet.status_code, 200)
            self.assertEqual(sheet.data, (BASE / "public/assets/sample_info.csv").read_bytes())
            rows = list(csv.DictReader(io.StringIO(sheet.data.decode("utf-8-sig"))))
        self.assertEqual([row["sample_id"] for row in rows], [f"DEMO-{i:03d}" for i in range(1, 91)])
        wells = self.client.get("/api/example").get_json()["wells"]
        self.assertEqual(len(wells), 96)
        self.assertEqual([w["name"] for w in wells if not w["id"]], [f"H{i}" for i in range(7, 13)])
        self.assertCountEqual([w["id"] for w in wells if w["id"]], [r["ecc200_id"] for r in rows])

    def test_health_and_host_filter(self):
        expected = {"service": "MatrixMap", "status": "ok"}
        self.assertEqual(self.client.get("/api/health").get_json(), expected)
        self.assertEqual(self.client.get("/api/health", base_url="http://unrelated.invalid").status_code, 400)

    def test_invalid_file(self):
        self.assertEqual(self.client.post("/api/recognize", data=b"no").status_code, 415)
        response = self.client.post("/api/recognize", data=b"no", content_type="application/octet-stream")
        self.assertEqual(response.status_code, 422)
        self.assertIn("error", response.get_json())

    def upload(self, url, data):
        return self.client.post(url, data=data, content_type="application/octet-stream")

    def test_preview_phone_formats_without_grid_or_client_decoder(self):
        for fmt in ("HEIF", "AVIF", "JPEG", "PNG", "WEBP", "TIFF", "BMP"):
            with self.subTest(fmt=fmt), patch("app.recognize") as recognize:
                data = io.BytesIO()
                Image.new("RGB", (128, 192), "red").save(data, format=fmt)
                response = self.upload("/api/preview", data.getvalue())
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response.headers["Cache-Control"])
                result = response.get_json()
                self.assertEqual(result["format"], fmt)
                self.assertFalse(result["primaryOnly"])
                self.assertEqual((result["width"], result["height"]), (128, 192))
                prefix, encoded = result["preview"].split(",")
                self.assertEqual(prefix, "data:image/jpeg;base64")
                with Image.open(io.BytesIO(base64.b64decode(encoded))) as preview:
                    self.assertEqual(preview.size, (128, 192))
                recognize.assert_not_called()

    def test_multiframe_jpeg_primary_and_orientation_on_both_routes(self):
        photo = Image.new("RGB", (192, 128), "red")
        aux = Image.new("RGB", (64, 64), "blue")
        exif = photo.getexif()
        exif[274] = 6
        buffer = io.BytesIO()
        photo.save(buffer, format="MPO", save_all=True, append_images=[aux], exif=exif)
        data = buffer.getvalue()
        with Image.open(io.BytesIO(data)) as source:
            self.assertEqual((source.format, source.n_frames), ("MPO", 2))
        for mime in ("image/jpeg", "application/octet-stream"):
            response = self.client.post("/api/preview", data=data, content_type=mime)
            self.assertEqual(response.status_code, 200)
            result = response.get_json()
            self.assertEqual((result["format"], result["primaryOnly"]), ("JPEG", True))
            self.assertEqual((result["width"], result["height"]), (128, 192))
            with Image.open(io.BytesIO(base64.b64decode(result["preview"].split(",")[1]))) as small:
                self.assertGreater(small.getpixel((10, 10))[0], 220)
        with patch("app.recognize", side_effect=ValueError) as recognize:
            response = self.upload("/api/recognize?rotation=90", data)
            self.assertEqual(response.get_json()["code"], "grid")
            pixels = recognize.call_args.args[0]
            self.assertEqual(pixels.shape, (128, 192, 3))
            self.assertGreater(pixels[0, 0, 2], 220)

    def test_jpeg_fallback_does_not_skip_exif_or_size_checks(self):
        photo = Image.new("RGB", (160, 100), "red")
        exif = photo.getexif()
        exif[274] = 8
        buf = io.BytesIO()
        photo.save(buf, format="JPEG", exif=exif, progressive=True)
        data = buf.getvalue()
        for error in (None, cv2.error("test")):
            with patch("app.cv2.imdecode", side_effect=error, return_value=None):
                result = self.upload("/api/preview", data).get_json()
                self.assertTrue(result["fallback"])
                self.assertEqual((result["width"], result["height"]), (100, 160))
        with patch("app.MAX_PIXELS", 15999), patch("app.decode_pixels") as decoder:
            self.assertEqual(self.upload("/api/preview", data).get_json()["code"], "dimensions")
            decoder.assert_not_called()

    def test_bad_jpeg_unsupported_and_animation_are_distinct(self):
        gif, animated = io.BytesIO(), io.BytesIO()
        frame = Image.new("RGB", (32, 32), "blue")
        frame.save(gif, format="GIF")
        frame.save(animated, format="WEBP", save_all=True, append_images=[Image.new("RGB", (32, 32), "red")],
                   duration=100)
        for raw, code in ((b"\xff\xd8\xff\xe0", "incomplete"), (b"invalid", "decode_failed"),
                          (gif.getvalue(), "unsupported"), (animated.getvalue(), "unsupported")):
            response = self.client.post("/api/preview", data=raw, content_type="image/jpeg")
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.get_json()["code"], code)

    def test_exif_then_manual_rotation_on_original_pixels(self):
        photo = Image.new("RGB", (1800, 900), "blue")
        photo.paste("red", (0, 0, 900, 450))
        exif = photo.getexif()
        exif[274] = 6
        data = io.BytesIO()
        photo.save(data, format="JPEG", exif=exif)
        raw = data.getvalue()
        preview = self.upload("/api/preview", raw).get_json()
        self.assertEqual((preview["width"], preview["height"]), (900, 1800))
        with Image.open(io.BytesIO(base64.b64decode(preview["preview"].split(",")[1]))) as small:
            self.assertEqual(small.size, (720, 1440))
            self.assertGreater(small.getpixel((600, 100))[0], 220)
        original = decode_photo(raw)
        for turns in range(4):
            with self.subTest(turns=turns), patch("app.recognize", side_effect=ValueError) as recognize:
                response = self.upload(f"/api/recognize?rotation={turns*90}", raw)
                self.assertEqual(response.status_code, 422)
                self.assertIn("照片已读取", response.get_json()["error"])
                np.testing.assert_array_equal(recognize.call_args.args[0], np.rot90(original, -turns))

    def test_rotated_photo_preserves_every_well(self):
        data = EXAMPLE.read_bytes()
        original = self.upload("/api/recognize", data).get_json()
        pixels = np.rot90(decode_photo(data))[:, :, ::-1]
        portrait = io.BytesIO()
        Image.fromarray(pixels).save(portrait, format="PNG")
        result = self.upload("/api/recognize?rotation=90", portrait.getvalue()).get_json()
        self.assertEqual(result, original)

    def test_invalid_preview_rotation_and_size_limits(self):
        for data in (b"", b"invalid"):
            response = self.upload("/api/preview", data)
            self.assertEqual(response.status_code, 422)
            self.assertIn("error", response.get_json())
        response = self.upload("/api/recognize?rotation=45", b"invalid")
        self.assertEqual(response.status_code, 422)
        self.assertIn("旋转角度", response.get_json()["error"])
        check_dimensions(8064, 6048)
        check_dimensions(6144, 8192)
        for width, height in ((8192, 6145), (14001, 1000)):
            with self.assertRaisesRegex(ValueError, "照片尺寸"):
                check_dimensions(width, height)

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

    def test_sparse_grid_detects_absolute_rows_and_compensates_for_cap_height(self):
        for indexes, scale in [([40], 1.), (range(36, 57), 1.1), (range(54), 1.1)]:
            with self.subTest(count=len(indexes)):
                frame, codes = sparse_fixture(indexes, scale)
                corners, rack = suggest_grid(frame, [(r.position.top_left.x, r.position.top_left.y)
                                                     for r in codes])
                self.assertIsNotNone(corners)
                self.assertGreater(len(rack), 30)
                plate = map_to_plate(codes, corners=corners)
                self.assertEqual(plate.unassigned, [])
                self.assertEqual([w.sample_id for w in plate.wells],
                                 [str(1000-i) if i in indexes else "" for i in range(96)])

    def test_sparse_auto_failure_holds_readings_until_user_confirms(self):
        frame, codes = sparse_fixture(range(36, 57))
        data = cv2.imencode(".png", frame)[1].tobytes()
        with patch("app.decode_ecc200", return_value=codes), patch("function.def_retry.decode_ecc200", return_value=[]):
            response = self.upload("/api/recognize", data)
            self.assertEqual(response.status_code, 422)
            result = response.get_json()
            self.assertNotIn("wells", result)
            alignment = result["alignment"]
            self.assertEqual([h["id"] for h in alignment["hits"]], [r.text for r in codes])
            self.assertEqual(self.upload("/api/recognize?assist=1", data).get_json(), alignment)
            query = ",".join(f"{v:.3f}" for pair in alignment["corners"] for v in pair)
            with patch("function.def_retry.retry_crop"):
                mapped = self.upload("/api/recognize?corners="+query, data).get_json()
            self.assertEqual(len(mapped["wells"]), 96)
            self.assertEqual(mapped["wells"][36]["id"], "964")
            self.assertEqual(mapped["wells"][36]["name"], "D1")
            self.assertEqual(sum(w["state"] == "unread" for w in mapped["wells"]), 75)
            # The A1 photograph shows the rack opening, not an imaginary cap.
            self.assertAlmostEqual(mapped["wells"][0]["cx"], 120, delta=4)
            self.assertGreater(abs(mapped["wells"][0]["cx"]-mapped["wells"][0]["x"]), 25)

    def test_no_grid_evidence_and_manual_rotation_with_outside_and_ambiguous_codes(self):
        data = cv2.imencode(".png", np.zeros((1000, 700, 3), np.uint8))[1].tobytes()
        codes = [reading(120, 146, "A"), reading(218, 146, "B"), reading(10, 10, "outside")]
        with patch("app.decode_ecc200", return_value=codes), patch("function.def_retry.retry_crop"):
            result = self.upload("/api/recognize?rotation=90&assist=1", data).get_json()
            self.assertIsNone(result["corners"])
            self.assertEqual(len(result["hits"]), 3)
            result = self.upload("/api/recognize?rotation=90&corners=120,146,890,146,890,552,120,552", data).get_json()
            self.assertEqual(result["unassigned"], ["outside"])
            self.assertEqual(result["wells"][0]["id"], "A")
            self.assertEqual(result["wells"][1]["state"], "ambiguous")
            self.assertEqual(result["wells"][1]["id"], "")
            self.assertEqual(result["wells"][1]["candidates"], ["B"])

    def test_reject_invalid_manual_grids_before_scanning(self):
        data = cv2.imencode(".png", np.zeros((700, 1000, 3), np.uint8))[1].tobytes()
        with patch("app.decode_ecc200") as scan:
            for points in ("", "1,2,3", "nan,146,890,146,890,552,120,552",
                           "120,146,1000,146,890,552,120,552", "-1,146,890,146,890,552,120,552",
                           "120,146,120,552,890,552,890,146", "120,146,890,552,890,146,120,552",
                           "120,146,122,146,122,148,120,148", "120,146,890,146,890,152,120,152"):
                response = self.upload("/api/recognize?corners="+points, data)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.get_json()["code"], "corners")
            scan.assert_not_called()
