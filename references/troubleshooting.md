# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Dark halo after import | premultiplied treated as straight (double multiply) | interpret as premultiplied, or export `straight/` |
| Light fringe, or coloured rectangle | straight treated as premultiplied | set the importer to straight |
| `check` says "looks premultiplied" on valid art | very dark element, colour really is below alpha | inspect over white |
| Glow missing in PNG | alpha 0 light | `--alpha-mode emissive`, or the `add/` pass |
| Glow too weak over a bright plate | emissive PNG composited with `over` (0.8 plate here: 0.9 instead of 1.3 linear) | use the add pass |
| Dissolve stalls then pops | unequalised threshold | use `dissolve.py`, or ship quantiles to the shader |
| Matte has pinholes | noise scale or octaves too high | lower `--scale`, 3 octaves |
| Burn light in blotches (GPU version) | band from average slope on flat noise | narrower edge, or a jump-flood distance field |
| Ring shows as dotted or doubled | travel per frame exceeds width | keep `--shutter 180`, widen the ring |
| Seam in a ring or swirl | `atan2` used as a noise coordinate | sample on the unit circle |
| `check` says "ambiguous" | mid-tone art, or colour premultiplied in linear light and then encoded | view over white: a dark edge means premultiplied |
| Recipe shows a canister instead of the artwork | no `image` param on the element or dissolve layer | set `image`, `image_height`, `image_centre` |
| Artwork pops in size when the reveal ends | dissolve and hold layers differ | same `image`, `image_height`, `image_centre` on both |
| Reveal builds from the wrong side | `angle` is the direction of removal | add 180 degrees |
| Streaks clump into lines | velocity is not a curl, or drift dominates | curl of a potential; reduce drift |
| Streaks cross the obstacle (your own port) | uniform drift added after the ramp | bend the drift with the cylinder stream function |
| Visible grid or diagonal bias | cubic fade, or value noise | quintic gradient noise, more than one octave |
| CPU and GPU patterns differ | y axis flipped or `sin` hash | y-down pixels, pcg3d |
| Three.js frames all black | alpha 0 light viewed as straight PNG | read the float target; flatten over black |
| `page did not start` in capture | shader compile error, or no `npm install` | read the message; `npm install` in `examples/intermediate` |
| Chrome not found | `channel: chrome` missing | `--channel msedge`, or install Chrome |
| `OpenCV is required` | wrong interpreter | install `opencv-python-headless` in that environment |
| Banding in dim glow | 8-bit intermediate or delivery | EXR until delivery, `--bits 16`, 10-bit codec or dither |
