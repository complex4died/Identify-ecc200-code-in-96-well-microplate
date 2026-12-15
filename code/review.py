"""把离线复核页导出的 JSON 应用到同一次识别的逐孔表，保留原结果。"""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def apply_review(source, decisions, output):
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if not isinstance(decisions, dict) or decisions.get("sha256") != digest:
        raise ValueError("复核记录与原始明细不匹配，请确认照片和批次。")
    operator = decisions.get("operator")
    changes = decisions.get("changes")
    if not isinstance(operator, str) or not operator.strip() or not isinstance(changes, list) or not changes:
        raise ValueError("缺少复核人或复核记录。")
    with source.open(encoding="utf-8-sig", newline="") as f:
        records = list(csv.DictReader(f))
    wells = {row["well"]: row for row in records}
    ids = {r["sample_id"] for r in records if r["sample_id"]}
    changed = set()
    now = datetime.now(timezone.utc).isoformat()
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("复核记录格式错误。")
        name, action, value = (change.get(k) for k in ("well", "action", "value"))
        if not all(isinstance(v, str) for v in (name, action, value)):
            raise ValueError("复核记录必须为文本。")
        if name not in wells or name in changed or wells[name]["sample_id"]:
            raise ValueError(f"{name} 不可修改或重复提交。")
        value = value.strip()
        if action not in ("empty", "manual") or bool(value) != (action == "manual"):
            raise ValueError(f"{name} 处理方式与编号不一致。")
        if value and (value in ids or not value.isprintable() or value.startswith(("=", "+", "-", "@"))):
            raise ValueError(f"{name} 编号重复或包含不支持的字符。")
        changed.add(name)
        ids.add(value)
        row = wells[name]
        row.update(original_status=row["status"], original_id=row["sample_id"], sample_id=value,
                   status=action, reviewer=operator.strip(), reviewed_at=now, source_sha256=digest)
    rows = sorted({r["row"] for r in records})
    cols = sorted({int(r["column"]) for r in records})
    matrix = [[wells[f"{r}{c}"]["sample_id"] for c in cols] for r in rows]
    output.mkdir(parents=True, exist_ok=False)
    with (output / "reviewed.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in records for k in r)))
        writer.writeheader()
        writer.writerows(records)
    with (output / "reviewed_matrix.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["", *cols])
        for label, values in zip(rows, matrix):
            writer.writerow([label, *values])
    return sum(not r["sample_id"] and r["status"] != "empty" for r in records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-i", "--input", type=Path, required=True, help="原始逐孔明细 CSV")
    parser.add_argument("-r", "--review", type=Path, required=True, help="离线复核记录 JSON")
    parser.add_argument("-o", "--output", type=Path, required=True, help="新的结果目录")
    args = parser.parse_args()
    try:
        pending = apply_review(args.input, json.loads(args.review.read_text(encoding="utf-8-sig")), args.output)
        print(f"已生成复核明细和矩阵，仍需复核 {pending} 孔。")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
