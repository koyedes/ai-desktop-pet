"""Convert white-background MP4 action videos into transparent looping WebP animations."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from desktop_pet.settings import Settings
KNOWN_ACTIONS = ("idle", "happy", "shy", "hug", "clingy", "sleepy")


def remove_exterior_fast(rgb_array: np.ndarray, threshold: int = 236) -> Image.Image:
    """Flood-fill only exterior near-white background pixels reachable from the border."""
    h, w, _ = rgb_array.shape
    min_ch = rgb_array.min(axis=2)
    max_ch = rgb_array.max(axis=2)
    # Near-white and low-saturation pixels are eligible exterior background
    eligible = ((min_ch >= threshold) & ((max_ch - min_ch) <= 22)).astype(np.uint8) * 255

    # Pad by 1px with 255 so one floodFill from (0, 0) reaches all border-connected white regions
    padded = cv2.copyMakeBorder(eligible, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=255)
    ff_mask = np.zeros((h + 4, w + 4), dtype=np.uint8)
    cv2.floodFill(padded, ff_mask, (0, 0), 128)
    exterior = padded[1:-1, 1:-1] == 128

    alpha_np = np.where(exterior, 0, 255).astype(np.uint8)
    mask = Image.fromarray(alpha_np, mode="L")
    rgb = Image.fromarray(rgb_array, mode="RGB")

    # Gentle 1px inward feather on near-white boundary pixels to eliminate MP4 white halos
    rim = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3)))
    min_img = Image.fromarray(min_ch, mode="L")
    softness = min_img.point(lambda v: max(0, min(230, (v - 155) * 3)))
    alpha = ImageChops.subtract(mask, ImageChops.multiply(rim, softness))
    rgb.putalpha(alpha)
    return rgb


def convert_video(
    source: Path,
    destination: Path,
    *,
    fps: float = 15.0,
    height: int = 540,
    threshold: int = 236,
    start_sec: float = 0.0,
    end_sec: float | None = None,
    pause_first_ms: int = 0,
) -> Path:
    cap = cv2.VideoCapture(str(source))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {source}")

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1.0, src_fps / fps)

    start_idx = max(0, int(round(start_sec * src_fps)))
    end_idx = total_frames if end_sec is None else min(total_frames, int(round(end_sec * src_fps)))

    raw_frames: list[Image.Image] = []
    idx = 0
    next_keep = float(start_idx)
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        if idx >= end_idx:
            break
        if idx >= next_keep:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            raw_frames.append(remove_exterior_fast(rgb, threshold=threshold))
            next_keep += step
        idx += 1
    cap.release()

    if not raw_frames:
        raise RuntimeError(f"No frames extracted from {source}")

    # Compute one shared bounding box across all frames so the pet never jitters
    x0, y0, x1, y1 = raw_frames[0].width, raw_frames[0].height, 0, 0
    for frame in raw_frames:
        box = frame.getchannel("A").getbbox()
        if box:
            x0 = min(x0, box[0])
            y0 = min(y0, box[1])
            x1 = max(x1, box[2])
            y1 = max(y1, box[3])
    pad = 4
    w0, h0 = raw_frames[0].size
    crop_box = (max(0, x0 - pad), max(0, y0 - pad), min(w0, x1 + pad), min(h0, y1 + pad))

    cropped_w = crop_box[2] - crop_box[0]
    cropped_h = crop_box[3] - crop_box[1]
    target_w = max(1, round(height * cropped_w / cropped_h))

    processed: list[Image.Image] = []
    for frame in raw_frames:
        cropped = frame.crop(crop_box)
        resized = cropped.resize((target_w, height), Image.Resampling.LANCZOS)
        processed.append(resized)

    frame_ms = max(20, int(round(1000.0 / (src_fps / step))))
    durations = [frame_ms] * len(processed)
    if pause_first_ms > 0:
        durations[0] += pause_first_ms

    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp = destination.with_suffix(".tmp.webp")
    processed[0].save(
        tmp,
        format="WEBP",
        save_all=True,
        append_images=processed[1:],
        duration=durations,
        loop=0,
        lossless=False,
        quality=88,
        method=4,
        background=(0, 0, 0, 0),
    )
    tmp.replace(destination)
    print(f"Saved {destination} ({len(processed)} frames, {target_w}x{height}, {destination.stat().st_size // 1024} KB)")
    return destination


def guess_action(path: Path) -> str | None:
    lower = path.stem.lower()
    for name in KNOWN_ACTIONS:
        if name in lower:
            return name
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert white-bg MP4 to transparent desktop pet WebP")
    parser.add_argument("input", nargs="?", help="Input MP4 file (omit with --all to batch convert raw_videos/)")
    parser.add_argument("--action", default="", help="Target action name (e.g. idle, happy, shy, hug)")
    parser.add_argument("--character", default="youyou", help="Character id (default: youyou)")
    parser.add_argument("--fps", type=float, default=24.0, help="Target FPS (default: 24)")
    parser.add_argument("--height", type=int, default=480, help="Output height in px (default: 480)")
    parser.add_argument("--threshold", type=int, default=236, help="Exterior white threshold (default: 236)")
    parser.add_argument("--start", type=float, default=0.0, help="Start time in seconds")
    parser.add_argument("--end", type=float, default=None, help="End time in seconds")
    parser.add_argument("--pause-first-ms", type=int, default=-1, help="Extra pause on first frame (-1 = 1000ms for idle, 0 otherwise)")
    parser.add_argument("--all", action="store_true", help="Batch convert all recognized MP4s in raw_videos/")
    args = parser.parse_args()

    char_dir = Settings.load().directory("art_dir") / args.character
    actions_dir = char_dir / "actions"

    if args.all:
        raw_dir = char_dir / "raw_videos"
        videos = sorted(raw_dir.glob("*.mp4"))
        if not videos:
            print(f"No MP4 files found in {raw_dir}")
            return 1
        for video in videos:
            action = guess_action(video)
            if not action:
                print(f"Skipping unrecognized video name: {video.name}")
                continue
            pause = (1000 if action == "idle" else 0) if args.pause_first_ms < 0 else args.pause_first_ms
            convert_video(
                video, actions_dir / f"{action}.webp",
                fps=args.fps, height=args.height, threshold=args.threshold,
                start_sec=args.start, end_sec=args.end, pause_first_ms=pause,
            )
        return 0

    if not args.input:
        parser.error("Provide an input MP4 path or use --all")
    source = Path(args.input)
    action = args.action or guess_action(source) or source.stem
    pause = (1000 if action == "idle" else 0) if args.pause_first_ms < 0 else args.pause_first_ms
    convert_video(
        source, actions_dir / f"{action}.webp",
        fps=args.fps, height=args.height, threshold=args.threshold,
        start_sec=args.start, end_sec=args.end, pause_first_ms=pause,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
