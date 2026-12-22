import numpy as np
import pytest

import dissolve
import echo
import flow_streaks
import glow_stack
import shockwave
import vfx_core as core


@pytest.fixture(scope="module")
def element():
    return dissolve.demo_element(160, 90)


@pytest.mark.parametrize("field", dissolve.FIELDS)
def test_dissolve_removes_the_asked_share_of_area(element, field):
    effect = dissolve.Dissolve(element, {"field": field}, seed=5)
    total = element[..., 3].sum()
    for progress in (0.25, 0.5, 0.75):
        remaining = effect.frame(progress)[..., 3].sum() / total
        assert remaining == pytest.approx(1 - progress, abs=0.04), (field, progress)


def test_dissolve_endpoints_are_clean(element):
    effect = dissolve.Dissolve(element, {}, seed=1)
    assert np.array_equal(effect.frame(0), element)
    assert not effect.frame(1).any()
    reveal = dissolve.Dissolve(element, {"reveal": True}, seed=1)
    assert not reveal.frame(0).any()
    assert np.array_equal(reveal.frame(1), element)


def test_dissolve_edge_has_light(element):
    frame = dissolve.Dissolve(element, {"edge_glow": 4.0}, seed=1).frame(0.5)
    assert frame[..., 0].max() > 1.5  # HDR ember above the element


def test_dissolve_rejects_bad_input(element):
    with pytest.raises(ValueError):
        dissolve.Dissolve(element, {"edgewidth": 1}, seed=1)
    with pytest.raises(ValueError):
        dissolve.Dissolve(np.zeros((8, 8, 4), np.float32), {}, seed=1)


def test_shockwave_radius_law():
    params = {**shockwave.DEFAULTS, "duration": 2.0, "max_radius": 1.0}
    assert shockwave.radius_at(0, params) == 0
    assert shockwave.radius_at(2.0, params) == pytest.approx(1.0)
    assert shockwave.radius_at(1.0, params) == pytest.approx(0.5 ** 0.4)


def test_shockwave_ring_sits_at_the_radius_and_is_additive():
    wave = shockwave.Shockwave(300, 300, {"breakup": 0.0, "shutter": 0.0, "max_radius": 0.5}, seed=1)
    frame, dx, dy = wave.sample(12, 24.0)
    assert not frame[..., 3].any()
    row = frame[150, 150:, 2]
    expected = shockwave.radius_at(0.5, wave.params) * 300
    assert abs(int(row.argmax()) - expected) <= 2
    # Displacement is radial: pushed outwards ahead of the ring, pulled in behind.
    assert dx[150, 150 + int(expected) + 4] > 0 > dx[150, 150 + int(expected) - 4]
    assert np.abs(dy[150, 150:]).max() < 1.0


def test_shockwave_breakup_has_no_angular_seam():
    wave = shockwave.Shockwave(200, 200, {}, seed=3)
    frame = wave.sample(10, 24.0)[0][..., 2]
    # atan2 wraps on the negative x axis; rows either side must still agree.
    assert np.abs(frame[99, :90] - frame[100, :90]).max() < 0.35 * frame.max()


def test_shockwave_motion_blur_fills_the_gap_between_frames():
    sharp = shockwave.Shockwave(200, 200, {"shutter": 0.0, "breakup": 0.0, "width": 0.005}, seed=1)
    blurred = shockwave.Shockwave(200, 200, {"shutter": 360.0, "breakup": 0.0, "width": 0.005}, seed=1)
    lit = lambda wave: (wave.sample(2, 24.0)[0][100, 100:, 2] > 0.2).sum()  # noqa: E731
    assert lit(blurred) > lit(sharp)


def test_ripple_stays_behind_the_wavefront():
    ripple = shockwave.Shockwave(200, 200, {"mode": "ripple", "speed": 0.5, "shutter": 0.0}, seed=1)
    frame, dx, _ = ripple.sample(12, 24.0)
    front = 0.5 * 0.5 * 200
    assert not frame[100, int(100 + front + 2):].any()
    assert not dx[100, int(100 + front + 2):].any()
    assert dx.any()
    with pytest.raises(ValueError):
        shockwave.Shockwave(10, 10, {"mode": "sonar"}, seed=1)


