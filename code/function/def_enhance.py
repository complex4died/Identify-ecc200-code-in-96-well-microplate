"""逐孔生成处理图，并保留从处理图回到裁剪图的逆变换。"""
import cv2
import numpy as np


def rotate(gray, angle):
    half = gray.shape[0] // 2
    transform = cv2.getRotationMatrix2D((half, half), angle, 1)
    rot = cv2.warpAffine(gray, transform, gray.shape[::-1], borderValue=240)
    return rot, cv2.invertAffineTransform(transform)


def variants(crop):
    yield "original", crop, None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    for angle in (0, -15, 15, -30, 30, -45, 45):
        rot, inverse = rotate(gray, angle)
        if angle:
            yield f"{angle}/gray", rot, inverse
        yield f"{angle}/otsu", cv2.threshold(rot, 0, 255, cv2.THRESH_OTSU)[1], inverse
        yield f"{angle}/adaptive", cv2.adaptiveThreshold(
            rot, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 51, 5), inverse
        for threshold in range(95, 186, 10):
            yield f"{angle}/bin{threshold}", cv2.threshold(
                rot, threshold, 255, cv2.THRESH_BINARY)[1], inverse
    for angle in (0, -45, 45):
        rot, inverse = rotate(gray, angle)
        for size in (2, 3):
            dark = cv2.erode(rot, np.ones((size, size), np.uint8))
            for threshold in range(95, 156, 10):
                yield f"{angle}/erode{size}_bin{threshold}", cv2.threshold(
                    dark, threshold, 255, cv2.THRESH_BINARY)[1], inverse


def fine_variants(crop):
    """在前一轮证据不足时尝试更多角度，处理弱边缘与点状断裂。"""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    for angle in range(-45, 46, 5):
        rot, inverse = rotate(gray, angle)
        for size in (1, 2, 3):
            patch = cv2.erode(rot, np.ones((size, size), np.uint8)) if size > 1 else rot
            for t in (90, 110, 130, 150):
                yield f"{angle}/erode{size}_bin{t}", cv2.threshold(
                    patch, t, 255, cv2.THRESH_BINARY)[1], inverse
