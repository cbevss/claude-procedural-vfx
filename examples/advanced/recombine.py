#!/usr/bin/env python3
"""Rebuild the beauty from the exported EXR passes, as a compositor would, and report the error."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import vfx_core as core  # noqa: E402
from vfx_core import np  # noqa: E402


def recombine(folder: Path, index: int):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    canvas = manifest["canvas"]
    out = core.blank(canvas["width"], canvas["height"])
    name = f"frame_{index:04d}.exr"
    for layer in manifest["passes"]:
        # The ring refracts everything below it, so warp before adding the ring.
        if layer["type"] == "shockwave":
            vectors = core.read_exr(folder / "displacement" / layer["id"] / name)
            out = core.displace(out, vectors[..., 0], vectors[..., 1])
        out = core.composite(out, core.read_exr(folder / "passes" / layer["id"] / name), layer["blend"])
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", help="output of render_recipe.py --format exr --passes")
    args = parser.parse_args(argv)
    folder = Path(args.folder)
    files = sorted((folder / "beauty").glob("*.exr"))
    if not files:
        print("error: no beauty EXR frames; render with --format exr --passes", file=sys.stderr)
        return 2
    worst = 0.0
    for path in files:
        index = int(path.stem.split("_")[-1])
        worst = max(worst, float(np.abs(recombine(folder, index) - core.read_exr(path)).max()))
    print(json.dumps({"frames": len(files), "max_abs_error": worst, "match": worst < 1e-5}))
    return 0 if worst < 1e-5 else 1


if __name__ == "__main__":
    sys.exit(main())