def test_flow_field_is_divergence_free():
    params = {**flow_streaks.DEFAULTS, "drift": [0.0, 0.0]}
    rng = np.random.default_rng(0)
    x = rng.uniform(0.1, 1.6, 400).astype(np.float32)
    y = rng.uniform(0.1, 0.9, 400).astype(np.float32)
    h = 0.01
    vx1, _ = flow_streaks.velocity(x + h, y, params, 3)
    vx0, _ = flow_streaks.velocity(x - h, y, params, 3)
    _, vy1 = flow_streaks.velocity(x, y + h, params, 3)
    _, vy0 = flow_streaks.velocity(x, y - h, params, 3)
    divergence = (vx1 - vx0 + vy1 - vy0) / (2 * h)
    shear = np.abs(vx1 - vx0) / (2 * h)
    assert np.abs(divergence).mean() < 0.05 * shear.mean()


def test_flow_slides_around_an_obstacle():
    params = {**flow_streaks.DEFAULTS, "drift": [0.0, 0.0], "obstacle": [0.8, 0.5, 0.2]}
    angle = np.linspace(0, 2 * np.pi, 90, dtype=np.float32)
    x, y = 0.8 + 0.2 * np.cos(angle), 0.5 + 0.2 * np.sin(angle)
    vx, vy = flow_streaks.velocity(x, y, params, 3, eps=1e-3)
    normal = vx * np.cos(angle) + vy * np.sin(angle)
    assert np.abs(normal).mean() < 0.1 * np.hypot(vx, vy).mean()


def test_flow_paths_are_deterministic_and_fps_independent():
    a = flow_streaks.FlowStreaks(160, 90, {"count": 20}, seed=2)
    b = flow_streaks.FlowStreaks(160, 90, {"count": 20}, seed=2)
    assert np.array_equal(a.paths(60), b.paths(60))
    at24, at48 = a.frame(12, 24.0, 24), b.frame(24, 48.0, 48)
    assert np.allclose(at24, at48)
    assert at24[..., :3].max() > 0 and not at24[..., 3].any()


def test_glow_is_additive_and_thresholdable():
    source = glow_stack.demo_source(160, 90, 0, 24)
    glow = glow_stack.glow_layer(source, strength=1.0)
    assert not glow[..., 3].any()
    assert glow[..., :3].sum() == pytest.approx(source[..., :3].sum(), rel=0.1)
    assert not glow_stack.glow_layer(source, threshold=50.0, knee=1.0).any()
    with pytest.raises(ValueError):
        glow_stack.glow_layer(source, radius=3)


def test_echo_halves_per_half_life():
    on = np.zeros((2, 2, 4), np.float32)
    on[..., :3] = 1
    off = np.zeros_like(on)
    out = list(echo.echo_frames([on] + [off] * 12, 24.0, 0.5, "max", strength=1.0))
    assert out[12][0, 0, 0] == pytest.approx(0.5, abs=1e-5)
    steady = list(echo.echo_frames([on] * 5, 24.0, 0.5, "max", strength=1.0))
    assert np.allclose(steady[-1], on)
    with pytest.raises(ValueError):
        list(echo.echo_frames([on], 24.0, 0.5, "trail"))


def test_flow_starts_with_full_trails_and_loops_with_its_life():
    flow = flow_streaks.FlowStreaks(160, 90, {"count": 60, "life": 1.0, "trail": 0.5}, seed=2)
    first, middle = flow.frame(0, 24.0, 48), flow.frame(12, 24.0, 48)
    assert first[..., :3].sum() > 0.5 * middle[..., :3].sum()
    assert np.array_equal(flow.frame(5, 24.0, 48), flow.frame(29, 24.0, 48))


def test_tracers_with_drift_stay_out_of_the_obstacle():
    flow = flow_streaks.FlowStreaks(320, 180, {"obstacle": [0.889, 0.5, 0.22]}, seed=7)
    path = flow.paths(240)[flow._life_steps:]
    inside = np.hypot(path[..., 0] - 0.889, path[..., 1] - 0.5) < 0.215
    assert inside.mean() < 0.002


def test_drift_is_uniform_far_away_and_doubles_beside_the_obstacle():
    params = {**flow_streaks.DEFAULTS, "drift": [0.1, 0.0], "obstacle": [0.0, 0.0, 0.2]}
    assert flow_streaks.drift_velocity(np.float64(0), np.float64(0.2), params)[0] == pytest.approx(0.2)
    assert flow_streaks.drift_velocity(np.float64(-0.2), np.float64(0), params)[0] == pytest.approx(0)
    assert flow_streaks.drift_velocity(np.float64(50), np.float64(0), params)[0] == pytest.approx(0.1, rel=1e-3)
