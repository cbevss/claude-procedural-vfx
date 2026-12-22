# Sources

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Perlin, Improving Noise | https://mrl.cs.nyu.edu/~perlin/paper445.pdf | SIGGRAPH 2002 | quintic fade and its derivatives | 2026-12-22 |
| Jarzynski and Olano, Hash Functions for GPU Rendering | https://www.jcgt.org/published/0009/03/02/paper.pdf | JCGT 9(3), 2020 | pcg3d listing and recommendation | 2026-12-22 |
| Bridson, Hourihan and Nordenstam, Curl-Noise for Procedural Fluid Flow | https://www.cs.ubc.ca/~rbridson/docs/bridson-siggraph2007-curlnoise.pdf | SIGGRAPH 2007 | 2D curl, boundary ramp | 2026-12-22 |
| Quilez, 2D distance functions | https://iquilezles.org/articles/distfunctions2d/ | web article | SDF formulas | 2026-12-22 |
| Quilez, smooth minimum | https://iquilezles.org/articles/smin/ | web article | normalised quadratic smin | 2026-12-22 |
| W3C Compositing and Blending Level 1 | https://www.w3.org/TR/compositing-1/ | W3C TR | over, plus-lighter, screen, multiply | 2026-12-22 |
| W3C CSS Color 4, sample conversion code | https://www.w3.org/TR/css-color-4/#color-conversion-code | W3C TR | sRGB transfer functions | 2026-12-22 |
| W3C PNG Specification (Third Edition) | https://www.w3.org/TR/png-3/ | W3C TR | PNG alpha is not premultiplied | 2026-12-22 |
| OpenEXR Technical Introduction | https://openexr.com/en/latest/TechnicalIntroduction.html | latest | premultiplied convention, alpha 0 light | 2026-12-22 |
| OpenEXR File Layout | https://openexr.com/en/latest/OpenEXRFileLayout.html | latest | EXR writer: header, ZIPS value, block table (byte pre-filter confirmed by FFmpeg decoding, not described there) | 2026-12-22 |
| OpenCV imgproc header documentation | https://raw.githubusercontent.com/opencv/opencv/5.x/modules/imgproc/include/opencv2/imgproc.hpp | 5.x branch | distanceTransform, remap direction | 2026-12-22 |
| GLSL ES 3.00 specification | https://registry.khronos.org/OpenGL/specs/es/3.0/GLSL_ES_Specification_3.00.pdf | 3.00 | unsigned overflow wraps | 2026-12-22 |
| Three.js WebGLRenderer | https://threejs.org/docs/pages/WebGLRenderer.html | current docs (r188) | alpha options, float read-back | 2026-12-22 |
| Three.js WebGLState source | https://raw.githubusercontent.com/mrdoob/three.js/r188/src/renderers/webgl/WebGLState.js | r188 | AdditiveBlending functions | 2026-12-22 |
| Three.js UnrealBloomPass | https://threejs.org/docs/pages/UnrealBloomPass.html | current docs (r188) | tone mapping requirement (alpha behaviour read from the r188 package source) | 2026-12-22 |
| Three.js OutputPass | https://threejs.org/docs/pages/OutputPass.html | current docs (r188) | where colour conversion belongs | 2026-12-22 |
| Chromium, SwiftShader | https://chromium.googlesource.com/chromium/src/+/main/docs/gpu/swiftshader.md | main | headless WebGL flags | 2026-12-22 |
| FFmpeg filters documentation | https://ffmpeg.org/ffmpeg-filters.html | current (9.x) | overlay alpha option, premultiply | 2026-12-22 |
| WCAG 2.2 Understanding 2.3.1 | https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html | WCAG 2.2 | flash thresholds | 2026-12-22 |
| Taylor-von Neumann-Sedov blast wave | https://en.wikipedia.org/wiki/Taylor%E2%80%93von_Neumann%E2%80%93Sedov_blast_wave | web article | radius against time | 2026-12-22 |
| Potential flow around a circular cylinder | https://en.wikipedia.org/wiki/Potential_flow_around_a_circular_cylinder | web article | drift around an obstacle | 2026-12-22 |
| Christensen, Physically Based Bloom | https://learnopengl.com/Guest-Articles/2022/Phys.-Based-Bloom | 2022 | mip-chain bloom, no threshold | 2026-12-22 |
