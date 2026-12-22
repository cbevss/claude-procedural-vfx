#!/usr/bin/env python3
"""Shockwave ring or water-style ripple, with a matching refraction displacement pass.

The ring radius grows as time**0.4 (the Sedov blast-wave similarity exponent),
breakup noise is sampled on a circle so it has no seam, and thin fast rings are
motion blurred by sub-frame sampling.
"""
from __future__ import annotations

import argparse
import sys

import vfx_core as core
from vfx_core import np

MODES = ("blast", "ripple")
DEFAULTS = {
    "mode": "blast", "centre": [0.5, 0.5], "max_radius": 0.75, "exponent": 0.4, "duration": 1.2,
    "width": 0.02, "intensity": 3.0, "colour": "#9fd4ff", "breakup": 0.45, "refraction": 0.025,
    "shutter": 180.0, "wavelength": 0.09, "speed": 0.45, "decay": 0.9,
}


def radius_at(t: float, params) -> float:
    """Ring radius as a fraction of frame height at time t seconds."""
    u = min(max(t / params["duration"], 0.0), 1.0)
    return params["max_radius"] * u ** params["exponent"]


class Shockwave:
    def __init__(self, width: int, height: int, params, seed: int):
        problems = core.check_params(params, DEFAULTS, "shockwave")
        if problems:
            raise ValueError("; ".join(problems))
        self.params = {**DEFAULTS, **params}
        if self.params["mode"] not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if self.params["duration"] <= 0:
            raise ValueError("duration must be positive")
        self.width, self.height, self.seed = width, height, seed
        x, y = core.pixel_grid(width, height)
        dx = (x - self.params["centre"][0] * width) / height
        dy = (y - self.params["centre"][1] * height) / height
        self.r = np.hypot(dx, dy).astype(np.float32)
        safe = np.maximum(self.r, 1e-6)
        self.ux, self.uy = (dx / safe).astype(np.float32), (dy / safe).astype(np.float32)
        # Noise on the unit circle: periodic in angle by construction.
        self.breakup = (core.fbm(self.ux * 4 + 11.3, self.uy * 4 + 5.7, seed, 4) / core.NOISE_PEAK).astype(np.float32)

    def _blast(self, t):
        p = self.params
        u = t / p["duration"]
        if not 0 < u < 1:
            zero = np.zeros_like(self.r)
            return zero, zero
        radius = radius_at(t, p) * (1 + 0.035 * p["breakup"] * self.breakup)
        width = p["width"] * (0.5 + 1.5 * u)
        delta = self.r - radius
        lead = np.exp(-(delta / (width * 0.35)) ** 2)        # sharp outer face
        trail = np.exp(-(delta / (width * 2.2)) ** 2)        # soft wake inside
        profile = np.where(delta > 0, lead, trail)
        fade = (1 - u) ** 2 * float(core.smoothstep(0.0, 0.04, u))
        light = profile * fade * np.clip(1 + p["breakup"] * self.breakup * 1.5, 0, None)
        # Derivative of a Gaussian, scaled to a peak of 1: pushes out ahead, pulls in behind.
        s = delta / width
        shift = p["refraction"] * (1 - u) * s * np.exp(0.5 - 0.5 * s * s)
        return light.astype(np.float32), shift.astype(np.float32)

    def _ripple(self, t):
        p = self.params
        if t <= 0:
            zero = np.zeros_like(self.r)
            return zero, zero
        behind = p["speed"] * t - self.r                      # distance inside the wavefront
        front = core.smoothstep(0.0, p["wavelength"] * 0.5, behind)
        tail = np.exp(-np.maximum(behind, 0) / (p["speed"] * p["decay"]))
        r0 = p["wavelength"]
        spread = np.sqrt(r0 / np.maximum(self.r, r0))         # 2D wave: amplitude falls as 1/sqrt(r)
        envelope = front * tail * spread * float(np.exp(-t / p["duration"]))
        phase = 2 * np.pi * behind / p["wavelength"]
        shift = p["refraction"] * envelope * np.cos(phase)
        light = envelope * np.maximum(np.sin(phase), 0) ** 6
        return light.astype(np.float32), shift.astype(np.float32)

    def sample(self, i: int, fps: float):
        """Ring light (premultiplied emission) and displacement (dx, dy in pixels) for frame i."""
        p = self.params
        t = i / fps
        exposure = p["shutter"] / 360.0 / fps
        function = self._blast if p["mode"] == "blast" else self._ripple
        travel = (radius_at(t + exposure, p) - radius_at(t, p)) if p["mode"] == "blast" else p["speed"] * exposure
        detail = p["width"] * 0.35 if p["mode"] == "blast" else p["wavelength"] / 6
        samples = 1 if exposure <= 0 else int(np.clip(np.ceil(travel / detail), 1, 16))
        light = np.zeros_like(self.r)
        shift = np.zeros_like(self.r)
        for k in range(samples):
            l, s = function(t + exposure * (k + 0.5) / samples)
            light += l
            shift += s
        light /= samples
        shift /= samples
        frame = core.emission(core.hex_to_linear(p["colour"]), light * p["intensity"])
        return frame, shift * self.ux * self.height, shift * self.uy * self.height

    def frame(self, i: int, fps: float):
        return self.sample(i, fps)[0]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    core.add_render_arguments(parser, "out/shockwave", frames=36)
    parser.add_argument("--mode", choices=MODES, default="blast")
    parser.add_argument("--centre", type=float, nargs=2, default=DEFAULTS["centre"], metavar=("X", "Y"),
                        help="origin as fractions of width and height")
    parser.add_argument("--max-radius", type=float, default=DEFAULTS["max_radius"], help="fraction of frame height")
    parser.add_argument("--duration", type=float, default=DEFAULTS["duration"], help="seconds")
    parser.add_argument("--width-fraction", type=float, default=DEFAULTS["width"], help="ring width / frame height")
    parser.add_argument("--intensity", type=float, default=DEFAULTS["intensity"])
    parser.add_argument("--colour", default=DEFAULTS["colour"])
    parser.add_argument("--refraction", type=float, default=DEFAULTS["refraction"],
                        help="peak displacement as a fraction of frame height")
    parser.add_argument("--breakup", type=float, default=DEFAULTS["breakup"], help="ring irregularity, 0..1")
    parser.add_argument("--wavelength", type=float, default=DEFAULTS["wavelength"],
                        help="ripple: crest spacing / frame height")
    parser.add_argument("--speed", type=float, default=DEFAULTS["speed"], help="ripple: frame heights per second")
    parser.add_argument("--decay", type=float, default=DEFAULTS["decay"],
                        help="ripple: seconds for crests behind the front to fall to 1/e")
    parser.add_argument("--start-frame", type=int, default=0, help="frame on which the wave begins")
    parser.add_argument("--shutter", type=float, default=DEFAULTS["shutter"], help="shutter angle; 0 disables blur")
    parser.add_argument("--plate", help="PNG to refract; output is then the distorted plate plus the ring")
    args = parser.parse_args(argv)
    core.check_render_arguments(parser, args)

    try:
        plate = None
        if args.plate:
            plate = core.from_straight_display(core.read_png(args.plate))
            args.height, args.width = plate.shape[:2]
        effect = Shockwave(args.width, args.height, {
            "mode": args.mode, "centre": list(args.centre), "max_radius": args.max_radius,
            "duration": args.duration, "width": args.width_fraction, "intensity": args.intensity,
            "colour": args.colour, "refraction": args.refraction, "shutter": args.shutter,
            "breakup": args.breakup, "wavelength": args.wavelength, "speed": args.speed, "decay": args.decay,
        }, args.seed)
    except (ValueError, OSError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2

    def render(i):
        if i < args.start_frame:
            return core.blank(args.width, args.height) if plate is None else plate
        ring, dx, dy = effect.sample(i - args.start_frame, args.fps)
        if plate is None:
            return ring
        return core.composite(core.displace(plate, dx, dy), ring, "add")

    core.write_sequence(args, render)
    return 0


if __name__ == "__main__":
    sys.exit(main())
