"""Single-plate Vue demo. Only the bundled example is cached, never user uploads."""
import argparse
import base64
from functools import lru_cache
import io
import logging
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
from PIL import Image, ImageOps, JpegImagePlugin
import pillow_heif
from werkzeug.serving import make_server

from function.def_alignment import suggest_grid, validate_corners
from function.def_grid import barcode_center, map_to_plate
from function.def_crop import crop_radius
from function.def_decode import decode_ecc200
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
MAX_PIXELS = 8192 * 6144  # Includes 8064 × 6048 and 8192 × 6144 phone photos.
ROTATIONS = {"90": cv2.ROTATE_90_CLOCKWISE, "180": cv2.ROTATE_180,
             "270": cv2.ROTATE_90_COUNTERCLOCKWISE}
FORMATS = {"PNG", "JPEG", "HEIF", "HEIC", "AVIF", "TIFF", "BMP", "WEBP"}
IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/heif", "image/heic", "image/avif",
               "image/png", "image/webp", "image/tiff", "image/bmp"}
DECODE_ERRORS = (OSError, SyntaxError, ValueError, cv2.error)


class PhotoError(ValueError):
    def __init__(self, code, message, fmt=None, alignment=None):
        super().__init__(message)
        self.code = code
        self.fmt = fmt
        self.alignment = alignment


def check_dimensions(width, height):
    if min(width, height) < 1 or max(width, height) > 14000 or width * height > MAX_PIXELS:
        raise PhotoError("dimensions", f"照片尺寸为 {width} × {height}，请缩小到约 5000 万像素以内，单边不超过 14000 像素。")


def phone_format(data):
    # A hint for error reporting if the decoder cannot open the header.
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data[4:8] == b"ftyp":
        if data[8:12] in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}:
            return "HEIF"
        if data[8:12] in {b"avif", b"avis"}:
            return "AVIF"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def decode_pixels(data, pic):
    # Preserve the existing OpenCV readings. Use the same oriented Pillow
    # image when OpenCV cannot decode it, or for formats handled by Pillow.
    if pic.format not in {"HEIF", "HEIC", "AVIF", "WEBP"}:
        try:
            image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        except cv2.error:
            image = None
        if image is not None:
            return image, False
        fallback = True
    else:
        fallback = False
    ImageOps.exif_transpose(pic, in_place=True)
    pixels = np.asarray(pic if pic.mode == "RGB" else pic.convert("RGB"))
    return cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR), fallback


def decode_photo(data, details=None):
    if not data:
        raise PhotoError("empty", "照片内容为空，请先将原图下载到手机或电脑，再重新选择。")
    fmt = phone_format(data)
    if fmt == "JPEG" and b"\xff\xd9" not in data:
        raise PhotoError("incomplete", "JPEG 文件不完整。请先将原图下载到本机，再从「文件」中选择。", fmt)
    try:
        # Read the primary image only. A JPEG with an MPF auxiliary image
        # can otherwise be classified as MPO or fail while parsing that index.
        opener = JpegImagePlugin.JpegImageFile if fmt == "JPEG" else Image.open
        with opener(io.BytesIO(data)) as pic:
            if pic.format not in FORMATS:
                raise PhotoError("unsupported", "暂不支持该格式，请选择 JPEG、HEIF、HEIC、WebP、PNG、AVIF、TIF 或 BMP 照片。")
            fmt = pic.format
            check_dimensions(*pic.size)
            if fmt == "WEBP" and getattr(pic, "is_animated", False):
                raise PhotoError("unsupported", "请选择静态 WebP 照片，暂不支持动画。", fmt)
            primary = fmt == "JPEG" and "mp" in pic.info
            image, fallback = decode_pixels(data, pic)
            check_dimensions(image.shape[1], image.shape[0])
            if details is not None:
                details.update(format=fmt, primaryOnly=primary, fallback=fallback)
            return image
    except PhotoError:
        raise
    except Image.DecompressionBombError as exc:
        raise PhotoError("dimensions", "照片像素过多，请缩小到约 5000 万像素以内。", fmt) from exc
    except DECODE_ERRORS as exc:
        raise PhotoError("decode_failed", "无法解码照片。请先下载完整原图，或导出为普通 JPEG 或 PNG 后重试。", fmt) from exc


def photo_preview(image, max_edge):
    h, w = image.shape[:2]
    scale = min(1., max_edge / max(h, w))
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    try:
        preview = image if scale == 1 else cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        ok, jpg = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 91])
        if not ok:
            raise ValueError()
    except (ValueError, cv2.error) as exc:
        raise PhotoError("preview", "照片已读取，但无法生成预览，请换一张照片。") from exc
    return dict(width=w, height=h,
                preview="data:image/jpeg;base64," + base64.b64encode(jpg).decode("ascii"))


