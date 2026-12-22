#!/usr/bin/env python3
"""Validate an effect recipe (JSON) and render it to a layered image sequence.

A recipe is a list of layers composited bottom to top in linear light. See
templates/effect-recipe.schema.json. With --passes each layer is also written on
its own, plus one refraction displacement per shockwave, so a compositor can rebuild the shot.
"""
from __future__ import annotations

import argparse
import json
import sys
import zlib
from pathlib import Path

import vfx_core as core
from vfx_core import np

import dissolve
import echo
import flow_streaks
import glow_stack
import shockwave

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "templates" / "effect-recipe.schema.json"
LAYER_TYPES = ("plate", "element", "dissolve", "shockwave", "flow_streaks", "glow")
# Artwork for "element" and "dissolve" layers; without "image" they use the demo canister.
ARTWORK = {"image": "art.png", "image_height": 0.7, "image_centre": [0.5, 0.5]}
PLATE = {"top": "#101624", "bottom": "#04050a", "image": "plate.png"}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".exr")


def check_schema(value, schema, path="recipe", root=None):
    """Small JSON Schema subset checker: the keywords the recipe schema uses."""
    root = root or schema
    if "$ref" in schema:
        target = root
        for part in schema["$ref"].lstrip("#/").split("/"):
            target = target[part]
        return check_schema(value, target, path, root)
    problems = []
    kinds = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool}
    kind = schema.get("type")
    if kind and (not isinstance(value, kinds[kind]) or (kind != "boolean" and isinstance(value, bool))):
        return [f"{path}: expected {kind}"]
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{path}: {value!r} is not one of {schema['enum']}")
    for key, test, text in (("minimum", lambda v, m: v < m, "below"), ("maximum", lambda v, m: v > m, "above"),
                            ("exclusiveMinimum", lambda v, m: v <= m, "not above")):
        if key in schema and test(value, schema[key]):
            problems.append(f"{path}: {value} is {text} {schema[key]}")
    if kind == "string" and "pattern" in schema:
        import re
        if not re.search(schema["pattern"], value):
            problems.append(f"{path}: {value!r} does not match {schema['pattern']}")
    if kind == "object":
        for name in schema.get("required", []):
            if name not in value:
                problems.append(f"{path}: missing {name!r}")
        properties = schema.get("properties", {})
        for name, item in value.items():
            if name in properties:
                problems += check_schema(item, properties[name], f"{path}.{name}", root)
            elif schema.get("additionalProperties") is False:
                problems.append(f"{path}: unknown key {name!r}")
    if kind == "array":
        if len(value) < schema.get("minItems", 0):
            problems.append(f"{path}: needs at least {schema['minItems']} items")
        if len(value) > schema.get("maxItems", len(value)):
            problems.append(f"{path}: allows at most {schema['maxItems']} items")
        for i, item in enumerate(value):
            problems += check_schema(item, schema.get("items", {}), f"{path}[{i}]", root)
    return problems


