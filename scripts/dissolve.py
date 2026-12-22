#!/usr/bin/env python3
"""Dissolve or reveal an element with a noise, wipe, radial or shape-distance field.

The threshold field is rank-equalised over the element's own coverage, so
progress 0.25 removes a quarter of the visible element, not a quarter of the
noise range. The burn edge has a constant width in pixels, from a distance transform.
"""
from __future__ import annotations

import argparse
import json
import sys

import vfx_core as core
from vfx_core import np

FIELDS = ("noise", "linear", "radial", "shape")
DEFAULTS = {
    "field": "noise", "scale": 5.0, "octaves": 4, "noise_amount": 0.35, "angle": 0.0,
    "centre": [0.5, 0.5], "edge_width": 0.012, "edge_glow": 2.5, "edge_colour": "#ff8a2a",
    "hot_colour": "#fff1c4", "reveal": False,
}
QUANTILES = 33


def demo_element(width: int, height: int):
    """A fictional product canister with simple shading, premultiplied."""
    x, y = core.pixel_grid(width, height)
    cx, cy, half_w, half_h = width * 0.5, height * 0.52, height * 0.19, height * 0.33
    body = core.sd_round_box(x, y, cx, cy, half_w, half_h, height * 0.07)
    lid = core.sd_round_box(x, y, cx, cy - half_h - height * 0.035, half_w * 0.62, height * 0.045, height * 0.015)
    alpha = core.coverage(np.minimum(body, lid))
    u = np.clip((x - cx) / half_w, -1, 1)
    shade = 0.25 + 0.75 * np.sqrt(1 - 0.92 * u * u)
    base = core.hex_to_linear("#2f6f8f")
    rgb = shade[..., None] * base
    label = core.coverage(core.sd_round_box(x, y, cx, cy + height * 0.02, half_w, height * 0.085, 2.0))
    rgb = rgb * (1 - label[..., None]) + (shade * 0.8)[..., None] * label[..., None]
    rim = np.exp(-((u - 0.72) / 0.07) ** 2) * 0.5
    rgb = rgb + rim[..., None]
    return core.solid([1, 1, 1], alpha) * np.concatenate([rgb, np.ones_like(u)[..., None]], axis=-1).astype(np.float32)


def raw_field(width, height, params, seed, alpha):
    """Unequalised threshold field: low values disappear first."""
    x, y = core.pixel_grid(width, height)
    scale = params["scale"] / height
    noise = core.fbm(x * scale, y * scale, seed, params["octaves"]) / core.NOISE_PEAK  # about -1..1
    kind = params["field"]
    if kind == "noise":
        return noise
    if kind == "linear":
        angle = np.radians(params["angle"])
        ramp = (x - width / 2) * np.cos(angle) + (y - height / 2) * np.sin(angle)
    elif kind == "radial":
        ramp = np.hypot(x - params["centre"][0] * width, y - params["centre"][1] * height)
    elif kind == "shape":
        ramp = core.sdf_from_mask(alpha)
    else:
        raise ValueError(f"field must be one of {FIELDS}")
    visible = ramp[alpha > 0.01]
    low, high = (visible.min(), visible.max()) if visible.size else (ramp.min(), ramp.max())
    ramp = (ramp - low) / max(high - low, 1e-6)
    return ramp * (1 - params["noise_amount"]) + (noise * 0.5 + 0.5) * params["noise_amount"]


def quantiles(field, weight, count: int = QUANTILES):
    """Field values below which 0, 1/(count-1), ... 1 of the weighted area lies."""
    mask = weight.ravel() > 0.001
    values, weights = field.ravel()[mask], weight.ravel()[mask]
    if values.size == 0:
        raise ValueError("the element has no visible pixels")
    order = np.argsort(values, kind="stable")
    values, weights = values[order], weights[order].astype(np.float64)
    cumulative = (np.cumsum(weights) - 0.5 * weights) / weights.sum()
    table = np.interp(np.linspace(0, 1, count), cumulative, values)
    table[0], table[-1] = values[0], values[-1]
    return table


def threshold_at(table, progress: float, margin: float):
    """Threshold for a progress value; fully clear of the field at 0 and 1."""
    if progress <= 0:
        return table[0] - margin
    if progress >= 1:
        return table[-1] + margin
    return float(np.interp(progress, np.linspace(0, 1, len(table)), table))


