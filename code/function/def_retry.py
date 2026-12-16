"""只补读未读孔。位置校验先于计数，重复编号在整板处理结束后统一检查。"""
from collections import defaultdict
import hashlib

import cv2
import numpy as np

from .def_crop import crop_radius, crop_well, presence_hint
from .def_decode import decode_ecc200
from .def_enhance import variants, fine_variants
from .def_obb import retry_detected
from .def_grid import _auto_transform, _project, barcode_center, map_to_plate


def rescue_grid(image, results, rows, cols):
    # 额外检测只用于补足几何坐标，不导入额外的编号。
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    extra = decode_ecc200(cv2.threshold(gray, 0, 255, cv2.THRESH_OTSU)[1])
    points = [barcode_center(r) for r in results]
    separation = 0.1 * min(image.shape[1] / cols, image.shape[0] / rows)
    for result in extra:
        center = barcode_center(result)
        if not points or np.min(np.linalg.norm(np.array(points) - center, axis=1)) > separation:
            points.append(center)
    targets = [[0, 0], [cols-1, 0], [cols-1, rows-1], [0, rows-1]]
    for angle in (0, 2, -2, 4, -4, 6, -6):
        if not points:
            break
        rotation = np.vstack([cv2.getRotationMatrix2D((0, 0), angle, 1), [0, 0, 1]])
        try:
            matrix = _auto_transform(_project(points, rotation), rows, cols) @ rotation
            corners = _project(targets, np.linalg.inv(matrix))
            mapping = map_to_plate(results, rows, cols, corners)
            mapping.mode = "auto_rescue"
            return mapping
        except (ValueError, np.linalg.LinAlgError):
            continue
    raise ValueError("无法可靠定位孔板，请用 --select-grid 或 --corners 校准。")


def load_dmtx():
    try:
        from pylibdmtx.pylibdmtx import decode
    except (ImportError, OSError) as exc:
        raise RuntimeError("--dmtx 需要安装 libdmtx 和 pylibdmtx。") from exc
    return decode


def record_hit(mapping, well, origin, center, value, method, inverse=None):
    if not value:
        return
    if inverse is not None:
        center = inverse @ np.r_[center, 1.]
    point = np.asarray(center) + origin
    xy = _project([point], mapping.image_to_grid)[0]
    if not np.isfinite(xy).all() or np.max(np.abs(xy - [well.column, well.row])) > 0.35:
        return
    well.retry_hits.setdefault(value, set()).add(method)


def retry_crop(mapping, well, crop, origin, dmtx=None):
    well.presence = presence_hint(crop)
    scan_variants(mapping, well, origin, variants(crop))
    needs_more = sum(map(len, well.retry_hits.values())) < 2
    if needs_more and (well.retry_hits or well.presence == "possible_label"):
        scan_variants(mapping, well, origin, fine_variants(crop))
    if dmtx and sum(map(len, well.retry_hits.values())) < 2:
        scan_dmtx(well, mapping, crop, origin, dmtx)


def scan_variants(mapping, well, origin, patches):
    for method, patch, inverse in patches:
        for result in decode_ecc200(patch):
            record_hit(mapping, well, origin, barcode_center(result), result.text,
                       "zxing/" + method, inverse)


def scan_dmtx(well, mapping, crop, origin, dmtx):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    for method, patch in [("gray", gray), ("otsu", cv2.threshold(gray, 0, 255, cv2.THRESH_OTSU)[1])]:
        for result in dmtx(patch, timeout=80, max_count=3):
            left, bottom, width, height = result.rect
            center = (left + width/2, patch.shape[0] - 1 - (bottom + height/2))
            try:
                text = result.data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            record_hit(mapping, well, origin, center, text, "dmtx/" + method)


def resolve_retries(mapping):
    owners = defaultdict(set)
    for w in mapping.wells:
        for value in w.candidates:
            owners[value].add(w.name)
    for result, _ in mapping.unassigned:
        owners[result.text].add("unassigned")
    for w in mapping.wells:
        if w.status != "unread" or not w.retry_hits:
            continue
        value, methods = next(iter(w.retry_hits.items()))
        w.presence = "code"
        if len(w.retry_hits) > 1:
            w.status = "conflict"
        elif len(owners[value]) > 1:
            w.status = "duplicate"
        elif len(methods) < 2:
            w.status = "single_hit"
        else:
            w.status = "recovered"


def recognize(image, rows=8, cols=12, corners=None, retry=True, dmtx=None,
              detector=None, reconstruct=False, results=None):
    # Web callers also need the raw readings if the grid cannot be resolved.
    if results is None:
        results = decode_ecc200(image)
    try:
        mapping = map_to_plate(results, rows, cols, corners)
    except ValueError:
        if corners is not None or not retry:
            raise
        mapping = rescue_grid(image, results, rows, cols)
    mapping.photo_hash = hashlib.sha256(np.ascontiguousarray(image)).hexdigest()
    half = crop_radius(mapping, image)
    if retry:
        for well in mapping.wells:
            if well.status == "unread":
                crop, origin = crop_well(image, well, half)
                retry_crop(mapping, well, crop, origin, dmtx)
        if detector is not None:
            retry_detected(image, mapping, detector, reconstruct)
        resolve_retries(mapping)
    return mapping
