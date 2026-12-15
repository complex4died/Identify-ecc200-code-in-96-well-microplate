"""独立处理文件夹里的图片。只有显式指定同一板架时才合并多帧。"""
import argparse
import csv
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

import cv2

from function.def_input import read_photo, recognition_options, validate_options
from function.def_obb import load_detector
from function.def_retry import recognize, load_dmtx
from function.def_output import STATUS_NAMES, draw_plate, save_plate
from function.def_review import save_review


def consensus(frames):
    if len(frames) < 2 or len({f.photo_hash for f in frames}) != len(frames):
        raise ValueError("同板模式需要至少两张不同照片，不能重复使用同一图像。")
    reference = frames[0].wells
    for frame in frames[1:]:
        if [w.name for w in frame.wells] != [w.name for w in reference]:
            raise ValueError("网格不同，请分别处理。")
        pairs = [(a.sample_id, b.sample_id) for a, b in zip(reference, frame.wells)
                 if a.sample_id and b.sample_id]
        if len(pairs) < min(20, len(reference)) or sum(a == b for a, b in pairs) < .95 * len(pairs):
            raise ValueError("共同编号不足或疑似换板、转向，不生成合并结果。")
    owners = defaultdict(set)
    for frame in frames:
        for w in frame.wells:
            for value in w.candidates:
                owners[value].add(w.name)
        for result, _ in frame.unassigned:
            owners[result.text].add("unassigned")
    audit = []
    for wells in zip(*(f.wells for f in frames)):
        name = wells[0].name
        values = sorted({v for w in wells for v in w.candidates})
        votes = sum(bool(w.sample_id) for w in wells)
        if not values:
            status = "unread"
        elif len(values) > 1 or any(w.status in ("ambiguous", "conflict") for w in wells):
            status = "conflict"
        elif len(owners[values[0]]) > 1:
            status = "duplicate"
        else:
            status = "confirmed" if votes >= 2 else "insufficient"
        audit.append([name, values[0] if status == "confirmed" else "", status, votes,
                      json.dumps(values, ensure_ascii=False)])
    return audit


def save_consensus(frames, output):
    audit = consensus(frames)
    with (output / "consensus.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["well", "sample_id", "status", "accepted_frames", "candidates"])
        writer.writerows(audit)
    with (output / "consensus_matrix.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["", *range(1, 13)])
        for r in range(8):
            writer.writerow([chr(65+r), *[row[1] for row in audit[r*12:(r+1)*12]]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-i", "--input", type=Path, required=True, help="照片目录")
    parser.add_argument("-o", "--output", type=Path, required=True, help="新建输出目录")
    parser.add_argument("--same-plate", action="store_true", help="确认所有照片是同一块板且布局不变")
    recognition_options(parser)
    args = parser.parse_args()
    if not args.input.is_dir() or args.output.exists():
        parser.error("请提供有效输入目录和一个尚不存在的输出目录。")
    validate_options(parser, args)
    types = {".heic", ".heif", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
    files = sorted(p for p in args.input.iterdir() if p.is_file() and p.suffix.lower() in types)
    if not files:
        parser.error("未找到照片。")
    try:
        detector = load_detector(args.obb_model) if args.obb_model else None
        dmtx = load_dmtx() if args.dmtx else None
    except (ValueError, RuntimeError, OSError) as error:
        parser.error(str(error))
    args.output.mkdir(parents=True)
    frames, errors = [], 0
    with (args.output / "summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "mode", "decoded", "recovered", "total", "pending",
                         "unassigned", "seconds", "error"])
        for index, path in enumerate(files, 1):
            start = time.perf_counter()
            try:
                image = read_photo(path)
                mapping = recognize(image, retry=not args.no_retry, dmtx=dmtx,
                                    detector=detector, reconstruct=args.reconstruct)
                elapsed = time.perf_counter() - start
                out = args.output / f"{index:03d}_{path.name}" / "plate.jpg"
                details, _ = save_plate(out, draw_plate(image, mapping), mapping)
                save_review(image, mapping, details, STATUS_NAMES, args.save_crops, path.name)
                counts = Counter(w.status for w in mapping.wells)
                total = counts["decoded"] + counts["recovered"]
                writer.writerow([path.name, mapping.mode, counts["decoded"], counts["recovered"],
                                 total, len(mapping.wells)-total, len(mapping.unassigned),
                                 round(elapsed, 3), ""])
                if args.same_plate:
                    frames.append(mapping)
                print(f"{path.name} 已读 {total} 孔", flush=True)
            except (OSError, ValueError, RuntimeError, cv2.error) as error:
                errors += 1
                writer.writerow([path.name, "failed", "", "", "", "", "",
                                 round(time.perf_counter()-start, 3), str(error)])
                print(f"{path.name} 失败：{error}", file=sys.stderr)
            f.flush()
    if args.same_plate and not errors:
        try:
            save_consensus(frames, args.output)
        except ValueError as error:
            parser.error(str(error))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
