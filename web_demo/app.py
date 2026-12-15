"""Single-plate Vue demo. Only the bundled example is cached, never user uploads."""
import argparse
import base64
from functools import lru_cache
import io
import os
from pathlib import Path
import sys
import threading
import webbrowser

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / "code"))
if (BASE / ".deps").is_dir():
    sys.path.insert(0, str(BASE / ".deps"))

import cv2
import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError
import pillow_heif
from werkzeug.serving import make_server

from function.def_grid import barcode_center
from function.def_crop import crop_radius
from function.def_retry import recognize

pillow_heif.register_heif_opener()
app = Flask(__name__, static_folder=None)
trusted_hosts = ["127.0.0.1", "localhost"]
lan_ip = os.environ.get("MATRIXMAP_LAN_IP")
if lan_ip and lan_ip not in trusted_hosts:
    trusted_hosts.append(lan_ip)
app.config.update(MAX_CONTENT_LENGTH=32 * 1024**2, TRUSTED_HOSTS=trusted_hosts)
recognition_lock = threading.Lock()
EXAMPLE = BASE.parent / "datas" / "simulation_real_1.jpg"


def decode_photo(data):
    with Image.open(io.BytesIO(data)) as pic:
        if pic.format not in {"PNG", "JPEG", "HEIF", "HEIC", "TIFF", "BMP"}:
            raise ValueError("请上传 JPG、PNG、HEIC、TIF 或 BMP 照片。")
        if max(pic.size) > 14000 or pic.width * pic.height > 48_000_000:
            raise ValueError("照片过大，请将分辨率缩小到 4800 万像素以内。")
        if pic.format in {"HEIF", "HEIC"}:
            pixels = np.asarray(ImageOps.exif_transpose(pic).convert("RGB"))
            return cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR)
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("无法读取照片，请检查图片是否完整。")
    return image


def analyze(data):
    image = decode_photo(data)
    try:
        mapping = recognize(image)
    except (ValueError, np.linalg.LinAlgError, cv2.error) as exc:
        raise ValueError("无法定位 96 孔板。请让整板入镜，A1 朝左上方，12 列横向排列，保持标签清晰。") from exc
    h, w = image.shape[:2]
    radius = int(crop_radius(mapping, image))
    wells = []
    for well in mapping.wells:
        # Use the grid for hit testing, and the detected code for precise crops.
        x, y = map(float, well.center)
        cx, cy = map(float, barcode_center(well.results[0])) if well.status == "decoded" else (x, y)
        wells.append(dict(name=well.name, x=x, y=y, cx=cx, cy=cy, id=well.sample_id,
                          state=well.status, hint=well.presence, candidates=well.candidates))
    scale = min(1., 4096 / max(h, w))
    preview = image if scale == 1 else cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, jpg = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 91])
    if not ok:
        raise ValueError("未能生成预览，请换一张照片。")
    return dict(width=w, height=h, radius=radius, wells=wells,
                unassigned=[result.text for result, _ in mapping.unassigned],
                preview="data:image/jpeg;base64," + base64.b64encode(jpg).decode("ascii"))


@lru_cache(maxsize=1)
def example():
    return analyze(EXAMPLE.read_bytes())


@app.after_request
def disable_cache(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; connect-src 'self'; "
                                                   "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
    return response


@app.get("/api/health")
def health():
    return jsonify(service="MatrixMap", status="ok")


@app.get("/")
def home():
    return send_from_directory(BASE / "dist", "index.html")


@app.get("/assets/<path:name>")
def asset(name):
    return send_from_directory(BASE / "dist" / "assets", name)


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="单张照片不能超过 32 MB。"), 413


@app.get("/api/example")
@app.post("/api/recognize")
def recognize_photo():
    if request.method == "POST" and request.mimetype != "application/octet-stream":
        return jsonify(error="请上传一张孔板照片。"), 415
    try:
        with recognition_lock:
            result = example() if request.method == "GET" else analyze(request.get_data(cache=False))
            return jsonify(result)
    except ValueError as exc:
        return jsonify(error=str(exc)), 422
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError, SyntaxError, cv2.error):
        return jsonify(error="无法读取照片，请检查图片格式、大小和完整性。"), 422


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MatrixMap 单板本机演示")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="启动后在本机浏览器打开")
    args = parser.parse_args()
    server = make_server("127.0.0.1", args.port, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"MatrixMap 已启动  {url}   按 Ctrl+C 退出", flush=True)
    if args.open:
        threading.Timer(.4, webbrowser.open, args=(url,)).start()
    server.serve_forever()
