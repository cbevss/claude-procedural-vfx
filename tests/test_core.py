import struct

import numpy as np
import pytest

import vfx_core as core

MASK = 0xFFFFFFFF


def pcg3d_reference(x, y, z):
    """Plain-integer transcription of the published pcg3d listing."""
    v = [(n * 1664525 + 1013904223) & MASK for n in (x, y, z)]
    for k in (0, 1, 2):
        v[k] = (v[k] + v[(k + 1) % 3] * v[(k + 2) % 3]) & MASK
    v = [n ^ (n >> 16) for n in v]
    return (v[0] + v[1] * v[2]) & MASK


def test_pcg3d_matches_integer_reference():
    for args in [(0, 0, 0), (1, 2, 3), (-5, 7, 11), (123456, -98765, 42)]:
        expected = pcg3d_reference(*[a & MASK for a in args])
        assert int(core.pcg3d(*args)[0]) == expected


def test_noise_is_zero_on_lattice_and_bounded():
    lattice = np.arange(-5, 6, dtype=np.float32)
    assert np.allclose(core.noise2(lattice, lattice * 2, 3), 0)
    x = np.random.default_rng(1).uniform(-50, 50, 200_000).astype(np.float32)
    y = np.random.default_rng(2).uniform(-50, 50, 200_000).astype(np.float32)
    values = core.noise2(x, y, 9)
    assert np.abs(values).max() <= core.NOISE_PEAK + 1e-6
    assert 0.45 < np.abs(values).max()  # the range is used, not just bounded
    assert abs(float(values.mean())) < 0.01


def test_noise_is_seeded():
    x = np.linspace(0.1, 9.3, 64, dtype=np.float32)
    assert np.array_equal(core.noise2(x, x, 4), core.noise2(x, x, 4))
    assert not np.allclose(core.noise2(x, x, 4), core.noise2(x, x, 5))


def test_sdf_known_answers():
    assert core.sd_circle(3.0, 4.0, 0, 0, 1) == pytest.approx(4)
    assert core.sd_round_box(0.0, 0.0, 0, 0, 2, 1, 0) == pytest.approx(-1)
    assert core.sd_round_box(5.0, 5.0, 0, 0, 2, 1, 0) == pytest.approx(5)
    assert core.sd_segment(1.0, 1.0, 0, 0, 2, 0) == pytest.approx(1)
    assert core.smin(1.0, 1.0, 0.2) == pytest.approx(0.8)
    assert core.smin(0.0, 5.0, 0.2) == pytest.approx(0.0)


def test_sdf_from_mask_is_symmetric_about_the_edge():
    mask = np.zeros((9, 20))
    mask[:, :10] = 1
    d = core.sdf_from_mask(mask)
    assert d[4, 9] == pytest.approx(-0.5)
    assert d[4, 10] == pytest.approx(0.5)


def test_bridson_ramp():
    assert core.bridson_ramp(0) == 0
    assert core.bridson_ramp(1) == 1
    assert core.bridson_ramp(5) == 1
    assert core.bridson_ramp(0.5) == pytest.approx((15 * 0.5 - 10 * 0.125 + 3 * 0.03125) / 8)


def test_srgb_transfer():
    assert core.srgb_to_linear(0.5) == pytest.approx(0.214041, abs=1e-5)
    x = np.linspace(0, 1, 101)
    assert np.allclose(core.linear_to_srgb(core.srgb_to_linear(x)), x, atol=1e-6)


def test_half_life_decay_is_frame_rate_independent():
    for fps in (24, 30, 60):
        assert core.half_life_decay(fps, 0.5) ** (fps * 0.5) == pytest.approx(0.5)


def px(r, g, b, a):
    return np.array([[[r, g, b, a]]], dtype=np.float32)


def test_blend_modes_known_answers():
    back, src = px(0.2, 0.4, 0.6, 1), px(0.5, 0, 0, 0.5)
    assert np.allclose(core.composite(back, src, "over"), px(0.6, 0.2, 0.3, 1))
    opaque = px(0.5, 0.5, 0.5, 1)
    assert np.allclose(core.composite(back, opaque, "screen"), px(0.6, 0.7, 0.8, 1))
    assert np.allclose(core.composite(back, opaque, "multiply"), px(0.1, 0.2, 0.3, 1))
    assert np.allclose(core.composite(back, px(1, 0, 0, 0), "over"), px(1.2, 0.4, 0.6, 1))


def test_blend_over_a_transparent_backdrop_returns_the_source():
    empty, src = core.blank(1, 1), px(0.3, 0.2, 0.1, 0.5)
    for mode in core.BLEND_MODES:
        assert np.allclose(core.composite(empty, src, mode), src), mode
    with pytest.raises(ValueError):
        core.composite(empty, src, "overlay")


def test_premultiplied_over_is_associative():
    rng = np.random.default_rng(0)
    layers = []
    for _ in range(3):
        a = rng.random((4, 4, 1), np.float32)
        layers.append(np.concatenate([rng.random((4, 4, 3), np.float32) * a, a], axis=-1))
    a, b, c = layers
    assert np.allclose(core.composite(core.composite(a, b), c), core.composite(a, core.composite(b, c)), atol=1e-6)


