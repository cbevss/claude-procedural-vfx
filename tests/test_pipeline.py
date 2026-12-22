import json
import shutil
import subprocess
import sys

import numpy as np
import pytest

import export_passes
import render_recipe
import vfx_core as core
from conftest import ROOT

SCRIPTS = ["dissolve", "shockwave", "flow_streaks", "glow_stack", "echo", "render_recipe",
           "export_passes", "make_preview"]
RECIPES = sorted((ROOT / "templates").glob("*.recipe.json"))


def run(*args, **kwargs):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, **kwargs)


@pytest.mark.parametrize("name", SCRIPTS)
def test_help_exits_zero(name):
    done = run(ROOT / "scripts" / f"{name}.py", "--help")
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout


@pytest.mark.parametrize("script", ["examples/advanced/recombine.py", "examples/intermediate/compare.py"])
def test_example_help_exits_zero(script):
    assert run(ROOT / script, "--help").returncode == 0


@pytest.mark.parametrize("path", RECIPES, ids=lambda p: p.stem)
def test_shipped_recipes_are_valid(path):
    assert render_recipe.validate_recipe(json.loads(path.read_text(encoding="utf-8"))) == []


def small_recipe():
    data = json.loads((ROOT / "templates" / "product-reveal.recipe.json").read_text(encoding="utf-8"))
    data["canvas"].update(width=160, height=90, frames=40)
    return data


@pytest.mark.parametrize("change, message", [
    (lambda d: d["canvas"].pop("seed"), "seed"),
    (lambda d: d["canvas"].update(width=True), "expected integer"),
    (lambda d: d["layers"][1].update(blend="overlay"), "not one of"),
    (lambda d: d["layers"][1].update(id="plate"), "duplicate id"),
    (lambda d: d["layers"][1]["params"].update(cont=3), "unknown params"),
    (lambda d: d["layers"][1]["params"].update(count="many"), "bad value"),
    (lambda d: d["layers"][3]["params"].update(colour="red"), "bad value"),
    (lambda d: d["layers"][2]["params"].update(source="later"), "earlier layer"),
    (lambda d: d["layers"][3].update(start=30, end=10), "before end"),
    (lambda d: d["layers"][0].update(colour="red"), "unknown key"),
])
def test_recipe_errors_are_reported(change, message):
    data = small_recipe()
    change(data)
    assert any(message in p for p in render_recipe.validate_recipe(data))


def test_exported_passes_rebuild_the_beauty(tmp_path):
    recipe = tmp_path / "small.json"
    recipe.write_text(json.dumps(small_recipe()), encoding="utf-8")
    out = tmp_path / "shot"
    done = run(ROOT / "scripts" / "render_recipe.py", recipe, "--out", out, "--passes", "--format", "exr",
               "--frame", 12, "--frame", 33)
    assert done.returncode == 0, done.stderr
    done = run(ROOT / "examples" / "advanced" / "recombine.py", out)
    assert done.returncode == 0, done.stdout + done.stderr
    assert json.loads(done.stdout)["match"] is True


def test_two_shockwaves_rebuild(tmp_path):
    data = small_recipe()
    second = {"id": "wave_two", "type": "shockwave", "blend": "add", "start": 30, "params": {"centre": [0.3, 0.4]}}
    data["layers"].insert(5, second)
    (tmp_path / "two.json").write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "shot"
    done = run(ROOT / "scripts" / "render_recipe.py", tmp_path / "two.json", "--out", out, "--passes",
               "--format", "exr", "--frame", 33)
    assert done.returncode == 0, done.stderr
    assert core.read_exr(out / "displacement" / "wave_two" / "frame_0033.exr")[..., :2].any()
    assert json.loads(run(ROOT / "examples" / "advanced" / "recombine.py", out).stdout)["match"] is True


def test_recipe_uses_supplied_images(tmp_path):
    art = np.zeros((10, 20, 4), np.float32)
    art[..., 0], art[..., 3] = 1, 1                       # opaque red
    core.write_png(tmp_path / "art.png", art)
    for i, level in enumerate((0.2, 0.6)):
        core.write_png(tmp_path / "plate" / f"p_{i}.png", np.full((9, 16, 3), level, np.float32))
    data = {"canvas": {"width": 160, "height": 90, "fps": 24, "frames": 3, "seed": 1}, "layers": [
        {"id": "back", "type": "plate", "params": {"image": "plate"}},
        {"id": "logo", "type": "element", "params": {"image": "art.png", "image_height": 0.2}}]}
    recipe = render_recipe.Recipe(data, tmp_path)
    frames = [recipe.frame(i)[0] for i in range(3)]
    assert np.allclose(frames[0][45, 80], (1, 0, 0, 1))
    corners = [float(f[0, 0, 1]) for f in frames]
    assert corners == pytest.approx([float(core.srgb_to_linear(v)) for v in (0.2, 0.6, 0.6)], abs=2e-3)
    data["layers"][1]["params"]["image"] = "missing.png"
    (tmp_path / "r.json").write_text(json.dumps(data), encoding="utf-8")
    done = run(ROOT / "scripts" / "render_recipe.py", tmp_path / "r.json", "--out", tmp_path / "o")
    assert done.returncode == 2 and "missing.png" in done.stderr


