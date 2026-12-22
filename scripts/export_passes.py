#!/usr/bin/env python3
"""Convert effect frames into compositing passes with a stated alpha convention, and audit PNGs.

Inputs: EXR written by this skill (premultiplied linear), PNG (straight sRGB),
or raw .f32 RGBA float32 frames such as a WebGL float read-back (premultiplied
linear, needs --width and --height). Outputs, per frame:

    premult/  EXR   premultiplied linear, exact, keeps HDR and additive light
    straight/ PNG   straight alpha, sRGB, for editors and FFmpeg overlay
    matte/    PNG   16-bit coverage only
    add/      PNG   opaque RGB of the light above coverage, for an Add layer

`export_passes.py check FILE...` reports pixels that betray a wrong convention.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import vfx_core as core
from vfx_core import np

SUFFIXES = (".exr", ".png", ".f32")
PASSES = ("premult", "straight", "matte", "add")


def load(path: Path, width=None, height=None, bottom_up: bool = False):
    if path.suffix.lower() in (".exr", ".png"):
        return core.load_image(path)
    if not width or not height:
        raise ValueError(".f32 input needs --width and --height")
    data = np.fromfile(path, dtype="<f4")
    if data.size != width * height * 4:
        raise ValueError(f"{path.name}: {data.size} floats, expected {width * height * 4}")
    frame = data.reshape(height, width, 4)
    return frame[::-1].copy() if bottom_up else frame.copy()


def split(frame):
    """Separate coverage from purely additive light.

    Where colour exceeds alpha (in display-referred 0..1 terms) the excess is
    light that a straight-alpha file cannot carry.
    """
    alpha = np.clip(frame[..., 3], 0, 1)
    excess = np.clip(frame[..., :3] - alpha[..., None], 0, None)
    return alpha, excess


def export(frame, out: Path, stem: str, passes, alpha_mode: str, bits: int = 8):
    alpha, excess = split(frame)
    if "premult" in passes:
        core.write_exr(out / "premult" / f"{stem}.exr", frame)
    if "straight" in passes:
        core.write_png(out / "straight" / f"{stem}.png", core.to_straight_display(frame, alpha_mode), bits)
    if "matte" in passes:
        core.write_png(out / "matte" / f"{stem}.png", np.dstack([alpha] * 3), bits=16)
    if "add" in passes:
        core.write_png(out / "add" / f"{stem}.png", core.linear_to_srgb(core.soft_clip(excess)), bits)


def check_png(path) -> dict:
    """Heuristics for a straight-alpha PNG that someone will composite."""
    rgba = core.read_png(path)
    alpha, peak = rgba[..., 3], rgba[..., :3].max(axis=-1)
    soft = (alpha > 0.02) & (alpha < 0.98)
    report = {
        "file": Path(path).name,
        "has_transparency": bool(alpha.min() < 0.999),
        "soft_pixels": int(soft.sum()),
        # Colour multiplied after encoding never exceeds alpha; colour multiplied in
        # linear light and then encoded never exceeds the encoded alpha (non-emissive art).
        "colour_above_alpha": float(((peak > alpha + 2 / 255) & soft).sum() / max(soft.sum(), 1)),
        "colour_above_encoded_alpha": float(
            ((peak > core.linear_to_srgb(alpha) + 2 / 255) & soft).sum() / max(soft.sum(), 1)),
        "hidden_colour_pixels": int(((alpha == 0) & (peak > 0.02)).sum()),
    }
    if not report["has_transparency"]:
        report["verdict"] = "opaque"
    elif report["soft_pixels"] == 0:
        report["verdict"] = "hard edges only: convention cannot be told apart"
    elif report["colour_above_encoded_alpha"] > 0.02:
        report["verdict"] = "consistent with straight alpha"
    elif report["colour_above_alpha"] > 0.02:
        report["verdict"] = "ambiguous: straight mid-tones, or premultiplied in linear light then encoded"
    else:
        report["verdict"] = "looks premultiplied (or very dark art): check for dark fringes"
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("export", help="write passes for a folder of frames")
    run.add_argument("--input", required=True)
    run.add_argument("--out", default="out/passes")
    run.add_argument("--passes", nargs="+", choices=PASSES, default=list(PASSES))
    run.add_argument("--alpha-mode", choices=("coverage", "emissive"), default="coverage",
                     help="straight PNG: coverage keeps the matte (use with the add pass); "
                          "emissive folds the light into alpha")
    core.add_bits_argument(run)
    run.add_argument("--width", type=int)
    run.add_argument("--height", type=int)
    run.add_argument("--bottom-up", action="store_true", help=".f32 rows are bottom to top (WebGL readPixels)")
    audit = sub.add_parser("check", help="audit straight-alpha PNG files; exit code 1 if one looks premultiplied")
    audit.add_argument("files", nargs="+")
    args = parser.parse_args(argv)

    try:
        if args.command == "check":
            reports = [check_png(f) for f in args.files]
            print(json.dumps(reports, indent=2))
            return 1 if any(r["verdict"].startswith("looks premultiplied") for r in reports) else 0
        files = sorted(p for p in Path(args.input).glob("*") if p.suffix.lower() in SUFFIXES)
        if not files:
            raise ValueError(f"no EXR, PNG or f32 frames in {args.input}")
        for path in files:
            frame = load(path, args.width, args.height, args.bottom_up)
            export(frame, Path(args.out), path.stem, args.passes, args.alpha_mode, args.bits)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"exported {len(files)} frames to {Path(args.out).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