def test_bloom_conserves_light_and_loses_it_only_at_the_border():
    frame = np.zeros((181, 257, 3), np.float32)  # odd sizes exercise the padding
    frame[88:93, 126:131] = 10
    out = core.bloom(frame, levels=5, base_sigma=0.01)
    assert float(out.sum()) == pytest.approx(float(frame.sum()), rel=0.02)
    edge = np.zeros_like(frame)
    edge[0:5, 0:5] = 10
    assert float(core.bloom(edge, levels=5, base_sigma=0.01).sum()) < 0.7 * float(edge.sum())


def test_bloom_looks_the_same_at_two_resolutions():
    def centre_profile(h):
        frame = np.zeros((h, h, 3), np.float32)
        half = h // 40
        frame[h // 2 - half:h // 2 + half, h // 2 - half:h // 2 + half] = 1
        out = core.bloom(frame)
        return [float(out[h // 2, h // 2 + int(h * f), 0]) for f in (0.0, 0.05, 0.1, 0.2)]

    assert np.allclose(centre_profile(200), centre_profile(400), rtol=0.08, atol=0.002)


def test_straight_alpha_round_trip():
    a = np.linspace(0.05, 1, 20, dtype=np.float32)[None, :, None]
    frame = np.concatenate([a * 0.5, a * 0.25, a * 0.1, a], axis=-1)
    back = core.from_straight_display(core.to_straight_display(frame, "coverage"))
    assert np.allclose(back, frame, atol=1e-6)


def test_straight_colour_is_not_premultiplied():
    out = core.to_straight_display(px(0.25, 0, 0, 0.5), "coverage")
    assert out[0, 0, 3] == pytest.approx(0.5)
    assert out[0, 0, 0] == pytest.approx(float(core.linear_to_srgb(0.5)), abs=1e-6)


def test_emission_survives_png_only_in_emissive_mode():
    light = px(0.5, 0.1, 0, 0)
    assert np.all(core.to_straight_display(light, "coverage") == 0)
    kept = core.to_straight_display(light, "emissive")
    assert kept[0, 0, 3] == pytest.approx(0.5)
    # Exact over black.
    assert np.allclose(core.from_straight_display(kept)[..., :3], light[..., :3], atol=1e-6)


def test_png_round_trip_bit_depths(tmp_path):
    rgba = np.random.default_rng(3).random((5, 7, 4)).astype(np.float32)
    for bits, step in ((8, 1 / 255), (16, 1 / 65535)):
        core.write_png(tmp_path / "a.png", rgba, bits=bits)
        assert np.abs(core.read_png(tmp_path / "a.png") - rgba).max() <= step


def test_exr_round_trip_keeps_hdr_and_header(tmp_path):
    frame = np.random.default_rng(4).random((6, 11, 4)).astype(np.float32) * 8
    frame[0, 0] = (5.0, 0.0, 0.0, 0.0)
    path = tmp_path / "a.exr"
    core.write_exr(path, frame)
    data = path.read_bytes()
    assert struct.unpack_from("<ii", data) == (20000630, 2)
    assert np.array_equal(core.read_exr(path), frame)


def test_exr_rows_compress(tmp_path):
    frame = core.blank(200, 100)
    frame[40:60, 50:90] = (0.5, 0.25, 0.1, 1.0)
    core.write_exr(tmp_path / "a.exr", frame)
    assert (tmp_path / "a.exr").stat().st_size < frame.nbytes / 10
    assert np.array_equal(core.read_exr(tmp_path / "a.exr"), frame)


def test_png_export_leaves_surface_colour_alone():
    grey = np.linspace(0, 1, 21, dtype=np.float32)
    opaque = np.dstack([grey[None]] * 3 + [np.ones((1, 21), np.float32)])
    assert np.allclose(core.to_straight_display(opaque)[..., :3], core.linear_to_srgb(opaque[..., :3]), atol=1e-6)
    # A half-covered white pixel is still white; light above coverage rolls off below 1.
    assert np.allclose(core.to_straight_display(px(0.5, 0.5, 0.5, 0.5)), px(1, 1, 1, 0.5), atol=1e-6)
    assert 0.8 < core.roll_off_light(px(1.2, 0, 0, 0)[..., :3], np.zeros((1, 1), np.float32))[0, 0, 0] < 1


def test_place_and_fill_geometry():
    art = np.ones((20, 40, 4), np.float32)
    out = core.place(art, 200, 100, 0.2, (0.5, 0.5))
    assert out[..., 3].sum() == 20 * 40 and out[50, 100, 3] == 1 and out[39, 100, 3] == 0
    assert core.place(art, 200, 100, 0.2, (0.0, 0.0))[..., 3].sum() == 10 * 20  # clipped, not wrapped
    assert core.fill(art, 30, 60).shape == (60, 30, 4)
