// The same noise three times: scripts/vfx_core.py, this file, and NOISE_GLSL below.
// All use the pcg3d integer hash, so a seed means the same field everywhere.

const S = 0.7071067811865476;
export const GRADIENTS = [[1, 0], [-1, 0], [0, 1], [0, -1], [S, S], [-S, S], [S, -S], [-S, -S]];
export const NOISE_PEAK = S;

export function pcg3d(x, y, z) {
  x = (Math.imul(x, 1664525) + 1013904223) | 0;
  y = (Math.imul(y, 1664525) + 1013904223) | 0;
  z = (Math.imul(z, 1664525) + 1013904223) | 0;
  x = (x + Math.imul(y, z)) | 0;
  y = (y + Math.imul(z, x)) | 0;
  z = (z + Math.imul(x, y)) | 0;
  x ^= x >>> 16;
  y ^= y >>> 16;
  z ^= z >>> 16;
  return (x + Math.imul(y, z)) >>> 0;
}

export function noise2(x, y, seed = 0) {
  const ix = Math.floor(x), iy = Math.floor(y);
  const fx = x - ix, fy = y - iy;
  const corner = (dx, dy) => {
    const g = GRADIENTS[pcg3d(ix + dx, iy + dy, seed) >>> 29];
    return g[0] * (fx - dx) + g[1] * (fy - dy);
  };
  const fade = (t) => t * t * t * (t * (t * 6 - 15) + 10);
  const u = fade(fx), v = fade(fy);
  const top = corner(0, 0) * (1 - u) + corner(1, 0) * u;
  const bottom = corner(0, 1) * (1 - u) + corner(1, 1) * u;
  return top * (1 - v) + bottom * v;
}

export function fbm(x, y, seed = 0, octaves = 4) {
  let total = 0, amplitude = 1, frequency = 1, norm = 0;
  for (let i = 0; i < octaves; i++) {
    total += amplitude * noise2(x * frequency, y * frequency, seed + i);
    norm += amplitude;
    amplitude *= 0.5;
    frequency *= 2;
  }
  return total / norm;
}

export const NOISE_GLSL = /* glsl */ `
precision highp float;
precision highp int;

uint pcg3d(uvec3 v) {
  v = v * 1664525u + 1013904223u;
  v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
  v ^= v >> 16u;
  v.x += v.y * v.z;
  return v.x;
}

vec2 gradientAt(ivec2 cell, int seed) {
  const float S = 0.7071067811865476;
  const vec2 G[8] = vec2[8](vec2(1, 0), vec2(-1, 0), vec2(0, 1), vec2(0, -1),
                            vec2(S, S), vec2(-S, S), vec2(S, -S), vec2(-S, -S));
  return G[int(pcg3d(uvec3(uvec2(cell), uint(seed))) >> 29u)];
}

float noise2(vec2 p, int seed) {
  vec2 i = floor(p), f = p - i;
  ivec2 c = ivec2(i);
  vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  float a = dot(gradientAt(c, seed), f);
  float b = dot(gradientAt(c + ivec2(1, 0), seed), f - vec2(1, 0));
  float d = dot(gradientAt(c + ivec2(0, 1), seed), f - vec2(0, 1));
  float e = dot(gradientAt(c + ivec2(1, 1), seed), f - vec2(1, 1));
  return mix(mix(a, b, u.x), mix(d, e, u.x), u.y);
}

float fbm(vec2 p, int seed, int octaves) {
  float total = 0.0, amplitude = 1.0, frequency = 1.0, norm = 0.0;
  for (int i = 0; i < octaves; i++) {
    total += amplitude * noise2(p * frequency, seed + i);
    norm += amplitude;
    amplitude *= 0.5;
    frequency *= 2.0;
  }
  return total / norm;
}
`;
