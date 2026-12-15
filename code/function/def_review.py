"""生成离线复核页，复核记录以明细文件摘要绑定到本次识别。"""
import base64
import hashlib
import html
from pathlib import Path

import cv2

from .def_crop import crop_radius, crop_well

HINTS = {"possible_empty": "疑似空孔，需核对", "possible_label": "疑似有标签，建议补拍",
         "unknown": "无法判断", "code": "已检出码"}


def save_review(image, mapping, csv_path, statuses, save_crops=False, photo_name=None):
    half = crop_radius(mapping, image)
    folder = csv_path.with_name(csv_path.stem + "_crops")
    if save_crops:
        folder.mkdir(exist_ok=True)
    cards = []
    for w in mapping.wells:
        if w.sample_id and not save_crops:
            continue
        crop, _ = crop_well(image, w, half)
        if save_crops and not cv2.imwrite(str(folder / f"{w.name}.png"), crop):
            raise OSError("保存裁剪图失败")
        if w.sample_id:
            continue
        ok, data = cv2.imencode(".png", crop)
        if not ok:
            raise OSError("复核图片生成失败")
        candidates = html.escape(" / ".join(w.candidates))
        cards.append(f"""<article data-well="{w.name}">
          <img alt="{w.name} 原图" src="data:image/png;base64,{base64.b64encode(data).decode()}">
          <h2>{w.name} <small>{statuses[w.status]}</small></h2>
          <p>{HINTS[w.presence]}<br>{candidates}</p>
          <select aria-label="{w.name} 处理方式"><option value="">保留待复核</option>
          <option value="empty">确认空孔</option><option value="manual">人工录入编号</option></select>
          <input aria-label="{w.name} 样本编号" placeholder="样本编号" disabled></article>""")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    report = (template.replace("@DIGEST@", hashlib.sha256(csv_path.read_bytes()).hexdigest())
              .replace("@COUNT@", str(len(cards))).replace("@OUT@", str(len(mapping.unassigned)))
              .replace("@TITLE@", html.escape(photo_name or csv_path.stem)).replace("@CARDS@", "".join(cards)))
    path = csv_path.with_name(csv_path.stem + "_review.html")
    path.write_text(report, encoding="utf-8")
    return path
