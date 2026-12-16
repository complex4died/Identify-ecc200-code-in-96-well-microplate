"""96 孔板的辅助定位。仅建议网格，始终由用户核对方向和孔位。"""
import cv2
import numpy as np

from .def_grid import _project

CORNERS = np.float64([[0, 0], [11, 0], [11, 7], [0, 7]])


def validate_corners(points, shape):
    """Web 预览规定左上为 A1，使用旋转后的原图像素。"""
    p = np.asarray(points, dtype=np.float64)
    if p.shape != (4, 2) or not np.isfinite(p).all() or (p < 0).any() or (p >= shape[1::-1]).any():
        raise ValueError("请将四个定位点放在照片内。")
    edges = np.roll(p, -1, axis=0) - p
    forward = np.array([edges[0, 0], edges[1, 1], -edges[2, 0], -edges[3, 1]])
    if not cv2.isContourConvex(p.astype(np.float32)) or forward.min() <= 0:
        raise ValueError("请按左上、右上、右下、左下的顺序调整四个角孔。")
    pitch = np.linalg.norm(edges, axis=1) / [11, 7, 11, 7]
    if (pitch.min() < 8 or pitch.max() > 2 * pitch.min() or
            np.any(np.abs(edges[::2, 1]) > np.abs(edges[::2, 0]) * .65) or
            np.any(np.abs(edges[1::2, 0]) > np.abs(edges[1::2, 1]) * .65)):
        raise ValueError("请让 12 列横向排列，四角对准角孔中心，并确保网格大小合适。")
    return p


def _rack_lattice(circles):
    """从近水平、垂直的相邻圆心估计两个步长，用周期一致的点拟合板面。"""
    xy = circles[:, :2]
    radius = np.median(circles[:, 2])
    delta = xy[:, None] - xy[None, :]
    basis = []
    for axis in (0, 1):
        along, across = delta[:, :, axis], delta[:, :, 1-axis]
        steps = delta[(along > 1.8*radius) & (along < 3.6*radius) & (abs(across) < .3*along)]
        if len(steps) < 6:
            return None
        basis.append(np.median(steps, axis=0))
    relative = xy @ np.linalg.inv(basis)
    # Pick the phase with the largest consensus, independent of the first circle.
    distance = relative[:, None] - relative[None, :]
    support = np.max(abs(distance - np.rint(distance)), axis=2) < .16
    anchor = np.argmax(support.sum(axis=1))
    valid = support[anchor]
    indices = np.rint(relative[valid] - relative[anchor])
    if len(indices) < 16 or np.ptp(indices, axis=0).min() < 2:
        return None
    matrix, inliers = cv2.estimateAffine2D(xy[valid], indices, ransacReprojThreshold=.11)
    if matrix is None or inliers.sum() < 16:
        return None
    return np.vstack([matrix, [0, 0, 1]]), indices[inliers.ravel().astype(bool)]


def _window(indices, count):
    """只接受有两端支持的唯一窗口，避免把连续几行误当成第 1 行起。"""
    starts = np.unique(indices)
    end = starts + count - 1
    inside = ((indices[:, None] >= starts) & (indices[:, None] <= end)).sum(axis=0)
    i = np.argmax(inside)
    if (inside == inside[i]).sum() > 1 or end[i] not in starts or inside[i] < .9 * len(indices):
        return None
    return starts[i]


def _cap_grid(matrix, holes, codes, center):
    # The cap plane can lie above the rack. Estimate its magnification about
    # the optical centre from the observed codes; never assume a fixed offset.
    scales = np.linspace(1, 1.25, 101) if len(codes) >= 4 else [1.]
    best = None
    for scale in scales:
        xy = _project(center + (codes-center)/scale, matrix) if len(codes) else codes
        cells = np.rint(xy)
        error = np.max(np.abs(xy-cells), axis=1)
        # Minimise displacement, with a penalty for two codes in one well.
        loss = np.sum(error**2) + (len(cells) - len(np.unique(cells, axis=0)))
        if best is None or loss < best[0]:
            best = loss, scale, cells[error < .35]
    _, scale, cells = best
    evidence = np.vstack([holes, cells])
    origin = [_window(evidence[:, axis], n) for axis, n in enumerate((12, 8))]
    if None in origin:
        return None
    # Centre the largest opposing residuals only for a well-supported grid.
    # Limit the translation to 8% of a pitch and never change a cell assignment.
    shift = np.zeros(2)
    if len(cells) >= 8 and np.ptp(cells, axis=0).max() >= 5:
        xy = _project(center + (codes-center)/scale, matrix)
        residual = xy - np.rint(xy)
        offset = np.clip((residual.min(axis=0)+residual.max(axis=0))/2, -.08, .08)
        if (np.max(abs(residual-offset)) < np.max(abs(residual)) and
                len(np.unique(np.rint(xy), axis=0)) == len(codes)):
            shift = offset
    rack = _project(CORNERS + origin + shift, np.linalg.inv(matrix))
    return center + (rack-center)*scale, origin


def _suggest_grid(image, centers):
    """Estimate cap-plane corners and independently observed rack-plane centres."""
    h, w = image.shape[:2]
    if min(h, w) < 100 or len(centers) > 96:
        return None, {}
    scale = min(1., 1024/max(w, h))
    preview = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(preview, cv2.COLOR_BGR2GRAY), (5, 5), 1.25)
    circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, 1.2, 36, param1=55, param2=32,
                               minRadius=14, maxRadius=32)
    if circles is None:
        return None, {}
    circles = circles[0]
    codes = np.asarray(centers, dtype=float).reshape(-1, 2) * scale
    if len(codes):
        separation = np.linalg.norm(circles[:, None, :2] - codes, axis=2)
        circles = circles[separation.min(axis=1) > 34]
    if len(circles) < 16:
        return None, {}
    lattice = _rack_lattice(circles)
    if lattice is None:
        return None, {}
    estimate = _cap_grid(*lattice, codes, np.array([w, h])*scale/2)
    if estimate is None:
        return None, {}
    corners, origin = estimate
    # Only measured circles on the fitted rack lattice may centre an unread crop.
    # They cannot establish that a well is empty or change an ID assignment.
    rack = {}
    for point, cell in zip(circles[:, :2], _project(circles[:, :2], lattice[0]) - origin):
        col, row = np.rint(cell).astype(int)
        if 0 <= col < 12 and 0 <= row < 8 and np.max(abs(cell-[col, row])) < .11:
            rack[row * 12 + col] = (point/scale).tolist()
    return validate_corners(corners/scale, image.shape).tolist(), rack


def suggest_grid(image, centers):
    try:
        return _suggest_grid(image, centers)
    except (ValueError, cv2.error, np.linalg.LinAlgError):
        # A failed geometric fit must never prevent manual placement.
        return None, {}
