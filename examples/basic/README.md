# Basic: a radial dissolve

Demonstrates a noise-broken radial burn on the built-in canister, with progress equal to area removed.

Run from the repository root:

```bash
python scripts/dissolve.py --field radial --noise-amount 0.45 --frames 36 --seed 7 --out out/basic
```

Expected: 36 straight-alpha PNGs, 640x360. Frame 0 is the whole canister, frame 35 is empty, a hole opens at the centre and grows with a lit edge of even width. Add `--reveal` to run it as an arrival, or `--input element.png` to use your own matte.

Status: Tested (Python 3.13.14, NumPy 2.5.5, OpenCV 5.1.0).
