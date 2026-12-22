# Fundamentals

- [Coordinates and units](#coordinates-and-units)
- [Noise](#noise)
- [Flow fields](#flow-fields)
- [Signed distance fields](#signed-distance-fields)
- [Alpha and colour](#alpha-and-colour)
- [Blend modes](#blend-modes)
- [Motion laws](#motion-laws)
- [Glow](#glow)

## Coordinates and units

x right, y down, pixel centres at +0.5. In GLSL `gl_FragCoord.y` runs upwards, so use `height - gl_FragCoord.y` if the CPU and GPU versions must agree. Lengths are fractions of frame height; times are seconds.

## Noise

Gradient (Perlin) noise interpolates the dot products of lattice gradients with the offset to each corner.

- Fade: `6t^5 - 15t^4 + 10t^3`. Its first and second derivatives vanish at the lattice, unlike `3t^2 - 2t^3`, whose second derivative jumps and shows as creases once you take slopes (flow fields, normals, edge widths).
- Range with unit gradients in 2D: within +-0.7071. Measured over two million samples here: -0.702 to 0.706, standard deviation 0.216, 64% of values inside +-0.2. Four-octave fBm: about +-0.50, deviation 0.132. Noise is **not** uniform.
- fBm: octave i has frequency `2^i` and amplitude `0.5^i`; divide by the amplitude sum so the range does not depend on the octave count. Stop when a cell is about two pixels: further octaves only alias.
- Hash: `pcg3d` (Jarzynski and Olano 2020). Unsigned overflow wraps in GLSL ES 3.00 and `Math.imul` wraps in JavaScript, so one seed gives one lattice everywhere. `sin()`-based hashes change with GPU precision.

```glsl
uvec3 pcg3d(uvec3 v) {
  v = v * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  return v;
}
```

## Flow fields

For a scalar potential psi(x, y), the velocity `v = (d psi/dy, -d psi/dx)` has zero divergence (Bridson et al. 2007): streaks swirl and never collect in sinks. Estimate derivatives by central differences with a step far smaller than a noise cell (0.01 frame heights here).

Obstacles: multiply psi by `ramp(distance / band)` with `ramp(r) = 15r/8 - 10r^3/8 + 3r^5/8` for r in [-1, 1], 1 beyond. A constant psi on the boundary means the velocity is tangent to it. A uniform drift added afterwards is **not** tangent and drives streaks straight through. Bend it as ideal flow past a cylinder: for centre-relative X, Y use `psi = (Ux*Y - Uy*X) * (1 - R^2/r^2)`, which is tangent at the circle, reaches twice the drift speed beside it and is uniform far away. `flow_streaks.py` does both, and moves tracers born inside the circle to just outside it.

Integrate with the midpoint method (RK2) at a fixed rate, 120 Hz here, independent of the delivery frame rate.

## Signed distance fields

Negative inside, positive outside, value = distance to the edge. Formulas (Quilez):

| Shape | Distance |
|---|---|
| circle | `length(p) - r` |
| box, half size b | `q = abs(p) - b; length(max(q,0)) + min(max(q.x,q.y),0)` |
| rounded box | box with half size `b - r`, minus r |
| segment a-b | `h = clamp(dot(p-a,b-a)/dot(b-a,b-a),0,1); length(p-a-(b-a)*h)` |
| ring of a shape | `abs(d) - thickness` |
| smooth union | `k4 = 4k; h = max(k4-abs(a-b),0)/k4; min(a,b) - h*h*k4/4` |

Coverage from distance in pixels: `clamp(0.5 - d, 0, 1)`. From an image matte use a Euclidean distance transform (`cv2.distanceTransform` with `DIST_L2` and `DIST_MASK_PRECISE`; the 3 and 5 masks are approximations).

## Alpha and colour

- Premultiplied: colour already scaled by coverage. `over`: `C = Cs + Cb(1 - as)`, `a = as + ab(1 - as)`. It is associative and filters correctly.
- Straight: colour independent of coverage. Required by PNG.
- Premultiplied colour may exceed alpha; alpha 0 with colour is legal OpenEXR and means emitted light.
- sRGB decode: `c/12.92` if `c <= 0.04045`, else `((c+0.055)/1.055)^2.4`. Encode: `12.92c` if `c <= 0.0031308`, else `1.055c^(1/2.4) - 0.055`. Premultiply in linear light, encode last.

## Blend modes

Premultiplied forms used by `vfx_core.composite` (Cs, Cb premultiplied):

| Mode | Colour | Use |
|---|---|---|
| over | `Cs + Cb(1-as)` | anything that occludes |
| add | `Cs + Cb` | light, sparks, glow |
| screen | `Cs + Cb - Cs*Cb` (for opaque layers) | soft light on display-range images; meaningless above 1.0 |
| multiply | `Cs*Cb` (for opaque layers) | shadows, stains, grime |

With partial coverage, screen and multiply follow the W3C form: the blend applies only where both layers exist (`Cs(1-ab) + Cb(1-as) + blended`).

Note that `add` here lets alpha accumulate like `over`, which differs from the W3C `plus-lighter` operator (`a = as + ab`). For pure light (alpha 0) they are identical.

## Motion laws

- Blast wave: a point explosion in air expands as `R ~ t^(2/5)` (Sedov-Taylor). Using exponent 0.4 gives the instant attack and long deceleration; a linear radius looks like a UI animation.
- Ripple: amplitude on a 2D surface falls as `1/sqrt(r)` because the energy spreads over a circumference (derivation, not a water solver). Damp in time as well; keep it behind the wavefront `r < ct`.
- Echo: per-frame decay `0.5^(1/(fps * half_life))`.
- Ring profile: `exp(-(d/s)^2)` with s = 0.35w on the sharp leading side and 2.2w in the soft wake. Refraction: derivative of a Gaussian, pushing outwards ahead of the ring and pulling inwards behind.

## Glow

Real lens and eye scatter has a sharp core and a very long tail. Sum Gaussians with sigma doubling (0.4% of frame height upwards, six levels, weights falling by 0.75 and normalised to 1). Normalised weights keep the source's total light, so `strength` is the only gain. No threshold is needed for HDR material; a threshold is a stylistic choice and should have a soft knee.
