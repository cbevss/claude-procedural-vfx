"""Shared maths, compositing and file I/O for the effect generators.

Conventions, used by every script here:

* A frame is a float32 array, height x width x 4, RGBA order, **linear light**
  (Rec.709 primaries), **premultiplied** alpha. Colour may exceed alpha: that is
  emission, and it survives "over" as pure addition.
* Coordinates: x right, y down, pixel centres at +0.5. Lengths in effect
  parameters are fractions of the frame height, so a preset looks the same at
  any resolution.
* PNG output is **straight** alpha with sRGB-encoded colour (the PNG standard).
  EXR output is **premultiplied**, linear, 32-bit float (the OpenEXR convention).
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

try:
    import numpy as np
except ImportError as problem:  # pragma: no cover
    raise SystemExit("NumPy is required: python -m pip install numpy opencv-python-headless") from problem


def cv():
    """Import OpenCV only when a function needs it."""
    try:
        import cv2
    except ImportError as problem:  # pragma: no cover
        raise SystemExit("OpenCV is required: python -m pip install opencv-python-headless") from problem
    return cv2


# ---------------------------------------------------------------- hashing and noise

_S = 0.7071067811865476
GRADIENTS = np.array(
    [(1, 0), (-1, 0), (0, 1), (0, -1), (_S, _S), (-_S, _S), (_S, -_S), (-_S, -_S)], dtype=np.float32
)
NOISE_PEAK = 0.7071067811865476  # bound of 2D gradient noise with unit gradients


def pcg3d(x, y, z):
    """pcg3d integer hash (Jarzynski and Olano, JCGT 2020). Returns the first output word.

    The same arithmetic runs in GLSL ES 3.00, where unsigned overflow wraps, and
    in JavaScript with Math.imul, so all three produce identical noise lattices.
    """
    x, y, z = (np.atleast_1d(np.asarray(v, dtype=np.int64) & 0xFFFFFFFF).astype(np.uint32) for v in (x, y, z))
    x, y, z = np.broadcast_arrays(x, y, z)
    mul, inc = np.uint32(1664525), np.uint32(1013904223)
    with np.errstate(over="ignore"):
        x, y, z = x * mul + inc, y * mul + inc, z * mul + inc
        x = x + y * z
        y = y + z * x
        z = z + x * y
        x, y, z = x ^ (x >> 16), y ^ (y >> 16), z ^ (z >> 16)
        x = x + y * z
    return x


def noise2(x, y, seed: int = 0):
    """2D gradient noise with Perlin's quintic fade. Range within +-0.7071."""
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    x, y = np.broadcast_arrays(x, y)
    x0, y0 = np.floor(x), np.floor(y)
    fx, fy = x - x0, y - y0
    ix, iy = x0.astype(np.int64), y0.astype(np.int64)

    def corner(dx, dy):
        g = GRADIENTS[pcg3d(ix + dx, iy + dy, seed).reshape(np.atleast_1d(ix).shape) >> np.uint32(29)]
        g = g.reshape(x.shape + (2,))
        return g[..., 0] * (fx - dx) + g[..., 1] * (fy - dy)

    u = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    v = fy * fy * fy * (fy * (fy * 6 - 15) + 10)
    top = corner(0, 0) * (1 - u) + corner(1, 0) * u
    bottom = corner(0, 1) * (1 - u) + corner(1, 1) * u
    return (top * (1 - v) + bottom * v).astype(np.float32)


def fbm(x, y, seed: int = 0, octaves: int = 4, lacunarity: float = 2.0, gain: float = 0.5):
    """Fractal sum of noise2, normalised by the sum of amplitudes. Octave i uses seed + i."""
    total, amplitude, frequency, norm = 0.0, 1.0, 1.0, 0.0
    for octave in range(octaves):
        total = total + amplitude * noise2(np.asarray(x) * frequency, np.asarray(y) * frequency, seed + octave)
        norm += amplitude
        amplitude *= gain
        frequency *= lacunarity
    return total / norm


