#!/usr/bin/env python3
"""Compare Three.js captures with the NumPy generators, pixel for pixel."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import dissolve  # noqa: E402
import export_passes  # noqa: E402
import shockwave  # noqa: E402
import vfx_core as core  # noqa: E402
from vfx_core import np  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", default="out", help="folder holding dissolve/ and shockwave/ f32 frames")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--fps", type=float, default=24.0)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)
    width, height = args.width, args.height
    report = {}
    cpu_dissolve = dissolve.Dissolve(dissolve.demo_element(width, height), {}, args.seed)
    cpu_wave = shockwave.Shockwave(width, height, {}, args.seed)
    for name in ("dissolve", "shockwave"):
        files = sorted(Path(args.captures, name).glob("*.f32"))
        if not files:
            print(f"error: no f32 frames in {Path(args.captures, name).as_posix()}", file=sys.stderr)
            return 2
        errors, disagreement = [], []
        for i, path in enumerate(files):
            gpu = export_passes.load(path, width, height)
            if name == "dissolve":
                cpu = cpu_dissolve.frame(i / max(len(files) - 1, 1))
                # Coverage is the matte; the burn band is drawn differently by design.
                a, b = gpu[..., 3], cpu[..., 3]
                disagreement.append(float(((a > 0.5) != (b > 0.5)).mean()))
            else:
                cpu = cpu_wave.frame(i, args.fps)
                a, b = gpu[..., :3], cpu[..., :3]
            errors.append(float(np.abs(a - b).mean()))
        report[name] = {"frames": len(files), "mean_abs_error": round(float(np.mean(errors)), 6),
                        "worst_frame_error": round(float(np.max(errors)), 6)}
        if disagreement:
            report[name]["worst_matte_disagreement_percent"] = round(100 * max(disagreement), 4)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
