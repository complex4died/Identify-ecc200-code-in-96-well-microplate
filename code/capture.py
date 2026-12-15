"""从用户指定的摄像头或视频取帧到新目录，供 batch.py 处理。"""
import argparse
from pathlib import Path

import cv2


def capture(source, output, count=5, stride=8, width=None, height=None):
    if count < 1 or stride < 1:
        raise ValueError("帧数和采样间隔必须为正数。")
    if output.exists():
        raise ValueError("请指定一个新目录。")
    stream = cv2.VideoCapture(source)
    try:
        if not stream.isOpened():
            raise RuntimeError("无法打开视频源，请检查设备编号、权限或视频路径。")
        if isinstance(source, int):
            if width and height:
                stream.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                stream.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            for _ in range(10):
                stream.grab()
        output.mkdir(parents=True)
        for i in range(count):
            if i:
                for _ in range(stride - 1):
                    if not stream.grab():
                        raise RuntimeError(f"视频帧不足，已保存 {i} 帧。")
            ok, frame = stream.read()
            if not ok:
                raise RuntimeError(f"取图失败，已保存 {i} 帧。")
            path = output / f"frame_{i+1:03}.png"
            if not cv2.imwrite(str(path), frame):
                raise OSError(f"无法保存 {path}")
            print(f"{path}  {frame.shape[1]} × {frame.shape[0]}")
    finally:
        stream.release()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--camera", type=int, help="系统摄像头编号")
    source.add_argument("--video", type=Path, help="本地视频路径")
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--stride", type=int, default=8, help="每隔多少帧取一张")
    parser.add_argument("--size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"))
    args = parser.parse_args()
    if args.video and not args.video.is_file():
        parser.error("视频文件不存在。")
    if args.size and (args.video or min(args.size) <= 0):
        parser.error("--size 仅接受摄像头的正整数宽高。")
    try:
        capture(str(args.video) if args.video else args.camera, args.output, args.count,
                args.stride, *(args.size or []))
    except (ValueError, RuntimeError, OSError, cv2.error) as error:
        parser.error(str(error))
