<p align="center">
  <img src="assets/banner.svg" alt="Procedural VFX: Build effects from noise, fields and masks instead of stock footage" width="100%">
</p>

# Procedural VFX

> With this skill, Claude can build dissolves, shockwaves, flow streaks, glows and trails in NumPy or Three.js, layer them from a recipe, and hand them to a compositor with the alpha convention stated and tested.

[![Validate](https://github.com/cbevss/claude-procedural-vfx/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-procedural-vfx/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-procedural-vfx?sort=semver)](https://github.com/cbevss/claude-procedural-vfx/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

Effects made from noise, distance fields and masks can be seeded, re-rendered at any size and adjusted one number at a time, which stock footage cannot. The skill covers how to choose and layer them, and the parts that usually go wrong: linear light, premultiplied alpha, light that vanishes on export, seams, strobing and uneven burn edges.

<p align="center">
  <img src="assets/previews/product-reveal.webp" alt="A fictional canister forms from streaks of light and lands with a shockwave" width="480">
</p>

*Every second frame of a 48-frame shot, rendered by `scripts/render_recipe.py` from `templates/product-reveal.recipe.json` and encoded by `scripts/make_preview.py` (Python 3.13.14, NumPy 2.5.5, OpenCV 5.1.0).*

## What it does

- Renders dissolves and reveals (noise, linear, radial or shape-following), where progress equals the share of visible area removed.
- Renders blast rings and ripples with a matching refraction displacement pass.
- Renders divergence-free streaks that can flow around an obstacle, multi-radius glow in linear light, and echo trails with a half-life.
- Layers them with your own artwork and plate (still or footage frames) from a JSON recipe with `over`, `add`, `screen` and `multiply`, and exports premultiplied EXR, straight PNG, matte, add and displacement passes.
- Provides Three.js versions of the four main effects whose noise matches the NumPy versions, plus a headless capture and comparison.

## Use cases

- A product that assembles or burns away in a launch film, with no plate footage.
- An impact accent on a logo or call to action, delivered as an add layer for an editor.
- Ambient streaks behind a hero object in 16:9 and 9:16 from one recipe.
- A web hero effect that must match an approved offline render.
- Finding why an exported glow disappeared or an element has a dark fringe.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-procedural-vfx --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-procedural-vfx --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-procedural-vfx.git ~/.claude/skills/procedural-vfx
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-procedural-vfx.git "$HOME\.claude\skills\procedural-vfx"`. For a single project, clone into `.claude/skills/procedural-vfx` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/procedural-vfx`.

To update: `npx skills update procedural-vfx --global`. To remove: `npx skills remove procedural-vfx --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request matches its description, or you can call it: `/procedural-vfx add an impact ripple when the card lands`.

```text
Make the logo burn away from left to right over 1 second at 30 fps, and give me a PNG sequence my editor can overlay.
My glow disappears when I export PNGs from a Three.js canvas. Why, and fix it.
Add a shockwave on frame 36 that refracts the background plate, with the displacement as a separate pass.
Behind the bottle, light streaks that flow around it and lead the eye to the label. Seeded and looping.
Port this dissolve to a GLSL material so the web version matches the render we approved.
There is a hard line at 9 o'clock in my expanding ring. Find the cause.
Give me premultiplied EXR passes for the compositor and tell them the blend order.
```

## Example output

<p align="center">
  <img src="assets/previews/effects-sheet.png" alt="Contact sheet of dissolve, radial dissolve, shockwave, ripple, echo, flow streaks and glow" width="760">
</p>

*Rows rendered by `dissolve.py`, `shockwave.py`, `echo.py`, `flow_streaks.py` and `glow_stack.py`, assembled by `make_preview.py` (NumPy 2.5.5, OpenCV 5.1.0). The numbers are frame indices.*

<p align="center">
  <img src="assets/previews/threejs-sheet.png" alt="Contact sheet of the Three.js dissolve, shockwave, flow streaks and glow" width="760">
</p>

*The Three.js versions, captured by `examples/intermediate/capture.mjs` (three r188, Chrome 159 headless, SwiftShader). Against NumPy: dissolve mean absolute error 0.000102, shockwave 0.0 at six decimals, streak paths within 0.00001 frame heights.*

<p align="center">
  <img src="assets/previews/passes-sheet.png" alt="Beauty and four layer passes from the product shot" width="760">
</p>

*Beauty and four of the passes from `render_recipe.py --passes`. Rendered as EXR, all layers recombine to the beauty with zero difference (`examples/advanced/recombine.py`).*

<p align="center">
  <img src="assets/previews/shockwave.webp" alt="Expanding shockwave ring" width="360">
  <img src="assets/previews/flow-streaks.webp" alt="Curl-noise streaks flowing around a circle" width="360">
</p>

*`shockwave.py` defaults, and `flow_streaks.py --obstacle 0.889 0.5 0.22` (every second frame).*

## Compatibility

| Item | Version | Status |
|---|---|---|
| Python generators, recipes, export | Python 3.13.14, NumPy 2.5.5, OpenCV 5.1.0, Windows 11 | Tested |
| Three.js examples | three 0.188.0, Node.js 26.15.1, Chrome 159 headless, SwiftShader | Tested |
| EXR read by FFmpeg, straight-alpha overlay | FFmpeg n9.1 | Tested |
| Other operating systems, older Python or OpenCV, hardware GPUs | - | Documented, not tested |
| Import into editing or compositing applications | - | Documented, not tested |
| Noise-loop, footage tracking and light-wrap advice | - | Conceptual |

Details, including FFmpeg's premultiplied overlay behaviour, are in [references/compatibility.md](references/compatibility.md).

## Requirements

To use the guidance: Claude Code only.

To run the scripts:

- Python 3.10 or newer, `numpy`, `opencv-python-headless`; `pillow` for previews.
- For the Three.js examples: Node.js 22 or newer, `npm install` in `examples/intermediate` (three 0.188.0, playwright-core 1.66.1) and an installed Chrome.
- FFmpeg only for encoding and overlay commands.

## Repository structure

```text
SKILL.md                     the working manual Claude reads
references/                  fundamentals, workflows, advanced, compatibility,
                             troubleshooting, quality control, sources
scripts/
  vfx_core.py                noise, SDF, blend modes, bloom, PNG and EXR
  dissolve.py                dissolve and reveal
  shockwave.py               blast ring and ripple with displacement
  flow_streaks.py            curl-noise streaks
  glow_stack.py              multi-radius glow
  echo.py                    trails over a sequence
  render_recipe.py           layered renderer and recipe validation
  export_passes.py           compositing passes and alpha audit
  make_preview.py            animated previews and contact sheets
  validate.py                repository checks
templates/                   recipe schema, two recipes, effect brief
examples/                    basic, intermediate (Three.js), advanced
tests/                       pytest suite
assets/previews/             output of the scripts above
```

## Testing and validation

The tests cover the hash against a plain-integer transcription, noise range and seeding, SDF, colour and blend known answers, bloom energy and resolution independence, PNG and EXR round trips, each effect's behaviour (area removed, ring radius, divergence, obstacle avoidance, streak looping, echo half-life), recipe errors, supplied images, pass recombination with one and two shockwaves, `--help` for every script, JavaScript and NumPy noise agreement, FFmpeg reading the EXR and overlaying straight alpha, a Three.js capture compared with NumPy, and Three.js streak paths against NumPy.

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

Local result: 78 passed, 0 failed, 0 skipped (Python 3.13.14, FFmpeg n9.1, Node.js 26.15.1, `npm install` done). CI runs the validator and tests on Ubuntu; FFmpeg tests skip if it is absent, and the two Three.js tests skip without `node_modules`. Not tested: playback performance, hardware GPUs, other operating systems and third-party compositing applications.

## Troubleshooting

| Problem | Fix |
|---|---|
| Recipe draws a canister, not my product | set `image` on the element and dissolve layers |
| Glow missing in exported PNG | light has alpha 0: use `--alpha-mode emissive` or the add pass |
| Dark or light fringe | the importer's straight or premultiplied setting is wrong |
| `page did not start` | run `npm install` in `examples/intermediate`; read the shader error printed with it |
| Chrome not found by `capture.mjs` | `--channel msedge`, or install Chrome |
| `OpenCV is required` | install `opencv-python-headless` for the interpreter you are running |

More in [references/troubleshooting.md](references/troubleshooting.md).

## FAQ

**Why not stock elements?** Use them when they are better. Procedural wins when the effect must follow a shape, match a palette, hit a frame or exist at several aspect ratios.

**Is this a particle system?** No. The streaks are a few hundred advected tracers with no emitters or collisions.

**Why write EXR by hand?** The OpenCV wheel used here could not write it. The writer covers float32 RGBA with lossless ZIPS compression; the reader reads only those files.

**Can I get video instead of frames?** Encode the sequence with FFmpeg; see `examples/advanced/README.md`.

**Does the web version look identical?** The noise and ring maths match. The dissolve's burn band and the glow filter are GPU approximations.

## Known limitations

- 2D screen-space effects: no depth, occlusion by scene geometry or camera motion.
- CPU renderers aim at clarity; large sequences take time (at 1080p here, a dissolve frame takes about 0.2 s and a ring frame about 0.1 s).
- Only the streaks loop by construction (frame count a multiple of `life`); looping noise is described, not implemented.
- The streak obstacle is a circle, and exists only in the NumPy version.
- EXR passes of a long or large shot need disk space: the 48-frame 640x360 sample takes about 460 MB.
- Byte-identical repeats are expected only on the same machine and library versions.

## Related skills

- [particle-simulation](https://github.com/cbevss/claude-particle-simulation): emitters, forces, collisions and GPU particles.
- [volumetric-effects](https://github.com/cbevss/claude-volumetric-effects): fog, smoke and light shafts.
- [electrical-energy-effects](https://github.com/cbevss/claude-electrical-energy-effects): lightning, arcs and energy beams.
- [advanced-glsl-shaders](https://github.com/cbevss/claude-advanced-glsl-shaders): raymarching, feedback and advanced shader technique.
- [video-compositing](https://github.com/cbevss/claude-video-compositing): the final composite, mattes, render passes and light wrap.

The whole collection: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

Corrections with primary sources and tested examples are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). No third-party media is bundled; all preview images are generated by the code here. Three.js (MIT) and playwright-core (Apache-2.0) are installed by you from npm and are not included.
