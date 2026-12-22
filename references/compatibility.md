# Compatibility

Statuses: **Tested** (run for this skill), **Documented, not tested**, **Conceptual**.

| Item | Version | Status |
|---|---|---|
| Python scripts | Python 3.13.14, NumPy 2.5.5, OpenCV 5.1.0 (headless), Pillow 13.0.0, Windows 11 | Tested |
| Same scripts on Python 3.10-3.12, OpenCV 4.x, Linux, macOS | - | Documented, not tested |
| Three.js examples | three 0.188.0 (r188), playwright-core 1.66.1, Node.js 26.15.1, Chrome 159 headless, SwiftShader | Tested |
| Same on a hardware GPU (`--gpu`), Edge, other browsers, mobile | - | Documented, not tested |
| Real-time playback and frame rate in a browser | - | Conceptual |
| EXR output read by FFmpeg | FFmpeg n9.1-55-g7b14643730 | Tested (values identical) |
| EXR output in Nuke, Resolve, After Effects, Blender | - | Documented, not tested (file layout follows the OpenEXR specification) |
| PNG passes in an editing application | - | Documented, not tested |
| Seamless streak loop | as the Python scripts | Tested |
| Noise loops, footage tracking, light wrap advice | - | Conceptual |

## OpenCV and EXR

The OpenCV 5.1.0 headless wheel used here had no EXR writer (`could not find a writer`), even with `OPENCV_IO_ENABLE_OPENEXR=1`. The skill therefore writes float32 scanline EXR itself, with lossless ZIPS compression (one row per block). `read_exr` reads only those files, so plates in other EXR flavours must be converted to PNG first.

## FFmpeg alpha behaviour (tested build only)

Input: a 2x2 PNG, pure red at alpha 128/255. Correct results are 128 over black and (255,127,127) over white.

| Graph | Over black | Over white |
|---|---|---|
| `overlay=alpha=straight` with `format=rgb`, `gbrp` or `auto` | 128 | 255,127,127 |
| `overlay=alpha=straight:format=yuv444` | 129 | 255,125,126 |
| `premultiply=inplace=1,setparams=alpha_mode=premultiplied` then `overlay=alpha=premultiplied:format=rgb` | 128 | 255,127,127 |
| the same with `format=gbrp` or `auto` | 112 | 239,111,111 |
| the same with `format=yuv444` | 118 | 244,117,115 |

So: deliver straight alpha to FFmpeg. If the source is premultiplied, use `format=rgb` and check a test patch on your build. PNG input is tagged straight, so `alpha=premultiplied` alone triggers an automatic conversion. ProRes 4444 written with `-pix_fmt yuva444p10le` probes as `yuva444p12le` with this build.

`overlay` blends the encoded values it is given. It is not a linear-light composite; render the composite in this skill (or a linear compositor) when edges and light must be exact.

## Three.js r188

- `AdditiveBlending`: with `premultipliedAlpha: true` the blend is `ONE, ONE`; without it colour is multiplied by source alpha, so alpha 0 light disappears (measured with `capture.mjs --probe`).
- A canvas PNG of alpha 0 light is `0,0,0,0` (measured).
- Headless WebGL needs `--use-gl=angle --use-angle=swiftshader-webgl --enable-unsafe-swiftshader`; automatic software fallback is deprecated in Chromium.
