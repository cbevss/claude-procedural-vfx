#!/usr/bin/env python3
"""Streaks advected through a divergence-free curl-noise flow field.

Velocity is the 2D curl of an fBm potential (Bridson et al. 2007), so streaks
never pile up into sinks. Paths are integrated at a fixed 120 Hz, so the same
seed gives the same paths at 24, 30 or 60 fps. This is a streak layer of a few
hundred tracers, not a particle system.
"""
from __future__ import annotations

import argparse
import sys

import vfx_core as core
from vfx_core import np

SIM_HZ = 120
DEFAULTS = {
    "count": 260, "scale": 1.5, "octaves": 2, "speed": 0.4, "drift": [0.14, -0.02], "trail": 0.8,
    "life": 2.2, "thickness": 0.0045, "intensity": 3.0, "colour": "#66d9ff", "colour_b": "#8a6bff",
    "obstacle": None, "obstacle_band": 0.12,
}


def potential(x, y, params, seed):
    """Stream function at positions given in frame-height units."""
    psi = core.fbm(x * params["scale"], y * params["scale"], seed, params["octaves"]) / params["scale"]
    if params["obstacle"]:
        ox, oy, radius = params["obstacle"]
        distance = core.sd_circle(x, y, ox, oy, radius)
        # psi constant on the boundary makes the flow slide along it (Bridson eq. 3).
        psi = psi * core.bridson_ramp(np.maximum(distance, 0) / params["obstacle_band"]).astype(np.float32)
    return psi


def drift_velocity(x, y, params):
    """Uniform drift, bent around the obstacle as ideal flow past a cylinder.

    Stream function (Ux*Y - Uy*X) * (1 - R^2/r^2): tangent at the circle, at most
    twice the drift speed beside it, uniform far away.
    """
    ux, uy = params["drift"]
    if not params["obstacle"]:
        return ux, uy
    ox, oy, radius = params["obstacle"]
    px, py = x - ox, y - oy
    r2 = np.maximum(px * px + py * py, radius * radius)
    ratio = radius * radius / r2
    radial = 2 * ratio * (ux * px + uy * py) / r2
    return ux * (1 + ratio) - radial * px, uy * (1 + ratio) - radial * py


def velocity(x, y, params, seed, eps: float = 1e-2):
    """(d psi / dy, -d psi / dx) by central differences, plus the drift."""
    vx = (potential(x, y + eps, params, seed) - potential(x, y - eps, params, seed)) / (2 * eps)
    vy = -(potential(x + eps, y, params, seed) - potential(x - eps, y, params, seed)) / (2 * eps)
    drift_x, drift_y = drift_velocity(x, y, params)
    return vx * params["speed"] + drift_x, vy * params["speed"] + drift_y