# ---------------------------------------------------------------- scalar helpers

def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def bridson_ramp(r):
    """Smooth ramp from Bridson et al. 2007, equation 4: 0 at r=0, 1 for r>=1."""
    r = np.clip(r, -1.0, 1.0)
    return (15 * r - 10 * r ** 3 + 3 * r ** 5) / 8


def half_life_decay(fps: float, half_life: float) -> float:
    """Per-frame multiplier that halves a value every half_life seconds at any frame rate."""
    return 0.0 if half_life <= 0 else float(0.5 ** (1.0 / (fps * half_life)))


def pixel_grid(width: int, height: int):
    x, y = np.meshgrid(np.arange(width, dtype=np.float32) + 0.5, np.arange(height, dtype=np.float32) + 0.5)
    return x, y


# ---------------------------------------------------------------- signed distance fields (negative inside)

def sd_circle(x, y, cx, cy, radius):
    return np.hypot(x - cx, y - cy) - radius


def sd_round_box(x, y, cx, cy, half_w, half_h, radius):
    qx = np.abs(x - cx) - half_w + radius
    qy = np.abs(y - cy) - half_h + radius
    return np.minimum(np.maximum(qx, qy), 0) + np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) - radius


def sd_segment(x, y, ax, ay, bx, by):
    pax, pay, bax, bay = x - ax, y - ay, bx - ax, by - ay
    h = np.clip((pax * bax + pay * bay) / (bax * bax + bay * bay), 0, 1)
    return np.hypot(pax - bax * h, pay - bay * h)


def smin(a, b, k):
    """Quadratic smooth minimum (Quilez); k is the blend thickness in distance units."""
    k4 = 4.0 * k
    h = np.maximum(k4 - np.abs(a - b), 0) / k4
    return np.minimum(a, b) - h * h * k4 * 0.25


def sdf_from_mask(mask):
    """Signed distance in pixels from a coverage mask (0..1), negative inside."""
    cv2 = cv()
    inside = (np.asarray(mask) >= 0.5).astype(np.uint8)
    d_in = cv2.distanceTransform(inside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    d_out = cv2.distanceTransform(1 - inside, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    return (d_out - d_in + np.where(inside > 0, 0.5, -0.5)).astype(np.float32)


def coverage(distance_px, softness: float = 1.0):
    """Anti-aliased coverage from a signed distance in pixels."""
    return np.clip(0.5 - distance_px / softness, 0, 1)


# ---------------------------------------------------------------- colour

def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((np.maximum(c, 0) + 0.055) / 1.055) ** 2.4).astype(np.float32)


def linear_to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float32), 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055).astype(np.float32)


