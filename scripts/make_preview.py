#!/usr/bin/env python3
"""Turn frame folders into an animated preview or a labelled contact sheet.

    make_preview.py animate FOLDER preview.webp --width 480
    make_preview.py sheet preview.png name=FOLDER name2=FOLDER2 --columns 5

PNG, EXR and f32 (640x360 unless told otherwise) frames are accepted. Frames are
flattened over a near-black background in linear light first.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import export_passes
import vfx_core as core
from vfx_core import np


def pil():
    try:
        from PIL import Image, ImageDraw
    except ImportError as problem:  # pragma: no cover
        raise SystemExit("Pillow is required: python -m pip install pillow") from problem
    return Image, ImageDraw


def frames_in(folder) -> list[Path]:
    files = sorted(p for p in Path(folder).glob("*") if p.suffix.lower() in export_passes.SUFFIXES)
    if not files:
        raise ValueError(f"no frames in {folder}")
    return files


def picture(path: Path, width: int, source_size):
    Image, _ = pil()
    frame = export_passes.load(path, *source_size)
    rgb = np.rint(core.over_background(frame) * 255).astype(np.uint8)
    image = Image.fromarray(rgb)
    height = round(image.height * width / image.width)
    return image.resize((width, height), Image.Resampling.LANCZOS)


def animate(folder, output: Path, width: int, fps: float, step: int, quality: int, source_size):
    images = [picture(p, width, source_size) for p in frames_in(folder)[::step]]
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = round(1000 * step / fps)
    if output.suffix.lower() == ".webp":
        images[0].save(output, save_all=True, append_images=images[1:], duration=duration, loop=0,
                       quality=quality, method=6)
    elif output.suffix.lower() == ".gif":
        images[0].save(output, save_all=True, append_images=images[1:], duration=duration, loop=0, optimize=True)
    else:
        raise ValueError("animated output must be .webp or .gif")


def sheet(groups, output: Path, columns: int, cell: int, source_size):
    Image, ImageDraw = pil()
    rows = []
    for label, folder in groups:
        files = frames_in(folder)
        picks = [files[round((k + 0.5) * len(files) / columns - 0.5)] for k in range(columns)]
        row = [picture(p, cell, source_size) for p in picks]
        canvas = Image.new("RGB", (cell * columns + 2 * (columns - 1), row[0].height), (90, 90, 100))
        for k, (image, path) in enumerate(zip(row, picks)):
            ImageDraw.Draw(image).text((5, 3), f"{label} {path.stem.split('_')[-1]}", fill=(235, 235, 235))
            canvas.paste(image, (k * (cell + 2), 0))
        rows.append(canvas)
    total = Image.new("RGB", (rows[0].width, sum(r.height + 2 for r in rows) - 2), (90, 90, 100))
    y = 0
    for row in rows:
        total.paste(row, (0, y))
        y += row.height + 2
    output.parent.mkdir(parents=True, exist_ok=True)
    total.save(output, optimize=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--source-size", type=int, nargs=2, default=(640, 360), metavar=("W", "H"),
                        help="size of .f32 input")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("animate")
    one.add_argument("folder")
    one.add_argument("output")
    one.add_argument("--width", type=int, default=480)
    one.add_argument("--fps", type=float, default=24.0)
    one.add_argument("--step", type=int, default=1, help="keep every nth frame")
    one.add_argument("--quality", type=int, default=70)
    many = sub.add_parser("sheet")
    many.add_argument("output")
    many.add_argument("groups", nargs="+", metavar="label=folder")
    many.add_argument("--columns", type=int, default=5)
    many.add_argument("--cell", type=int, default=190)
    args = parser.parse_args(argv)
    try:
        if args.command == "animate":
            animate(args.folder, Path(args.output), args.width, args.fps, args.step, args.quality, args.source_size)
        else:
            groups = [tuple(g.split("=", 1)) for g in args.groups]
            if any(len(g) != 2 for g in groups):
                parser.error("each group must be label=folder")
            sheet(groups, Path(args.output), args.columns, args.cell, args.source_size)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"wrote {Path(args.output).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
