#!/usr/bin/env python3
"""Multi-radius glow computed in linear light, added as an emission layer.

Six Gaussians with doubling radius give a hot core and a long tail that a single
blur cannot. The glow keeps the source's total light and has alpha 0, so it adds
over any background.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import vfx_core as core
from vfx_core import np

DEFAULTS = {"strength": 0.8, "threshold": 0.0, "knee": 0.5, "levels": 6, "base_sigma": 0.004,
            "falloff": 0.75, "tint": "#ffffff"}


def bright_pass(rgb, threshold: float, knee: float):
    """Soft threshold on the brightest channel; hue is preserved."""
    if threshold <= 0:
        return rgb
    value = rgb.max(axis=-1)
    soft = np.clip(value - threshold + knee, 0, 2 * knee)
    soft = soft * soft / (4 * knee + 1e-6)
    gain = np.maximum(soft, value - threshold) / np.maximum(value, 1e-6)
    return (rgb * np.clip(gain, 0, 1)[..., None]).astype(np.float32)


def glow_layer(frame, **params):
    """Emission-only glow (alpha 0) computed from a premultiplied linear frame."""
    problems = core.check_params(params, DEFAULTS, "glow")
    if problems:
        raise ValueError("; ".join(problems))
    p = {**DEFAULTS, **params}
    source = bright_pass(frame[..., :3], p["threshold"], p["knee"])
    spread = core.bloom(np.ascontiguousarray(source), p["levels"], p["base_sigma"], p["falloff"])
    out = np.zeros_like(frame)
    out[..., :3] = spread * core.hex_to_linear(p["tint"]) * p["strength"]
    return out


def demo_source(width: int, height: int, i: int, frames: int):
    """A ring and two bars that pulse, as HDR emission."""
    x, y = core.pixel_grid(width, height)
    u = i / max(frames - 1, 1)
    pulse = 0.75 + 0.25 * np.sin(2 * np.pi * u)
    ring = core.coverage(np.abs(core.sd_circle(x, y, width / 2, height / 2, height * 0.24)) - height * 0.008)
    frame = core.emission(core.hex_to_linear("#ff5a36"), ring * 5 * pulse)
    for side in (-1, 1):
        bar = core.coverage(core.sd_round_box(x, y, width / 2 + side * height * 0.55, height / 2,
                                              height * 0.012, height * 0.17, height * 0.012))
        frame += core.emission(core.hex_to_linear("#3fb4ff"), bar * 4 * (1.5 - pulse))
    return frame


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    core.add_render_arguments(parser, "out/glow", frames=24)
    parser.add_argument("--input", help="folder of PNG or EXR frames to glow (default: a built-in source)")
    parser.add_argument("--strength", type=float, default=DEFAULTS["strength"])
    parser.add_argument("--threshold", type=float, default=0.0,
                        help="linear level below which nothing blooms; 0 blooms everything")
    parser.add_argument("--levels", type=int, default=DEFAULTS["levels"])
    parser.add_argument("--base-sigma", type=float, default=DEFAULTS["base_sigma"], help="fraction of frame height")
    parser.add_argument("--falloff", type=float, default=DEFAULTS["falloff"], help="weight ratio per octave")
    parser.add_argument("--tint", default=DEFAULTS["tint"])
    parser.add_argument("--glow-only", action="store_true", help="write the glow pass without the source")
    args = parser.parse_args(argv)
    core.check_render_arguments(parser, args)

    files = []
    if args.input:
        files = sorted(p for p in Path(args.input).glob("*") if p.suffix.lower() in (".png", ".exr"))
        if not files:
            parser.error(f"no PNG or EXR frames in {args.input}")
        args.frames = len(files)

    def render(i):
        if files:
            source = core.load_image(files[i])
        else:
            source = demo_source(args.width, args.height, i, args.frames)
        glow = glow_layer(source, strength=args.strength, threshold=args.threshold, levels=args.levels,
                          base_sigma=args.base_sigma, falloff=args.falloff, tint=args.tint)
        return glow if args.glow_only else core.composite(source, glow, "add")

    try:
        core.write_sequence(args, render)
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
