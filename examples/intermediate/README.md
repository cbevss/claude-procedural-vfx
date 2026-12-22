# Intermediate: the same effects in Three.js, verified headlessly

Demonstrates web versions of dissolve, shockwave (with displacement), flow streaks and the glow stack that share their noise with the NumPy generators, rendered without a window and compared numerically.

| File | Role |
|---|---|
| `noise.mjs` | pcg3d gradient noise in JavaScript and GLSL |
| `effects.mjs` | `Dissolve`, `Shockwave`, `FlowStreaks`, `GlowStack`, premultiplied blend states |
| `page.mjs` | scene set-up, float read-back, the two alpha probes |
| `capture.mjs` | headless browser driver; no web server |
| `compare.py` | GPU against NumPy |

Run from this folder (needs Node.js 22 or newer and an installed Chrome):

```bash
npm install
node capture.mjs --effect dissolve --frames 24
node capture.mjs --effect shockwave --frames 24
node capture.mjs --effect flow --frames 24
node capture.mjs --effect glow --frames 24
python compare.py
node capture.mjs --probe
python ../../scripts/make_preview.py sheet out/sheet.png dissolve=out/dissolve shockwave=out/shockwave flow=out/flow glow=out/glow
```

Expected: raw `.f32` frames (RGBA float32, linear, premultiplied, rows top to bottom) in `out/`. `compare.py` reported, on the machine used: dissolve mean absolute error 0.000102 with at worst 0.0013% of matte pixels differing; shockwave 0.0 at six decimals. `--probe` shows that additive alpha 0 light is zero without `premultipliedAlpha: true`, and that a canvas PNG of it is empty.

The GPU burn band is an approximation of the CPU distance-transform band. Streak paths agree with NumPy to within 0.00001 frame heights (`tests/test_pipeline.py`); the drawn lines differ slightly because one side uses OpenCV lines and the other quads. The web streaks have no obstacle option. `--effect displacement` writes the refraction field (red = dx, green = dy, pixels).

Status: Tested (three 0.188.0, playwright-core 1.66.1, Node.js 26.15.1, Chrome 159, SwiftShader). Hardware GPU: documented, not tested.
