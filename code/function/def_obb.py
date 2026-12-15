"""可选定位与小型方形码重建。模型只提供位置，编号必须来自解码器。"""
import cv2
import numpy as np

from .def_decode import decode_ecc200
from .def_grid import _project, barcode_center


def load_detector(path):
    if not path.is_file() or path.suffix.lower() != ".pt":
        raise ValueError("请指定可信的本地 OBB .pt 文件。")
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("使用 --obb-model 请先安装 ultralytics") from exc
    model = YOLO(str(path.resolve()))
    if model.task != "obb":
        raise ValueError("指定的模型不是旋转框定位模型。")
    return model


def rectify(image, polygon):
    # 四点沿轮廓排序，避免菱形框按坐标和排序时重用同一点。
    quad = cv2.convexHull(np.float32(polygon), clockwise=False).reshape(-1, 2)
    if len(quad) != 4 or cv2.contourArea(quad) < 100:
        return None
    center = quad.mean(axis=0)
    src = center + (quad - center) * 1.24
    dst = np.float32([[0, 0], [223, 0], [223, 223], [0, 223]])
    transform = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(image, transform, (224, 224), borderValue=(255,)*3)


def rebuild(binary):
    """只采样模块原有黑白值，不补画缺失的定位边或编号。"""
    x, y, width, height = cv2.boundingRect(255 - binary)
    if min(width, height) < 40 or max(width, height) > min(width, height) * 1.25:
        return
    region = binary[y:y+height, x:x+width]
    for n in range(10, 27, 2):
        modules = cv2.resize(region, (n, n), interpolation=cv2.INTER_AREA) < 128
        for angle in range(4):
            grid = np.rot90(modules, angle)
            solid = min(grid[:, 0].mean(), grid[-1].mean())
            timing = min(np.mean(np.diff(grid[0])), np.mean(np.diff(grid[:, -1])))
            if solid >= .85 and timing >= .7:
                pixels = np.pad((~grid).astype(np.uint8)*255, 2, constant_values=255)
                yield cv2.resize(pixels, None, fx=10, fy=10, interpolation=cv2.INTER_NEAREST)
                break


def retry_detected(image, mapping, detector, reconstruct=False):
    pending = {(w.column, w.row): w for w in mapping.wells
               if w.status == "unread" and sum(map(len, w.retry_hits.values())) < 2}
    if not pending:
        return
    prediction = detector.predict(source=image, imgsz=1536, conf=0.25, verbose=False, device="cpu")[0]
    if prediction.obb is None:
        return
    for polygon in prediction.obb.xyxyxyxy.cpu().numpy():
        xy = _project([polygon.mean(axis=0)], mapping.image_to_grid)[0]
        if not np.isfinite(xy).all() or np.max(abs(xy - np.rint(xy))) > .35:
            continue
        well = pending.get(tuple(np.rint(xy).astype(int)))
        if well is None:
            continue
        crop = rectify(image, polygon)
        if crop is None:
            continue
        well.presence = "possible_label"
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        binary = cv2.threshold(gray, 0, 255, cv2.THRESH_OTSU)[1]
        variants = [("gray", gray), ("otsu", binary),
                    ("clahe", cv2.createCLAHE(2.0, (6, 6)).apply(gray))]
        if reconstruct:
            variants.extend(("reconstructed", patch) for patch in rebuild(binary))
        for method, patch in variants:
            for result in decode_ecc200(patch):
                if result.text and np.max(abs(barcode_center(result) / patch.shape[0] - .5)) < .18:
                    well.retry_hits.setdefault(result.text, set()).add("obb/" + method)