def hex_to_linear(text: str):
    text = text.lstrip("#")
    if len(text) != 6:
        raise ValueError(f"colour must be #RRGGBB, got {text!r}")
    return srgb_to_linear([int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def soft_clip(c, knee: float = 0.8):
    """Leave values under the knee untouched and roll the rest off towards 1."""
    c = np.asarray(c, dtype=np.float32)
    span = 1.0 - knee
    return np.where(c <= knee, c, knee + span * (1 - np.exp(-(c - knee) / span))).astype(np.float32)


def roll_off_light(rgb, alpha):
    """Fit premultiplied HDR colour into 0..1 without touching ordinary artwork.

    Colour up to alpha is the surface itself and passes unchanged, so a white logo
    stays white. Only light above the coverage is rolled off, into the headroom left.
    """
    body = np.minimum(rgb, alpha[..., None])
    room = np.maximum(1.0 - body, 1e-6)
    return (body + room * soft_clip((rgb - body) / room)).astype(np.float32)


# ---------------------------------------------------------------- compositing (premultiplied)

def blank(width: int, height: int):
    return np.zeros((height, width, 4), dtype=np.float32)


def solid(colour, alpha):
    """Premultiplied layer from a linear colour and a coverage array."""
    alpha = np.asarray(alpha, dtype=np.float32)
    out = np.empty(alpha.shape + (4,), dtype=np.float32)
    out[..., :3] = np.asarray(colour, dtype=np.float32) * alpha[..., None]
    out[..., 3] = alpha
    return out


def emission(colour, intensity):
    """Additive-only layer: colour with alpha 0."""
    intensity = np.asarray(intensity, dtype=np.float32)
    out = np.zeros(intensity.shape + (4,), dtype=np.float32)
    out[..., :3] = np.asarray(colour, dtype=np.float32) * intensity[..., None]
    return out


BLEND_MODES = ("over", "add", "screen", "multiply")


def composite(dst, src, mode: str = "over", opacity: float = 1.0):
    """Composite premultiplied src onto premultiplied dst (W3C Compositing and Blending)."""
    src = src * np.float32(opacity)
    sa, da = src[..., 3:4], dst[..., 3:4]
    sc, dc = src[..., :3], dst[..., :3]
    out = np.empty_like(dst)
    if mode == "over":
        out[..., :3] = sc + dc * (1 - sa)
        out[..., 3:4] = sa + da * (1 - sa)
    elif mode == "add":
        # Light adds; coverage accumulates like "over" so alpha never exceeds 1.
        out[..., :3] = sc + dc
        out[..., 3:4] = sa + da * (1 - sa)
    elif mode in ("screen", "multiply"):
        # B() is defined on straight colour; this is the premultiplied expansion.
        if mode == "screen":
            mixed = sc * da + dc * sa - sc * dc
        else:
            mixed = sc * dc
        out[..., :3] = sc * (1 - da) + dc * (1 - sa) + mixed
        out[..., 3:4] = sa + da * (1 - sa)
    else:
        raise ValueError(f"unknown blend mode {mode!r}; use one of {BLEND_MODES}")
    return out.astype(np.float32)


# ---------------------------------------------------------------- glow

def bloom(rgb, levels: int = 6, base_sigma: float = 0.004, falloff: float = 0.75):
    """Sum of Gaussians with doubling radius: a tight core plus a long soft tail.

    base_sigma is a fraction of the frame height. Weights sum to 1, so the glow
    carries the same total light as its source (before any strength factor).
    Light leaving the frame is lost (zero border), never reflected back.
    """
    cv2 = cv()
    height, width = rgb.shape[:2]
    weights = np.array([falloff ** i for i in range(levels)], dtype=np.float32)
    weights /= weights.sum()
    total = np.zeros_like(rgb)
    for i, weight in enumerate(weights):
        sigma = base_sigma * height * (2 ** i)
        factor = max(1, int(sigma // 4))  # blur large radii at reduced size
        if factor > 1:
            # Pad to a multiple of factor so the area downsample stays energy preserving.
            pad_h, pad_w = (-height) % factor, (-width) % factor
            padded = cv2.copyMakeBorder(rgb, 0, pad_h, 0, pad_w, cv2.BORDER_CONSTANT, value=0)
            small = cv2.resize(padded, ((width + pad_w) // factor, (height + pad_h) // factor),
                               interpolation=cv2.INTER_AREA)
        else:
            small = rgb
        blurred = cv2.GaussianBlur(small, (0, 0), sigmaX=sigma / factor, borderType=cv2.BORDER_CONSTANT)
        if factor > 1:
            full = (blurred.shape[1] * factor, blurred.shape[0] * factor)
            blurred = cv2.resize(blurred, full, interpolation=cv2.INTER_LINEAR)[:height, :width]
        total += weight * blurred.reshape(rgb.shape)
    return total.astype(np.float32)


# ---------------------------------------------------------------- warping

def displace(image, dx, dy):
    """Move image content by (dx, dy) pixels. cv2.remap samples backwards, hence the minus."""
    cv2 = cv()
    x, y = np.meshgrid(np.arange(image.shape[1], dtype=np.float32), np.arange(image.shape[0], dtype=np.float32))
    return cv2.remap(image, (x - dx).astype(np.float32), (y - dy).astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


# ---------------------------------------------------------------- alpha conversion and files

def to_straight_display(frame, mode: str = "coverage"):
    """Premultiplied linear frame to straight-alpha, sRGB-encoded RGBA in 0..1.

    mode "coverage": keep alpha; emission outside coverage is lost or clipped.
    mode "emissive": raise alpha to the brightest channel so glow survives. Over
    black this is exact; over a bright plate it darkens slightly compared with a
    true add. Ship a separate add pass when that matters.
    """
    alpha = np.clip(frame[..., 3], 0, 1)
    colour = roll_off_light(frame[..., :3], alpha)
    if mode == "emissive":
        alpha = np.maximum(alpha, colour.max(axis=-1))
    elif mode != "coverage":
        raise ValueError("mode must be 'coverage' or 'emissive'")
    safe = np.where(alpha > 1e-6, alpha, 1.0)[..., None]
    straight = np.clip(colour / safe, 0, 1)
    straight[alpha <= 1e-6] = 0
    out = np.empty_like(frame)
    out[..., :3] = linear_to_srgb(straight)
    out[..., 3] = alpha
    return out


def from_straight_display(rgba):
    """Straight-alpha sRGB RGBA in 0..1 back to premultiplied linear."""
    out = np.empty(rgba.shape, dtype=np.float32)
    out[..., 3] = rgba[..., 3]
    out[..., :3] = srgb_to_linear(rgba[..., :3]) * rgba[..., 3:4]
    return out


def write_png(path, rgba01, bits: int = 8):
    """Write an already display-encoded RGB or RGBA array (0..1)."""
    cv2 = cv()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    top = 255 if bits == 8 else 65535
    data = np.rint(np.clip(rgba01, 0, 1) * top).astype(np.uint8 if bits == 8 else np.uint16)
    order = [2, 1, 0, 3][: data.shape[2]]
    ok, encoded = cv2.imencode(".png", data[..., order])
    if not ok:
        raise OSError(f"could not encode {path.name}")
    path.write_bytes(encoded.tobytes())


def read_png(path):
    """Read a PNG as float RGBA in 0..1, without any colour conversion."""
    cv2 = cv()
    raw = np.frombuffer(Path(path).read_bytes(), dtype=np.uint8)
    data = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
    if data is None:
        raise ValueError(f"not a readable image: {path}")
    top = 65535.0 if data.dtype == np.uint16 else 255.0
    data = data.astype(np.float32) / top
    if data.ndim == 2:
        data = np.dstack([data] * 3)
    if data.shape[2] == 3:
        data = np.dstack([data, np.ones(data.shape[:2], np.float32)])
    return data[..., [2, 1, 0, 3]].copy()


EXR_MAGIC = 20000630


def _zip_pack(raw: bytes) -> bytes:
    """OpenEXR ZIP pre-filter (split even and odd bytes, then delta) and deflate."""
    data = np.frombuffer(raw, np.uint8)
    split = np.concatenate([data[0::2], data[1::2]]).astype(np.int16)
    split[1:] = split[1:] - split[:-1] + 128
    packed = zlib.compress((split & 0xFF).astype(np.uint8).tobytes(), 4)
    return packed if len(packed) < len(raw) else raw   # the format stores incompressible rows raw


def _zip_unpack(packed: bytes, size: int) -> bytes:
    if len(packed) == size:
        return packed
    delta = np.frombuffer(zlib.decompress(packed), np.uint8).astype(np.int64)
    delta[1:] -= 128
    split = (np.cumsum(delta) & 0xFF).astype(np.uint8)
    out = np.empty(size, np.uint8)
    half = (size + 1) // 2
    out[0::2], out[1::2] = split[:half], split[half:]
    return out.tobytes()


def write_exr(path, frame):
    """Scanline OpenEXR, float32 A, B, G, R channels, lossless ZIPS (one row per block)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    height, width = frame.shape[:2]

    def attribute(name, kind, value):
        return name.encode() + b"\0" + kind.encode() + b"\0" + struct.pack("<i", len(value)) + value

    channels = b"".join(c + b"\0" + struct.pack("<iB3xii", 2, 0, 1, 1) for c in (b"A", b"B", b"G", b"R")) + b"\0"
    window = struct.pack("<4i", 0, 0, width - 1, height - 1)
    header = struct.pack("<ii", EXR_MAGIC, 2) + b"".join([
        attribute("channels", "chlist", channels),
        attribute("compression", "compression", b"\2"),
        attribute("dataWindow", "box2i", window),
        attribute("displayWindow", "box2i", window),
        attribute("lineOrder", "lineOrder", b"\0"),
        attribute("pixelAspectRatio", "float", struct.pack("<f", 1.0)),
        attribute("screenWindowCenter", "v2f", struct.pack("<ff", 0.0, 0.0)),
        attribute("screenWindowWidth", "float", struct.pack("<f", 1.0)),
    ]) + b"\0"
    first = len(header) + 8 * height
    planar = np.ascontiguousarray(frame[..., [3, 2, 1, 0]].transpose(0, 2, 1), dtype="<f4")
    rows = [_zip_pack(planar[y].tobytes()) for y in range(height)]
    offsets, position = [], first
    for row in rows:
        offsets.append(position)
        position += 8 + len(row)
    with path.open("wb") as handle:
        handle.write(header + struct.pack(f"<{height}Q", *offsets))
        for y, row in enumerate(rows):
            handle.write(struct.pack("<ii", y, len(row)) + row)


def read_exr(path):
    """Read files written by write_exr (not a general EXR reader)."""
    data = Path(path).read_bytes()
    if struct.unpack_from("<i", data, 0)[0] != EXR_MAGIC:
        raise ValueError(f"not an OpenEXR file: {path}")
    position, window = 8, None
    while data[position]:
        end = data.index(b"\0", position)
        name = data[position:end].decode()
        position = data.index(b"\0", end + 1) + 1
        size = struct.unpack_from("<i", data, position)[0]
        value = data[position + 4: position + 4 + size]
        position += 4 + size
        if name == "dataWindow":
            window = struct.unpack("<4i", value)
        if name == "compression" and value != b"\2":
            raise ValueError("read_exr only reads the ZIPS files this skill writes")
        if name == "channels" and len(value) != 4 * 18 + 1:
            raise ValueError("read_exr expects exactly the A, B, G, R float channels")
    width, height = window[2] - window[0] + 1, window[3] - window[1] + 1
    offsets = struct.unpack_from(f"<{height}Q", data, position + 1)
    frame = np.empty((height, width, 4), dtype=np.float32)
    for y in range(height):
        size = struct.unpack_from("<i", data, offsets[y] + 4)[0]
        raw = _zip_unpack(data[offsets[y] + 8: offsets[y] + 8 + size], width * 16)
        planes = np.frombuffer(raw, dtype="<f4")
        frame[y] = planes.reshape(4, width).T[:, [3, 2, 1, 0]]
    return frame


def save_frame(path, frame, alpha_mode: str = "emissive", bits: int = 8):
    """Write one frame as .exr (premultiplied linear) or .png (straight sRGB), by suffix."""
    path = Path(path)
    if path.suffix.lower() == ".exr":
        write_exr(path, frame)
    elif path.suffix.lower() == ".png":
        write_png(path, to_straight_display(frame, alpha_mode), bits)
    else:
        raise ValueError("output suffix must be .png or .exr")


def over_background(frame, colour=(0.004, 0.005, 0.008)):
    """Display-ready opaque RGB of a frame over a flat linear background (for previews)."""
    rgb = frame[..., :3] + np.asarray(colour, np.float32) * (1 - frame[..., 3:4])
    return linear_to_srgb(soft_clip(rgb))


# ---------------------------------------------------------------- shared command line

def add_render_arguments(parser, out: str, frames: int = 48):
    parser.add_argument("--out", default=out, help="output folder for the image sequence (default: %(default)s)")
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--frames", type=int, default=frames)
    parser.add_argument("--fps", type=float, default=24.0)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--format", choices=("png", "exr"), default="png",
                        help="png: straight alpha, sRGB. exr: premultiplied, linear float")
    parser.add_argument("--alpha-mode", choices=("coverage", "emissive"), default="emissive",
                        help="how PNG alpha treats additive light (default: %(default)s)")
    add_bits_argument(parser)


def add_bits_argument(parser):
    parser.add_argument("--bits", type=int, choices=(8, 16), default=8,
                        help="PNG bit depth; 16 avoids banding in wide, dim glows (default: %(default)s)")


def load_image(path):
    """A still as premultiplied linear RGBA: .exr written by this skill, or any image OpenCV reads."""
    path = Path(path)
    return read_exr(path) if path.suffix.lower() == ".exr" else from_straight_display(read_png(path))


def resize(frame, width: int, height: int):
    """Resample premultiplied linear pixels, so edges pick up no hidden colour."""
    cv2 = cv()
    shrink = width * height < frame.shape[0] * frame.shape[1]
    return cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA if shrink else cv2.INTER_LINEAR)


def fill(frame, width: int, height: int):
    """Scale and centre-crop to cover width x height."""
    if frame.shape[:2] == (height, width):
        return frame
    scale = max(width / frame.shape[1], height / frame.shape[0])
    w, h = max(width, round(frame.shape[1] * scale)), max(height, round(frame.shape[0] * scale))
    x, y = (w - width) // 2, (h - height) // 2
    return resize(frame, w, h)[y:y + height, x:x + width].copy()


def place(frame, width: int, height: int, image_height: float, centre):
    """Scale artwork to image_height (fraction of the canvas height) and centre it on a blank canvas."""
    h = max(1, round(image_height * height))
    w = max(1, round(frame.shape[1] * h / frame.shape[0]))
    small, out = resize(frame, w, h), blank(width, height)
    x, y = round(centre[0] * width - w / 2), round(centre[1] * height - h / 2)
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, width), min(y + h, height)
    if x0 < x1 and y0 < y1:
        out[y0:y1, x0:x1] = small[y0 - y:y1 - y, x0 - x:x1 - x]
    return out


def check_params(params, defaults, what: str) -> list[str]:
    """Problems with effect parameters: unknown names and values of the wrong kind."""
    problems = []
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    for name, value in params.items():
        if name not in defaults:
            problems.append(f"unknown params ['{name}'] for {what}")
            continue
        default = defaults[name]
        if isinstance(default, bool):
            good = isinstance(value, bool)
        elif isinstance(default, str) and default.startswith("#"):
            good = isinstance(value, str) and len(value) == 7 and value[0] == "#" \
                and all(c in "0123456789abcdefABCDEF" for c in value[1:])
        elif isinstance(default, str):
            good = isinstance(value, str)
        elif isinstance(default, (list, tuple)):
            good = isinstance(value, (list, tuple)) and len(value) == len(default) and all(map(number, value))
        elif default is None:                                # obstacle: nothing, or X Y R
            good = value is None or (isinstance(value, (list, tuple)) and len(value) == 3 and all(map(number, value)))
        else:
            good = number(value) and (isinstance(value, int) or not isinstance(default, int))
        if not good:
            problems.append(f"{what} param {name!r} has a bad value {value!r}; expected something like {default!r}")
    return problems


def check_render_arguments(parser, args):
    if min(args.width, args.height, args.frames) < 1 or args.fps <= 0:
        parser.error("--width, --height, --frames and --fps must be positive")
    if args.width > 8192 or args.height > 8192:
        parser.error("frames larger than 8192 pixels are not supported")


def write_sequence(args, render):
    """Call render(i) for each frame and save it. Returns the output folder."""
    folder = Path(args.out)
    for i in range(args.frames):
        save_frame(folder / f"frame_{i:04d}.{args.format}", render(i), args.alpha_mode, args.bits)
    print(f"wrote {args.frames} {args.format} frames to {folder.as_posix()}")
    return folder
