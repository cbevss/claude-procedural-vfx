# Workflows

- [Dissolve or reveal](#dissolve-or-reveal)
- [Shockwave or ripple](#shockwave-or-ripple)
- [Flow streaks](#flow-streaks)
- [Glow and trails](#glow-and-trails)
- [A layered shot](#a-layered-shot)
- [Recipe parameters](#recipe-parameters)
- [Real time in Three.js](#real-time-in-threejs)
- [Handoff](#handoff)

## Dissolve or reveal

1. Get the element as a straight-alpha PNG with 10% padding for the burn light.
2. Pick the field by story: heat or decay `noise`; a direction `linear` (`--angle` is the way the **removal** travels: 0 burns away left to right; with `--reveal` add 180, so 180 builds left to right); energy from a contact point `radial`; the object's own outline `shape` (a dissolve eats from the middle outwards; with `--reveal` the outline appears first).
3. Noise scale 3-8 cells per frame height. Below 3 reads as blobs, above 12 as TV static at phone size.
4. `--noise-amount`: 0.15-0.25 keeps a readable direction, 0.35-0.5 is organic, above 0.6 the direction is lost.
5. Edge width 0.008-0.02 of frame height, glow 1.5-4. Dark, cool materials take a cooler ember (`--edge-colour`).
6. Ease the progress, not the field: hold 2-3 frames at the ends; ease in for destruction, ease out for arrival.
7. Check: frame 0 and the last frame identical to the clean states; the matte half way through still says what the object is (if not, raise scale or lower the noise).

## Shockwave or ripple

1. Choose the hit frame from the edit or the sound. The ring starts **on** it.
2. `--duration` 0.6-1.2 s for an impact; `--max-radius` 0.6-1.0 frame heights so it leaves or fades before it stops.
3. Intensity 1.5-4 linear. A ring covering much of the frame at high intensity is a flash: see the QC file.
4. Refraction 0.01-0.03. It is invisible on a flat plate; it needs texture below. Feed the real plate with `--plate`.
5. In a multi-layer shot, apply displacement to everything behind the wave and nothing in front of it.
6. Ripple: wavelength 0.06-0.12, speed 0.3-0.6 heights per second, decay 0.5-1.2 s.
7. Check: scrub frame by frame; no doubled or dotted ring (motion blur), no seam.

## Flow streaks

1. Count 90-300 for a 16:9 frame. Past that it reads as texture; use the particle-simulation skill for dense dust.
2. Scale 1-2.5 cells per height for calm air, 3-5 for turbulence.
3. Trail 0.3-1.0 s, thickness 0.002-0.006.
4. Point the drift at the subject to lead the eye, and put an obstacle circle around it: noise and drift both part around it. Drift 0.15-0.3 gives a clear direction; at 0 the streaks only swirl.
5. For a seamless loop make the frame count a multiple of `life * fps`: every tracer restarts at its own point each `life` seconds in a static field, so `--life 2 --fps 24 --frames 48` repeats exactly.
6. Composite behind the subject. In front, use under 30% opacity and keep clear of the label.

## Glow and trails

1. Render sources in linear HDR: things that should bloom at 2-8, things that should not below 1.
2. `glow_stack.py --threshold 0` for physical behaviour. In a shot with white product surfaces, glow only the emissive layers (recipe `source`).
3. Strength 0.5-1.0. If the core turns white and the hue is lost, lower source intensity, not the glow.
4. Echo: half-life 0.05-0.15 s reads as motion smear, 0.3 s and above as a deliberate trail. Use `behind` for solid elements, `max` for light lines, `add` only for short events.

## A layered shot

1. Write the recipe: intent, canvas, layers bottom to top. See `../templates/product-reveal.recipe.json`.
2. `render_recipe.py recipe.json --check-only`.
3. Render only the hit frames first: `--frame 27 --frame 33`.
4. Turn layers off one at a time (set `opacity` 0). A layer you cannot miss when removed is removed.
5. Render all frames with `--passes --format exr`; run `examples/advanced/recombine.py`. Passes are full frames: budget disk (the 48-frame 640x360 sample with eight layers takes about 460 MB).

## Recipe parameters

Layer keys: `id`, `type`, `blend`, `opacity`, `start` (first frame), `end` (first frame after it), `params`. Times inside a layer count from its `start`. Image paths are relative to the recipe file.

| Type | `params` (default) |
|---|---|
| `plate` | `image` (a still, or a folder of footage frames in name order; scaled to cover, last frame holds), or gradient `top`, `bottom` |
| `element` | `image` (PNG, straight alpha), `image_height` (0.7 of frame height), `image_centre` ([0.5, 0.5]) |
| `dissolve` | the `element` keys, `field` (noise, linear, radial, shape), `scale` (5), `octaves` (4), `noise_amount` (0.35), `angle` (0), `centre` (radial origin), `edge_width` (0.012), `edge_glow` (2.5), `edge_colour`, `hot_colour`, `reveal` (false) |
| `shockwave` | `mode` (blast, ripple), `centre`, `intensity` (3), `colour`, `refraction` (0.025), `shutter` (180); blast: `max_radius` (0.75), `exponent` (0.4), `duration` (1.2 s), `width` (0.02), `breakup` (0.45); ripple: `wavelength` (0.09), `speed` (0.45), `decay` (0.9 s), and `duration` as its overall fade time |
| `flow_streaks` | `count` (260), `scale` (1.5), `octaves` (2), `speed` (0.4), `drift` ([0.14, -0.02]), `trail` (0.8 s), `life` (2.2 s), `thickness` (0.0045), `intensity` (3), `colour`, `colour_b`, `obstacle` ([x, y, r] in frame heights), `obstacle_band` (0.12) |
| `glow` | `source` (an earlier layer id; omit for everything below), `strength` (0.8), `threshold` (0), `knee` (0.5), `levels` (6), `base_sigma` (0.004), `falloff` (0.75), `tint` |

A dissolve ends with its layer: follow a reveal with an `element` layer that has the same three image keys and starts on the dissolve's `end`. `--check-only` rejects unknown names and values of the wrong kind; missing image files are reported when rendering starts.

## Real time in Three.js

1. Port maths, not images: same hash, same units, same laws (`../examples/intermediate/`).
2. Precompute on the CPU anything global (quantiles, streak paths); shaders cannot equalise a histogram.
3. Use HalfFloat targets for effect buffers, premultiplied blending (`blendState`), and convert to sRGB once at the end.
4. Budget at 1080p and 60 fps: one full-screen noise pass of four octaves is about 33 million lattice gradient lookups per frame (1920 x 1080 x 4 octaves x 4 corners); bake static noise into a texture for phones.
5. Verify headlessly with `capture.mjs`, then `compare.py`. Test on the target GPU: SwiftShader confirms correctness, not speed.

## Handoff

State in the delivery note: resolution, fps, frame range, colour space of each file, alpha convention, blend mode and order per pass, displacement units and direction. For a shot rendered from a recipe, each shockwave has its own vectors in `displacement/<layer id>/`. `export_passes.py export` writes `premult/` (EXR), `straight/` (PNG), `matte/` and `add/`. With `--alpha-mode coverage` use `straight` with `over` and then `add` on top; do not also use `emissive` or the light counts twice.