class Dissolve:
    def __init__(self, element, params, seed: int):
        self.params = {**DEFAULTS, **params}
        problems = core.check_params(params, DEFAULTS, "dissolve")
        if problems:
            raise ValueError("; ".join(problems))
        self.element = element
        height, width = element.shape[:2]
        self.height = height
        self.field = raw_field(width, height, self.params, seed, element[..., 3])
        gy, gx = np.gradient(self.field)
        self.gradient = np.maximum(np.hypot(gx, gy), 1e-6)
        self.table = quantiles(self.field, element[..., 3])

    def frame(self, progress: float):
        p = self.params
        progress = float(np.clip(progress, 0, 1))
        removed = 1 - progress if p["reveal"] else progress
        if removed <= 0:
            return self.element.copy()
        if removed >= 1:
            return np.zeros_like(self.element)
        threshold = threshold_at(self.table, removed, 0.0)
        # One-pixel anti-aliasing from the local slope.
        keep = core.smoothstep(-0.75, 0.75, (self.field - threshold) / self.gradient)
        out = self.element * keep[..., None].astype(np.float32)

        width_px = max(p["edge_width"] * self.height, 1.0)
        # Exact pixel distance to the removed region: the burn band keeps one width
        # everywhere, where a slope estimate would smear it across flat noise.
        kept = (self.field >= threshold).astype(np.uint8)
        distance = core.cv().distanceTransform(kept, core.cv().DIST_L2, core.cv().DIST_MASK_PRECISE)
        band = np.exp(-np.maximum(distance - 1, 0) / width_px) * keep
        envelope = float(np.clip(min(removed, 1 - removed) / 0.06, 0, 1))
        band = (band * self.element[..., 3] * envelope).astype(np.float32)
        hot = core.smoothstep(0.55, 1.0, band)[..., None]
        colour = core.hex_to_linear(p["edge_colour"]) * (1 - hot) + core.hex_to_linear(p["hot_colour"]) * hot
        out[..., :3] *= 1 - band[..., None] * 0.85
        out[..., :3] += colour * band[..., None] * p["edge_glow"]
        return out.astype(np.float32)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    core.add_render_arguments(parser, "out/dissolve")
    parser.add_argument("--input", help="PNG element with straight alpha, which also sets the frame size "
                        "(default: a built-in canister)")
    parser.add_argument("--field", choices=FIELDS, default="noise")
    parser.add_argument("--scale", type=float, default=DEFAULTS["scale"], help="noise cells per frame height")
    parser.add_argument("--noise-amount", type=float, default=DEFAULTS["noise_amount"],
                        help="share of noise in linear, radial and shape fields, 0..1")
    parser.add_argument("--angle", type=float, default=0.0, help="direction the removal travels, in degrees; 0 is rightwards, 90 downwards. "
                             "With --reveal the element builds up the opposite way")
    parser.add_argument("--centre", type=float, nargs=2, default=DEFAULTS["centre"], metavar=("X", "Y"),
                        help="origin of the radial field, as fractions of width and height")
    parser.add_argument("--octaves", type=int, default=DEFAULTS["octaves"])
    parser.add_argument("--edge-width", type=float, default=DEFAULTS["edge_width"], help="fraction of frame height")
    parser.add_argument("--edge-glow", type=float, default=DEFAULTS["edge_glow"])
    parser.add_argument("--edge-colour", default=DEFAULTS["edge_colour"])
    parser.add_argument("--hot-colour", default=DEFAULTS["hot_colour"])
    parser.add_argument("--reveal", action="store_true", help="build the element up instead of removing it")
    parser.add_argument("--quantiles", action="store_true",
                        help="print the 33 thresholds as JSON (for the GLSL version) and exit")
    args = parser.parse_args(argv)
    core.check_render_arguments(parser, args)

    try:
        if args.input:
            element = core.from_straight_display(core.read_png(args.input))
        else:
            element = demo_element(args.width, args.height)
        effect = Dissolve(element, {
            "field": args.field, "scale": args.scale, "noise_amount": args.noise_amount, "angle": args.angle,
            "edge_width": args.edge_width, "edge_glow": args.edge_glow, "edge_colour": args.edge_colour,
            "reveal": args.reveal, "centre": list(args.centre), "octaves": args.octaves,
            "hot_colour": args.hot_colour,
        }, args.seed)
    except (ValueError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    if args.quantiles:
        print(json.dumps([round(float(v), 6) for v in effect.table]))
        return 0
    core.write_sequence(args, lambda i: effect.frame(i / max(args.frames - 1, 1)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
