---
name: procedural-vfx
description: "Builds procedural effects in NumPy and Three.js: noise and flow fields, SDF masks, dissolves, reveals, trails, shockwaves, ripples, glow and bloom, layered recipes and alpha-safe passes. Use for an effect without stock footage, or for dark fringes, lost glow, banding, seams or a mushy burn edge. Not for particles (particle-simulation), smoke (volumetric-effects), lightning (electrical-energy-effects) or raymarching (advanced-glsl-shaders)."
license: MIT
compatibility: "Python 3.10+ with NumPy and opencv-python-headless (tested 3.13.14, 2.5.5, 5.1.0); Pillow for previews. Three.js examples need Node.js 22+, three 0.188.0, playwright-core and an installed Chrome."
metadata:
  author: cbevs
  version: "1.0.0"
  collection: cinematic-production-skills
  category: vfx
---

# Procedural VFX

Build effects from noise, distance fields and masks so that they are seeded, repeatable, editable per parameter and delivered as passes a compositor can use. Core principle: an effect is **data in linear light with a stated alpha convention**; the look is decided last, the plumbing first.

## Settle first

Look in the project before asking: frame size and rate, delivery aspect ratios, the compositor (NLE, After Effects style, Blender, FFmpeg, browser), existing palette, and whether the runtime is offline (image sequences) or live (WebGL). Then ask only what is still open:

1. What must the viewer notice, and on which frame does it land?
2. Who composites it: in linear or display space, straight or premultiplied alpha, which passes?
3. Offline frames or real time in a browser?

`templates/effect-brief.md` holds the full brief.

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| Element burns away or forms | noise threshold rank-equalised over the element | sweeping the threshold linearly: 10% progress removed 2% of the area here |
| Wipe that follows the shape | SDF field mixed with 0.2-0.45 noise | pure noise when direction matters |
| Impact, launch, logo landing | shockwave ring plus displacement of what is below | a scaled ring sprite (width scales too) |
| Tap, sound, water-like response | ripple: damped sine behind a wavefront | concentric circles with constant amplitude |
| Sense of air or energy flow | curl-noise streaks (a few hundred) | random velocity noise: it makes sinks |
| Motion history | echo with a half-life in seconds | a fixed per-frame fade (changes with fps) |
| Light that feels bright | multi-radius glow in linear HDR | one Gaussian on the 8-bit image |
| Thousands of physical bits | the particle-simulation skill | stretching the streak script |

## Workflow

1. **Brief.** One sentence of intent, the hit frame, the compositor. Exit: written down.
2. **Block the timing** with a single white mask layer. Exit: the hit reads with no colour or glow.
3. **Field.** Choose noise, ramp or SDF; set scale in cells per frame height. Exit: a still of the field has no seams, tiling or visible lattice.
4. **Matte and motion.** Exit: progress 0 and 1 are exactly clean; matte changes are intentional on every frame (step through them).
5. **Light.** Emission above 1.0 where it should bloom, then glow. Exit: highlights roll off, hue survives.
6. **Layer** in a recipe: copy `templates/product-reveal.recipe.json`, point `image` in the plate, element and dissolve layers at the real artwork or footage frames (without it they draw a demo canister), and take parameters from the table in `references/workflows.md`. Order: plate, atmosphere, its glow, refracting waves, subject, subject glow. Exit: `render_recipe.py --check-only` passes and the subject is the brightest thing that should be.
7. **Export** passes and audit alpha. Exit: passes rebuild the beauty; test over black, white and mid grey.
8. **QC** against `references/quality-control.md`, including flashes.

## Rules and reasons

- **Composite in linear light, premultiplied.** Filtering straight alpha drags hidden colour into edges; adding light in sRGB shifts hue and clips early.
- **Say the convention in every handoff.** PNG is straight alpha by specification; OpenEXR is premultiplied by convention.
- **Light is colour with alpha 0.** Premultiplied `over` then adds it. Straight PNG cannot store it: ship an add pass, or fold it into alpha (exact over black only).
- **Seed everything and derive per-layer seeds.** Adding or re-rendering one layer must not move another; recipes seed each layer from its `id`, so renaming a layer changes its noise.
- **Keep HDR between steps.** Chain scripts through EXR; a PNG intermediate clips emission before the glow sees it.
- **Lengths as fractions of frame height, times in seconds.** Presets then survive 720p to 4K and 24 to 60 fps.
- **Never sample noise with an angle** (`noise(atan2(...))` has a seam). Sample on the unit circle: `noise(cos*k, sin*k)`.
- **Equalise before thresholding.** Gradient noise is peaked near zero.
- **Anti-alias from the field's own slope** (`fwidth`, or `np.gradient`); take constant-width bands from a distance transform.
- **Thin and fast needs motion blur.** A ring that moves more than its width per frame strobes; integrate sub-frames over a 180 degree shutter.
- **Curl of a potential, not random vectors.** Divergence is zero, so nothing piles up. Ramp the potential to zero at obstacles to flow around them.
- **One hero effect per beat.** Secondary layers stay under 60% of its peak brightness.

