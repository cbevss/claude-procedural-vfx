#!/usr/bin/env python3
"""Echo trails for an existing image sequence, with a frame-rate independent half-life."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import vfx_core as core
from vfx_core import np

MODES = ("behind", "add", "max")


def echo_frames(frames, fps: float, half_life: float, mode: str = "behind", strength: float = 0.8):
    """Yield each premultiplied frame with the decayed history of the earlier ones."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    decay = core.half_life_decay(fps, half_life)
    history = None
    for frame in frames:
        if history is None:
            history = np.zeros_like(frame)
        past = history * np.float32(decay)
        if mode == "behind":            # the live frame sits over its own past
            out = core.composite(past * np.float32(strength), frame, "over")
            history = core.composite(past, frame, "over")
        elif mode == "add":             # light accumulates; steady sources brighten
            out = frame + past * np.float32(strength)
            out[..., 3] = np.clip(out[..., 3], 0, 1)
            history = past + frame
            history[..., 3] = np.clip(history[..., 3], 0, 1)
        else:                           # brightest wins; steady sources stay unchanged
            out = np.maximum(frame, past * np.float32(strength))
            history = np.maximum(frame, past)
        yield out.astype(np.float32)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--input", required=True, help="folder of PNG or EXR frames")
    parser.add_argument("--out", default="out/echo")
    parser.add_argument("--fps", type=float, default=24.0)
    parser.add_argument("--half-life", type=float, default=0.12, help="seconds for an echo to halve")
    parser.add_argument("--mode", choices=MODES, default="behind")
    parser.add_argument("--strength", type=float, default=0.8)
    core.add_bits_argument(parser)
    args = parser.parse_args(argv)
    if args.fps <= 0:
        parser.error("--fps must be positive")
    files = sorted(p for p in Path(args.input).glob("*") if p.suffix.lower() in (".png", ".exr"))
    if not files:
        print(f"error: no PNG or EXR frames in {args.input}", file=sys.stderr)
        return 2

    results = echo_frames((core.load_image(p) for p in files), args.fps, args.half_life, args.mode, args.strength)
    for source, frame in zip(files, results):
        core.save_frame(Path(args.out) / source.name, frame, bits=args.bits)
    print(f"wrote {len(files)} frames to {Path(args.out).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
