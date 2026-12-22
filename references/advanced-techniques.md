# Advanced techniques

## Rank equalisation weighted by coverage

Sort the field values of the pixels the element covers, weight them by alpha, and read thresholds from the cumulative sum (`dissolve.quantiles`). Progress then means visible area removed, for any field, any shape and any noise. Without it, on the demo element (default noise, seed 7), sweeping the threshold evenly from the lowest to the highest field value removed 2% of the area at 10% progress, 14% at 25%, 61% at 50% and 93% at 75%. For the GPU, ship 33 quantiles and interpolate (`dissolve.py --quantiles` prints them).

## Constant-width edges

Three options, in rising quality and cost:

1. Band in field units: `smoothstep(t, t + e, field)`. Width swells wherever the noise is flat. Acceptable only for thin, fast edges.
2. Distance estimate `(field - t) / |grad field|`: right near the contour, wrong away from it, and flat regions smear into patches.
3. Distance transform of the removed region (used by the NumPy version). Exact everywhere. On the GPU this needs a jump-flood pass.

The GLSL port uses option 1.5: a one-pixel anti-alias from `dFdx/dFdy` and a band divided by the **average** slope. It matches the CPU matte on all but 0.0013% of pixels at worst; the ember band differs by design.

## CPU and GPU parity

Parity is what lets a look approved in offline frames ship in a web build. Requirements: integer hash, identical gradient table order, the same pixel-centre convention, fade and octave normalisation, and no `sin`-hash. Verify numerically (`examples/intermediate/compare.py`), not by eye. Expect exact matches for analytic shapes and about 1e-4 mean error where one side uses screen-space derivatives.

## Seamless loops

Translating noise does not loop. Offset the sample point around a circle: `noise(x + R*cos(2*pi*t/T), y + R*sin(2*pi*t/T))`, with R about 0.3-1 cell; a larger R changes faster. For two decorrelated channels use two seeds. That recipe is reasoned, not implemented here. Streaks do loop: the field is static and tracers restart every `life` seconds, so a length that is a multiple of `life` repeats exactly (tested).

## Aspect ratio changes

Because lengths are fractions of height, 9:16 from a 16:9 recipe keeps sizes and crops the sides. Re-aim what depends on width: shockwave `centre` is in width and height fractions, the flow `obstacle` is in frame-height units (centre of frame is x = width/height/2). Re-check that the ring still leaves the narrow frame at the intended time.

## Fitting an effect to footage

- Track one point and drive `centre` from it; effects that float read as overlays.
- Match shutter: 180 degrees at the footage frame rate.
- Match defocus and grain after compositing, not inside the effect.
- Add interactive light: a soft, low copy of the emission multiplied by the plate, then added, ties the effect to surfaces (light wrap is covered by video-compositing).

## Dithering and bit depth

Wide dim glows band in 8 bits because neighbouring sRGB codes are visible in shadows. Keep float until delivery; deliver 10-bit where the codec allows, or 16-bit PNG (`--bits 16`); otherwise add noise of about one code value before quantising. Do not dither a matte.

## Flashes

A shockwave, a reveal pop and a glow bloom can each be a luminance flash. WCAG counts a flash as a pair of opposing changes of 10% or more of maximum relative luminance where the darker state is below 0.80. Three in one second is the limit, unless the flashing area stays within a quarter of any 10 degree visual field. Keep one large bright event per second.
