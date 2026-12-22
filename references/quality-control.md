# Quality control

## Timing
- [ ] Hit frame matches the cut or sound within 1 frame.
- [ ] First and last frames of each effect are clean (no leftover pixels: maximum alpha 0 where the effect should be absent).
- [ ] No frame-to-frame pop: step through at the hit.
- [ ] Nothing important changes faster than it can be read: a form-changing reveal lasts at least 12 frames at 24 fps.

## Image
- [ ] View at delivery size and at 25% size; the intent still reads.
- [ ] No seams, tiling, lattice bias, stair-stepping (check at 400%).
- [ ] Highlights roll off; no large flat clipped areas (under 2% of pixels at 255 unless intended).
- [ ] Hue of light survives in its brightest part.
- [ ] Subject or product label is never covered by additive light above 30% of white.
- [ ] Banding check on dim gradients after the final encode, not only on the PNGs.

## Alpha and passes
- [ ] Convention, colour space, blend mode and order written in the delivery note.
- [ ] `export_passes.py check` on a frame with soft edges exits 0, verdict "consistent with straight alpha".
- [ ] Viewed over black, white, mid grey: no fringe.
- [ ] EXR passes rebuild the beauty with maximum error under 1e-5 (`recombine.py`).
- [ ] Displacement pass units (pixels), axis directions (x right, y down) and the layers it applies to are stated.

## Repeatability
- [ ] Seed recorded in the recipe; re-render is byte identical on the same machine and versions. (Across CPUs or library versions, compare with a tolerance.)
- [ ] All lengths are relative; a half-resolution render looks the same.

## Safety
- [ ] At most three flashes in any one-second window (WCAG 2.3.1), or flashing area below threshold; red flashes considered separately.
- [ ] For broadcast, run the broadcaster's photosensitivity test; this checklist does not replace it.