def test_inserting_a_layer_does_not_change_the_others():
    data = small_recipe()
    before = render_recipe.Recipe(data).frame(10)[1]["streaks"]
    data["layers"].insert(1, {"id": "extra", "type": "flow_streaks", "blend": "add", "params": {"count": 5}})
    assert np.array_equal(render_recipe.Recipe(data).frame(10)[1]["streaks"], before)


def test_shockwave_start_frame(tmp_path):
    done = run(ROOT / "scripts" / "shockwave.py", "--width", 64, "--height", 36, "--frames", 5, "--start-frame", 3,
               "--format", "exr", "--out", tmp_path)
    assert done.returncode == 0, done.stderr
    lit = [bool(core.read_exr(tmp_path / f"frame_{i:04d}.exr").any()) for i in range(5)]
    assert lit == [False, False, False, True, True]


def test_cli_errors_have_nonzero_exit(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert run(ROOT / "scripts" / "render_recipe.py", bad).returncode == 1
    assert run(ROOT / "scripts" / "echo.py", "--input", tmp_path).returncode == 2
    assert run(ROOT / "scripts" / "dissolve.py", "--frames", 0).returncode == 2


def test_same_seed_same_bytes(tmp_path):
    for name in ("a", "b"):
        done = run(ROOT / "scripts" / "dissolve.py", "--width", 160, "--height", 90, "--frames", 3, "--out",
                   tmp_path / name)
        assert done.returncode == 0, done.stderr
    assert (tmp_path / "a" / "frame_0001.png").read_bytes() == (tmp_path / "b" / "frame_0001.png").read_bytes()


def test_export_splits_coverage_and_light(tmp_path):
    frame = np.zeros((4, 4, 4), np.float32)
    frame[0, 0] = (0.25, 0.25, 0.25, 0.5)   # half-covered grey
    frame[1, 1] = (0.6, 0.0, 0.0, 0.0)      # pure light
    export_passes.export(frame, tmp_path, "f", export_passes.PASSES, "coverage")
    assert np.array_equal(core.read_exr(tmp_path / "premult" / "f.exr"), frame)
    straight = core.read_png(tmp_path / "straight" / "f.png")
    assert straight[0, 0, 3] == pytest.approx(128 / 255)
    assert straight[0, 0, 0] == pytest.approx(float(core.linear_to_srgb(0.5)), abs=1 / 255)
    assert straight[1, 1, 3] == 0
    assert core.read_png(tmp_path / "matte" / "f.png")[0, 0, 0] == pytest.approx(0.5, abs=1e-4)
    add = core.read_png(tmp_path / "add" / "f.png")
    assert add[1, 1, 0] > 0.7 and add[0, 0, 0] == 0


def test_alpha_audit_tells_straight_from_premultiplied(tmp_path):
    alpha = np.tile(np.linspace(0, 1, 64, dtype=np.float32), (8, 1))
    straight = np.dstack([np.full_like(alpha, 0.8)] * 3 + [alpha])
    premultiplied = np.dstack([alpha * 0.8] * 3 + [alpha])
    core.write_png(tmp_path / "s.png", straight)
    core.write_png(tmp_path / "p.png", premultiplied)
    assert export_passes.check_png(tmp_path / "s.png")["verdict"].startswith("consistent with straight")
    assert export_passes.check_png(tmp_path / "p.png")["verdict"].startswith("looks premultiplied")
    # Multiplied in linear light, then encoded: must not be passed as straight.
    linear = np.dstack([core.linear_to_srgb(alpha * 0.8)] * 3 + [alpha])
    core.write_png(tmp_path / "l.png", linear)
    assert export_passes.check_png(tmp_path / "l.png")["verdict"].startswith("ambiguous")
    script = ROOT / "scripts" / "export_passes.py"
    assert run(script, "check", tmp_path / "s.png").returncode == 0
    assert run(script, "check", tmp_path / "p.png").returncode == 1


def test_raw_float_frames_load(tmp_path):
    frame = np.arange(2 * 3 * 4, dtype=np.float32).reshape(2, 3, 4)
    frame.tofile(tmp_path / "a.f32")
    assert np.array_equal(export_passes.load(tmp_path / "a.f32", 3, 2), frame)
    assert np.array_equal(export_passes.load(tmp_path / "a.f32", 3, 2, bottom_up=True), frame[::-1])
    with pytest.raises(ValueError):
        export_passes.load(tmp_path / "a.f32", 4, 4)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_javascript_noise_matches_numpy(tmp_path):
    points = [(x * 0.37 - 3.1, x * 0.61 - 7.3, x % 5) for x in range(60)]
    noise = (ROOT / "examples" / "intermediate" / "noise.mjs").as_uri()
    script = tmp_path / "n.mjs"
    script.write_text(
        f"import {{ noise2, pcg3d }} from {json.dumps(noise)};\n"
        f"const p = {json.dumps(points)};\n"
        "console.log(JSON.stringify([p.map(q => noise2(...q)), pcg3d(-5, 7, 11)]));\n", encoding="utf-8")
    done = subprocess.run(["node", str(script)], capture_output=True, text=True, check=True)
    values, word = json.loads(done.stdout)
    assert word == int(core.pcg3d(-5, 7, 11)[0])
    expected = [float(core.noise2(np.float32(x), np.float32(y), s).item()) for x, y, s in points]
    assert np.allclose(values, expected, atol=1e-5)


FFMPEG = shutil.which("ffmpeg")


@pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not installed")
def test_ffmpeg_reads_the_exr(tmp_path):
    frame = np.random.default_rng(8).random((6, 40, 4)).astype(np.float32) * 3
    frame[3:] = np.linspace(0, 1, 40, dtype=np.float32)[None, :, None] > 0.4  # rows 0-2 stay raw, 3-5 deflate
    core.write_exr(tmp_path / "a.exr", frame)
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(tmp_path / "a.exr"), "-f", "rawvideo",
                          "-pix_fmt", "gbrapf32le", "-"], capture_output=True, check=True).stdout
    planes = np.frombuffer(raw, "<f4").reshape(4, 6, 40)
    assert np.allclose(planes[[2, 0, 1, 3]].transpose(1, 2, 0), frame)


@pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not installed")
def test_ffmpeg_overlay_straight_alpha(tmp_path):
    rgba = np.zeros((2, 2, 4), np.float32)
    rgba[..., 0], rgba[..., 3] = 1, 128 / 255
    core.write_png(tmp_path / "half.png", rgba)
    raw = subprocess.run(
        [FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=white:s=2x2,format=gbrp", "-i",
         str(tmp_path / "half.png"), "-filter_complex", "[0][1]overlay=format=rgb", "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    assert np.allclose(list(raw[:3]), [255, 127, 127], atol=1)


@pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "examples/intermediate/node_modules").is_dir(),
                    reason="Node.js and npm install in examples/intermediate required")
def test_three_js_capture_matches_numpy(tmp_path):
    example = ROOT / "examples" / "intermediate"
    for effect in ("dissolve", "shockwave"):
        done = subprocess.run(["node", "capture.mjs", "--effect", effect, "--frames", "6", "--width", "320",
                               "--height", "180", "--out", str(tmp_path / effect)],
                              cwd=example, capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stdout + done.stderr
    done = run(example / "compare.py", "--captures", tmp_path, "--width", 320, "--height", 180)
    report = json.loads(done.stdout)
    assert report["shockwave"]["mean_abs_error"] < 1e-4
    assert report["dissolve"]["worst_matte_disagreement_percent"] < 0.1


@pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "examples/intermediate/node_modules").is_dir(),
                    reason="Node.js and npm install in examples/intermediate required")
def test_three_js_streak_paths_match_numpy():
    import flow_streaks
    script = ("import { FlowStreaks } from './effects.mjs';"
              "const f = new FlowStreaks(320, 180, { count: 40, seconds: 1 });"
              "console.log(JSON.stringify(f.tracers.map((t) => [...t.path])));")
    done = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT / "examples" / "intermediate",
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    flow = flow_streaks.FlowStreaks(320, 180, {"count": 40}, seed=7)
    theirs = np.array(json.loads(done.stdout)).reshape(40, -1, 2).transpose(1, 0, 2)
    ours = flow.paths(120)
    assert theirs.shape == ours.shape
    error = np.abs(theirs - ours)[flow._life_steps:]
    print("largest streak path difference, frame heights:", error.max())
    assert error.max() < 1 / 1080