## Three.js traps (r188; the first two measured here)

- Light with alpha 0 drawn with `AdditiveBlending` needs `premultipliedAlpha: true` on the material; without it the result is zero.
- `canvas.toDataURL()` of that light returns transparent black. Render to a float target and `readRenderTargetPixels`.
- A `ShaderMaterial` converts nothing unless it includes `<colorspace_fragment>`, and render targets stay linear; convert once, at the end.
- `UnrealBloomPass` requires renderer tone mapping and writes alpha as the brightest bloom channel.

## Failure, cause, fix

| Symptom | Cause | Fix |
|---|---|---|
| Dark fringe around the element | premultiplied data read as straight | unpremultiply before PNG, or declare premultiplied |
| Bright fringe or boxes | straight read as premultiplied | premultiply on import |
| Glow gone after export | alpha 0 light in a straight file | add pass, or `--alpha-mode emissive` |
| Dissolve does nothing, then vanishes | unequalised threshold | rank-equalise over coverage |
| Burn edge wide in some places | width from field value or slope | distance transform of the removed region |
| Line through a ring at 9 o'clock | noise of `atan2` | noise on the circle |
| Banding in glow | 8-bit intermediates | EXR between steps, `--bits 16` PNG, 10-bit at delivery |
| Reveal builds from the wrong side | `--angle` is the direction of removal | add 180 with `--reveal` |
| Effect differs at 4K | pixel-unit parameters | fractions of height |

Longer list: `references/troubleshooting.md`.

## Acceptance criteria

- Same seed and settings give identical bytes on the same machine.
- Dissolve: remaining coverage within 4 points of `1 - progress`; frames 0 and last exact.
- Ring radius on frame n matches the law; no frame-to-frame gap larger than the ring width without blur.
- Passes recombined in the stated blend modes differ from the beauty by under 1e-5 (EXR).
- `export_passes.py check` on a soft-edged straight PNG exits 0 and does not say "ambiguous"; no fringe over black, white and grey.
- No more than three flashes in any one second (WCAG 2.3.1), or the flashing area is below threshold.
- Stills at the hit frame read with the sound off and at phone size.

## Scripts

All take `--help`; frame scripts take `--width --height --frames --fps --seed --out --format png|exr --bits 8|16`. An input image or plate sets the frame size.

```bash
python "${CLAUDE_SKILL_DIR}/scripts/dissolve.py" --input logo.png --field linear --angle 180 --reveal --out out/reveal   # left to right
python "${CLAUDE_SKILL_DIR}/scripts/shockwave.py" --mode blast --plate plate.png --start-frame 36 --frames 72 --out out/hit
python "${CLAUDE_SKILL_DIR}/scripts/flow_streaks.py" --obstacle 0.889 0.5 0.22 --format exr --out out/flow
python "${CLAUDE_SKILL_DIR}/scripts/glow_stack.py" --input out/flow --threshold 0.6 --out out/glow
python "${CLAUDE_SKILL_DIR}/scripts/echo.py" --input out/hit --half-life 0.08 --out out/echo
python "${CLAUDE_SKILL_DIR}/scripts/render_recipe.py" recipe.json --passes --format exr --out out/shot
python "${CLAUDE_SKILL_DIR}/scripts/export_passes.py" export --input out/shot/beauty --out out/handoff
python "${CLAUDE_SKILL_DIR}/scripts/export_passes.py" check out/handoff/straight/frame_0000.png
python "${CLAUDE_SKILL_DIR}/scripts/make_preview.py" animate out/shot/beauty preview.webp --width 480
```

`scripts/vfx_core.py` is the library behind them (noise, SDF, blend modes, bloom, PNG and EXR I/O).

## Read when

| File | Open it when |
|---|---|
| `references/fundamentals.md` | choosing formulas: noise, fields, alpha, blend maths, wave laws |
| `references/workflows.md` | writing a recipe (parameter table), or building a dissolve, shockwave, streak layer, glow or full shot step by step |
| `references/advanced-techniques.md` | GPU ports, parity, constant-width edges, loops, resolution and aspect changes |
| `references/compatibility.md` | versions, FFmpeg alpha behaviour, what was not tested |
| `references/troubleshooting.md` | something looks wrong |
| `references/quality-control.md` | before handing off |
| `references/sources.md` | checking a claim |
| `examples/basic/README.md` | first dissolve |
| `examples/intermediate/README.md` | the Three.js versions and headless capture |
| `examples/advanced/README.md` | layered shot with passes and FFmpeg delivery |
| `templates/effect-recipe.schema.json` | writing a recipe |
| `templates/impact-ripple.recipe.json` | a ripple shot preset |

## Related skills

If a neighbour is not installed, state the boundary, do the basic version and carry on.

- **particle-simulation**: emitters, forces, collisions, dust, sparks, confetti.
- **volumetric-effects**: fog, smoke, light shafts.
- **electrical-energy-effects**: lightning, arcs, beams.
- **advanced-glsl-shaders**: raymarching, feedback buffers, jump-flood distance fields.
- **video-compositing**: mattes, keys, Cryptomatte, light wrap, final composite.