class FlowStreaks:
    def __init__(self, width: int, height: int, params, seed: int):
        problems = core.check_params(params, DEFAULTS, "flow")
        if problems:
            raise ValueError("; ".join(problems))
        self.params = {**DEFAULTS, **params}
        if self.params["count"] < 1 or self.params["life"] <= 0 or self.params["trail"] <= 0:
            raise ValueError("count, life and trail must be positive")
        self.width, self.height, self.seed = width, height, seed
        count = self.params["count"]
        ids = np.arange(count)
        unit = lambda k: (core.pcg3d(ids, k, seed) / 4294967296.0).astype(np.float32)  # noqa: E731
        self.start_x = unit(101) * (width / height)
        self.start_y = unit(102)
        if self.params["obstacle"]:
            # Tracers born inside the obstacle start just outside it instead.
            ox, oy, radius = self.params["obstacle"]
            px, py = self.start_x - ox, self.start_y - oy
            r = np.maximum(np.hypot(px, py), 1e-6)
            push = np.where(r < radius, (2 - r / radius) * radius / r, 1).astype(np.float32)
            self.start_x, self.start_y = ox + px * push, oy + py * push
        self.phase = unit(103)
        self.tint = unit(104)
        self.gain = 0.35 + 0.65 * unit(105)
        self._paths = None
        self._steps = 0

    def paths(self, steps: int):
        """Positions, shape (life_steps + steps + 1, count, 2); time 0 is index `life_steps`.

        The stored pre-roll of one life gives frame 0 full trails. Each tracer restarts
        at the same point every `life` seconds, so the layer repeats with that period.
        """
        if self._paths is not None and self._steps >= steps:
            return self._paths
        p = self.params
        dt = 1.0 / SIM_HZ
        life_steps = max(2, int(round(p["life"] * SIM_HZ)))
        offset = (self.phase * life_steps).astype(np.int64)
        x, y = self.start_x.copy(), self.start_y.copy()
        out = np.empty((life_steps + steps + 1, p["count"], 2), dtype=np.float32)
        for step in range(-life_steps, steps + 1):
            reset = (step + offset) % life_steps == 0
            x = np.where(reset, self.start_x, x)
            y = np.where(reset, self.start_y, y)
            out[step + life_steps, :, 0], out[step + life_steps, :, 1] = x, y
            vx, vy = velocity(x, y, p, self.seed)
            mx, my = x + vx * dt * 0.5, y + vy * dt * 0.5       # midpoint (RK2)
            vx, vy = velocity(mx, my, p, self.seed)
            x, y = (x + vx * dt).astype(np.float32), (y + vy * dt).astype(np.float32)
        self._paths, self._steps = out, steps
        self._offset, self._life_steps = offset, life_steps
        return out

    def frame(self, i: int, fps: float, total_frames: int | None = None):
        cv2 = core.cv()
        p = self.params
        now = int(round(i / fps * SIM_HZ))
        last = int(round((total_frames or i + 1) / fps * SIM_HZ))
        paths = self.paths(max(now, last))
        age = (now + self._offset) % self._life_steps
        trail = int(round(p["trail"] * SIM_HZ))
        light = np.zeros((self.height, self.width, 3), dtype=np.float32)
        colour_a, colour_b = core.hex_to_linear(p["colour"]), core.hex_to_linear(p["colour_b"])
        thickness = max(1, int(round(p["thickness"] * self.height)))
        shift, step = 4, 3
        layer = np.zeros((self.height, self.width), dtype=np.float32)
        for tracer in range(p["count"]):
            length = min(trail, int(age[tracer]))
            if length < step:
                continue
            at = now + self._life_steps
            points = paths[at - length: at + 1, tracer][::-1][::step] * self.height
            fade = float(core.smoothstep(0, 0.2, age[tracer] / self._life_steps)
                         * core.smoothstep(0, 0.25, 1 - age[tracer] / self._life_steps))
            colour = colour_a * (1 - self.tint[tracer]) + colour_b * self.tint[tracer]
            low = np.floor(points.min(axis=0)).astype(int) - thickness - 2
            high = np.ceil(points.max(axis=0)).astype(int) + thickness + 2
            x0, y0 = max(low[0], 0), max(low[1], 0)
            x1, y1 = min(high[0], self.width), min(high[1], self.height)
            if x1 <= x0 or y1 <= y0:
                continue
            patch = layer[y0:y1, x0:x1]
            fixed = np.rint((points - (x0, y0) - 0.5) * (1 << shift)).astype(np.int32)
            segments = len(points) - 1
            for s in range(segments - 1, -1, -1):              # tail first, head drawn last
                head = 1 - s / max(trail / step, 1)
                cv2.line(patch, tuple(map(int, fixed[s])), tuple(map(int, fixed[s + 1])),
                         float(max(head, 0.0) ** 2), thickness, cv2.LINE_AA, shift)
            light[y0:y1, x0:x1] += patch[..., None] * (colour * fade * self.gain[tracer])
            patch[:] = 0
        out = np.zeros((self.height, self.width, 4), dtype=np.float32)
        out[..., :3] = light * p["intensity"]
        return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    core.add_render_arguments(parser, "out/flow", frames=48)
    parser.add_argument("--count", type=int, default=DEFAULTS["count"])
    parser.add_argument("--scale", type=float, default=DEFAULTS["scale"], help="noise cells per frame height")
    parser.add_argument("--speed", type=float, default=DEFAULTS["speed"])
    parser.add_argument("--drift", type=float, nargs=2, default=DEFAULTS["drift"], metavar=("VX", "VY"),
                        help="uniform velocity in frame heights per second")
    parser.add_argument("--trail", type=float, default=DEFAULTS["trail"], help="trail length in seconds")
    parser.add_argument("--life", type=float, default=DEFAULTS["life"],
                        help="seconds before a tracer restarts; the layer loops with this period")
    parser.add_argument("--thickness", type=float, default=DEFAULTS["thickness"], help="fraction of frame height")
    parser.add_argument("--obstacle", type=float, nargs=3, metavar=("X", "Y", "R"),
                        help="circle the flow goes around, in frame-height units")
    parser.add_argument("--intensity", type=float, default=DEFAULTS["intensity"])
    parser.add_argument("--colour", default=DEFAULTS["colour"])
    parser.add_argument("--colour-b", default=DEFAULTS["colour_b"], help="second colour; tracers mix the two")
    args = parser.parse_args(argv)
    core.check_render_arguments(parser, args)
    try:
        effect = FlowStreaks(args.width, args.height, {
            "count": args.count, "scale": args.scale, "speed": args.speed, "drift": list(args.drift),
            "trail": args.trail, "obstacle": list(args.obstacle) if args.obstacle else None,
            "intensity": args.intensity, "colour": args.colour, "colour_b": args.colour_b,
            "life": args.life, "thickness": args.thickness,
        }, args.seed)
        core.write_sequence(args, lambda i: effect.frame(i, args.fps, args.frames))
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