def validate_recipe(recipe) -> list[str]:
    """Schema problems first, then the rules a schema cannot express."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    problems = check_schema(recipe, schema)
    if problems:
        return problems
    seen = set()
    frames = recipe["canvas"]["frames"]
    for layer in recipe["layers"]:
        name = layer["id"]
        if name in seen:
            problems.append(f"layer {name!r}: duplicate id")
        seen.add(name)
        if layer.get("start", 0) >= layer.get("end", frames):
            problems.append(f"layer {name!r}: start must be before end")
        allowed = {
            "plate": PLATE, "element": ARTWORK, "dissolve": {**dissolve.DEFAULTS, **ARTWORK},
            "shockwave": shockwave.DEFAULTS, "flow_streaks": flow_streaks.DEFAULTS,
            "glow": {**glow_stack.DEFAULTS, "source": "layer_id"},
        }[layer["type"]]
        problems += [f"layer {name!r}: {p}" for p in
                     core.check_params(layer.get("params", {}), allowed, layer["type"])]
        source = layer.get("params", {}).get("source")
        if source and source not in seen - {name}:
            problems.append(f"layer {name!r}: glow source {source!r} must be an earlier layer")
    return problems


def layer_seed(seed: int, layer_id: str) -> int:
    """Seed from the layer id, so inserting or reordering layers leaves the others unchanged."""
    return seed + zlib.crc32(layer_id.encode("utf-8")) % 1_000_000


class Recipe:
    """A validated recipe. Relative image paths are resolved against `folder`."""

    def __init__(self, recipe, folder=Path(".")):
        problems = validate_recipe(recipe)
        if problems:
            raise ValueError("\n".join(problems))
        self.recipe = recipe
        canvas = recipe["canvas"]
        self.width, self.height = canvas["width"], canvas["height"]
        self.fps, self.frames, self.seed = canvas["fps"], canvas["frames"], canvas["seed"]
        self.effects = {}
        self.plates = {}
        for layer in recipe["layers"]:
            params = dict(layer.get("params", {}))
            seed = layer_seed(self.seed, layer["id"])
            kind = layer["type"]
            if kind in ("element", "dissolve"):
                art = {k: params.pop(k, v) for k, v in {**ARTWORK, "image": None}.items()}
                if art["image"]:
                    element = core.place(core.load_image(Path(folder, art["image"])), self.width, self.height,
                                         art["image_height"], art["image_centre"])
                else:
                    element = dissolve.demo_element(self.width, self.height)
            if kind == "element":
                effect = element
            elif kind == "dissolve":
                effect = dissolve.Dissolve(element, params, seed)
            elif kind == "shockwave":
                effect = shockwave.Shockwave(self.width, self.height, params, seed)
            elif kind == "flow_streaks":
                effect = flow_streaks.FlowStreaks(self.width, self.height, params, seed)
            elif kind == "plate" and "image" in params:
                path = Path(folder, params["image"])
                files = sorted(p for p in path.glob("*") if p.suffix.lower() in IMAGE_SUFFIXES) \
                    if path.is_dir() else [path]
                if not files:
                    raise ValueError(f"no images in plate folder {params['image']}")
                self.plates[layer["id"]] = files
                effect = None
            elif kind == "plate":
                t = (np.arange(self.height, dtype=np.float32) + 0.5)[:, None, None] / self.height
                top = core.hex_to_linear(params.get("top", "#101624"))
                bottom = core.hex_to_linear(params.get("bottom", "#04050a"))
                colour = top * (1 - t) + bottom * t
                effect = np.ones((self.height, self.width, 4), dtype=np.float32)
                effect[..., :3] = colour
            else:
                effect = None
            self.effects[layer["id"]] = effect

    def plate_frame(self, name: str, i: int):
        """Still or footage behind the effects, scaled to cover; the last frame holds."""
        files = self.plates[name]
        path = files[min(i, len(files) - 1)]
        if self.effects[name] is None or self.effects[name][0] != path:
            self.effects[name] = (path, core.fill(core.load_image(path), self.width, self.height))
        return self.effects[name][1]

    def frame(self, i: int):
        """Return (beauty, {layer id: layer frame}, {shockwave id: (dx, dy)})."""
        beauty = core.blank(self.width, self.height)
        layers, waves = {}, {}
        for layer in self.recipe["layers"]:
            name, kind = layer["id"], layer["type"]
            start, end = layer.get("start", 0), layer.get("end", self.frames)
            if not start <= i < end:
                continue
            local, length = i - start, end - start
            effect = self.effects[name]
            if name in self.plates:
                out = self.plate_frame(name, local)
            elif kind in ("element", "plate"):
                out = effect
            elif kind == "dissolve":
                out = effect.frame(local / max(length - 1, 1))
            elif kind == "shockwave":
                out, sx, sy = effect.sample(local, self.fps)
                # Refract everything already composited below the ring.
                beauty = core.displace(beauty, sx, sy)
                waves[name] = (sx, sy)
            elif kind == "flow_streaks":
                out = effect.frame(local, self.fps, length)
            else:
                params = dict(layer.get("params", {}))
                source = params.pop("source", None)
                base = layers.get(source, core.blank(self.width, self.height)) if source else beauty
                out = glow_stack.glow_layer(base, **params)
            opacity = layer.get("opacity", 1.0)
            layers[name] = (out * np.float32(opacity)).astype(np.float32)
            beauty = core.composite(beauty, layers[name], layer.get("blend", "over"))
        return beauty, layers, waves


def render(recipe: Recipe, out: Path, fmt: str, passes: bool, only=None, bits: int = 8):
    indices = range(recipe.frames) if only is None else only
    for i in indices:
        beauty, layers, waves = recipe.frame(i)
        name = f"frame_{i:04d}.{fmt}"
        core.save_frame(out / "beauty" / name, beauty, bits=bits)
        if not passes:
            continue
        for layer in recipe.recipe["layers"]:
            frame = layers.get(layer["id"], core.blank(recipe.width, recipe.height))
            core.save_frame(out / "passes" / layer["id"] / name, frame, bits=bits)
            if layer["type"] == "shockwave":
                vectors = np.zeros_like(beauty)
                vectors[..., 3] = 1.0
                if layer["id"] in waves:
                    vectors[..., 0], vectors[..., 1] = waves[layer["id"]]
                core.write_exr(out / "displacement" / layer["id"] / f"frame_{i:04d}.exr", vectors)
    manifest = {
        "canvas": recipe.recipe["canvas"],
        "beauty": {"format": fmt, "alpha": "straight, sRGB" if fmt == "png" else "premultiplied, linear"},
        "passes": [{"id": l["id"], "blend": l.get("blend", "over"), "type": l["type"]}
                   for l in recipe.recipe["layers"]] if passes else [],
        "displacement": "displacement/<shockwave id>/: EXR, R=dx G=dy in pixels, x right and y down; move the "
                        "composite of everything below that layer, then add the layer" if passes else None,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("recipe", help="recipe JSON file")
    parser.add_argument("--out", default="out/recipe")
    parser.add_argument("--format", choices=("png", "exr"), default="png")
    parser.add_argument("--passes", action="store_true", help="also write one sequence per layer")
    parser.add_argument("--check-only", action="store_true", help="validate the recipe and exit")
    core.add_bits_argument(parser)
    parser.add_argument("--frame", type=int, action="append", help="render only this frame; repeatable")
    args = parser.parse_args(argv)
    try:
        data = json.loads(Path(args.recipe).read_text(encoding="utf-8"))
        problems = validate_recipe(data)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        if args.check_only:
            print("recipe is valid")
            return 0
        recipe = Recipe(data, Path(args.recipe).parent)
        if args.frame and not all(0 <= f < recipe.frames for f in args.frame):
            parser.error(f"--frame must be between 0 and {recipe.frames - 1}")
        render(recipe, Path(args.out), args.format, args.passes, args.frame, args.bits)
    except (OSError, ValueError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"rendered to {Path(args.out).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