def parse_corners(value, shape):
    if value is None:
        return None
    try:
        if len(value) > 256 or value.count(",") != 7:
            raise ValueError("请提供四个角孔的中心坐标。")
        points = np.array([float(n) for n in value.split(",")]).reshape(4, 2)
    except (ValueError, OverflowError) as exc:
        raise PhotoError("corners", "请提供四个角孔的中心坐标。") from exc
    try:
        return validate_corners(points, shape)
    except ValueError as exc:
        raise PhotoError("corners", str(exc)) from exc


def alignment_preview(image, results, try_codes=False):
    centers = [barcode_center(r).tolist() for r in results]
    hits = [dict(id=r.text, x=x, y=y) for r, (x, y) in zip(results, centers)]
    corners = None
    if try_codes:
        try:
            wells = map_to_plate(results).wells
            corners = validate_corners([wells[i].center for i in (0, 11, 95, 84)], image.shape).tolist()
        except (ValueError, cv2.error, np.linalg.LinAlgError):
            pass
    if corners is None:
        corners, _ = suggest_grid(image, centers)
    return dict(hits=hits, corners=corners)


def analyze(data, rotation="0", corner_text=None, assist=False):
    if rotation != "0" and rotation not in ROTATIONS:
        raise PhotoError("rotation", "旋转角度只能为 0°、90°、180° 或 270°。")
    details = {}
    image = decode_photo(data, details)
    # Turn the full-resolution pixels before finding wells, crops and coordinates.
    if rotation != "0":
        image = cv2.rotate(image, ROTATIONS[rotation])
    corners = parse_corners(corner_text, image.shape)
    results = decode_ecc200(image)
    if assist:
        return alignment_preview(image, results, try_codes=True)
    try:
        mapping = recognize(image, corners=corners, results=results)
    except (ValueError, np.linalg.LinAlgError, cv2.error) as exc:
        if corners is not None:
            raise PhotoError("corners", "网格无效，请检查四角位置并重新确认。") from exc
        message = (f"照片已读取，检测到 {len(results)} 个管码，无法定位 96 孔板。请核对方向并调整网格。"
                   if results else "照片已读取，但未检测到管码。请检查对焦或手动定位后逐孔补读。")
        raise PhotoError("grid", message, details["format"], alignment_preview(image, results)) from exc
    radius = int(crop_radius(mapping, image))
    rack = {}
    if corners is not None:
        suggested, observed = suggest_grid(image, [barcode_center(r) for r in results])
        # Manual edits take priority if the two grids no longer agree.
        if suggested is not None and np.max(np.linalg.norm(corners-suggested, axis=1)) < .3*radius:
            rack = observed
    wells = []
    for index, well in enumerate(mapping.wells):
        # Use the grid for hit testing, and the detected code for precise crops.
        x, y = map(float, well.center)
        cx, cy = map(float, barcode_center(well.results[0])) if well.status == "decoded" else (x, y)
        if index in rack and well.status == "unread" and well.presence != "possible_label":
            cx, cy = rack[index]
        wells.append(dict(name=well.name, x=x, y=y, cx=cx, cy=cy, id=well.sample_id,
                          state=well.status, hint=well.presence, candidates=well.candidates))
    return dict(**photo_preview(image, 4096), radius=radius, wells=wells,
                unassigned=[result.text for result, _ in mapping.unassigned])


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
    return jsonify(code="file_size", error="单张照片不能超过 32 MB。"), 413


@app.errorhandler(PhotoError)
def photo_error(exc):
    # Log only fixed diagnostic categories, never request contents or metadata.
    logging.getLogger("gunicorn.error").warning("MatrixMap %s %s %s",
                                                request.url_rule.rule, exc.code, exc.fmt or "unknown")
    return jsonify(code=exc.code, error=str(exc), format=exc.fmt, alignment=exc.alignment), 422


@app.get("/api/example")
@app.post("/api/preview")
@app.post("/api/recognize")
def recognize_photo():
    if request.method == "POST" and request.mimetype not in IMAGE_TYPES | {"application/octet-stream"}:
        return jsonify(error="请上传一张孔板照片。"), 415
    with recognition_lock:
        if request.method == "GET":
            return jsonify(example())
        data = request.get_data(cache=False)
        if request.path == "/api/preview":
            details = {}
            image = decode_photo(data, details)
            return jsonify(**photo_preview(image, 1440), **details)
        return jsonify(analyze(data, request.args.get("rotation", "0"),
                               request.args.get("corners"), request.args.get("assist") == "1"))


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
