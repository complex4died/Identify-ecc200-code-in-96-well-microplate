"""按网格中心截取原分辨率图像，所有处理共用同一原点。"""
import cv2
import numpy as np


def crop_radius(mapping, image):
    cols = max(w.column for w in mapping.wells) + 1
    centers = np.array([w.center for w in mapping.wells]).reshape(-1, cols, 2)
    if not np.isfinite(centers).all() or (centers < 0).any() or (centers >= image.shape[1::-1]).any():
        raise ValueError("孔位中心超出照片，请检查四角或重新拍摄。")
    pitch = np.median(np.linalg.norm(np.diff(centers, axis=1), axis=-1))
    if pitch < 8:
        raise ValueError("孔间距过小，请检查网格或使用原图。")
    return 5 * round(0.60 * pitch / 5)


def crop_well(image, well, half):
    x, y = np.rint(well.center).astype(int)
    x0, y0 = x - half, y - half
    height, width = image.shape[:2]
    patch = image[max(0, y0):y+half, max(0, x0):x+half]
    padded = cv2.copyMakeBorder(patch, max(0, -y0), max(0, y+half-height),
                                max(0, -x0), max(0, x+half-width),
                                cv2.BORDER_CONSTANT, value=(240,)*3)
    return padded, (x0, y0)


def presence_hint(crop):
    """边缘密度只用于安排复核顺序，不能确认有管或空孔。"""
    n = crop.shape[0]
    center = crop[n//4:3*n//4, n//4:3*n//4]
    gray = cv2.resize(cv2.cvtColor(center, cv2.COLOR_BGR2GRAY), (128, 128))
    edges = np.mean(cv2.Canny(gray, 60, 140) > 0)
    if edges >= 0.07:
        return "possible_label"
    if edges < 0.015:
        return "possible_empty"
    return "unknown"
