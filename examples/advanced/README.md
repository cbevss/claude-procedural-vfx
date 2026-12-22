# Advanced: a product arrival with passes

A fictional canister forms out of an air stream (curl-noise streaks parting around it), a linear dissolve builds it from the top down, and a shockwave lands as it completes. Eight layers from `templates/product-reveal.recipe.json`. To use your own artwork, add `"image": "product.png"` to the `params` of `product` and `product_hold` and give the plate an `image`.

From the repository root (bash):

```bash
python scripts/render_recipe.py templates/product-reveal.recipe.json --out out/shot --passes --format exr
python examples/advanced/recombine.py out/shot
python scripts/export_passes.py export --input out/shot/beauty --out out/handoff --alpha-mode coverage
ffmpeg -framerate 24 -i out/handoff/straight/frame_%04d.png -c:v libx264 -crf 18 -pix_fmt yuv420p out/shot.mp4
```

Expected: `out/shot/beauty`, one folder per layer under `out/shot/passes`, the wave's vectors in `out/shot/displacement/wave` and `manifest.json`, about 460 MB in all. `recombine.py` prints `{"frames": 48, "max_abs_error": 0.0, "match": true}`. The plate is opaque, so the straight PNGs are opaque and encode directly.

For a transparent element over footage, keep the alpha and overlay it:

```bash
ffmpeg -i footage.mp4 -framerate 24 -i element/frame_%04d.png -filter_complex "[0][1]overlay=alpha=straight:format=rgb,format=yuv420p" -c:v libx264 -crf 18 composite.mp4
```

That overlay works on encoded values; see `references/compatibility.md`.

Status: recipe, passes, rebuild, export and the H.264 encode: Tested (FFmpeg n9.1). The footage overlay command: tested with `examples/basic` frames over an FFmpeg test pattern, not on camera footage.
