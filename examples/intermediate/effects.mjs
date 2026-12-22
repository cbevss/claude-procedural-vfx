// Three.js versions of the four effects. Every effect renders linear,
// premultiplied RGBA into a render target; nothing here writes display colour.
import * as THREE from 'three';
import { fbm, NOISE_GLSL, NOISE_PEAK, pcg3d } from './noise.mjs';

const VERTEX = /* glsl */ `
void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }
`;

// y-down pixel coordinates, matching the NumPy generators.
const HEADER = /* glsl */ `
uniform vec2 uSize;
out vec4 outColor;
vec2 pixel() { return vec2(gl_FragCoord.x, uSize.y - gl_FragCoord.y); }
`;

/** Premultiplied-safe blending: "over" for coverage, "add" for light. */
export function blendState(mode) {
  return {
    transparent: true,
    blending: THREE.CustomBlending,
    blendSrc: THREE.OneFactor,
    blendDst: mode === 'add' ? THREE.OneFactor : THREE.OneMinusSrcAlphaFactor,
    blendSrcAlpha: THREE.OneFactor,
    blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
  };
}

class FullScreen {
  constructor(fragment, uniforms, extra = {}) {
    this.material = new THREE.ShaderMaterial({
      glslVersion: THREE.GLSL3,
      vertexShader: VERTEX,
      fragmentShader: NOISE_GLSL + HEADER + fragment,
      uniforms,
      depthTest: false,
      depthWrite: false,
      ...extra,
    });
    this.scene = new THREE.Scene();
    const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.material);
    quad.frustumCulled = false;
    this.scene.add(quad);
    this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  }

  render(renderer, target) {
    renderer.setRenderTarget(target);
    renderer.render(this.scene, this.camera);
  }
}

export function makeTarget(width, height, type = THREE.HalfFloatType, samples = 0) {
  return new THREE.WebGLRenderTarget(width, height, { type, samples, depthBuffer: false });
}

// ------------------------------------------------------------------ dissolve

const ELEMENT_GLSL = /* glsl */ `
float roundBox(vec2 p, vec2 centre, vec2 half_, float r) {
  vec2 q = abs(p - centre) - half_ + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}
float cover(float d) { return clamp(0.5 - d, 0.0, 1.0); }
vec3 toLinear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }

// The fictional canister from scripts/dissolve.py.
vec4 element(vec2 p) {
  float h = uSize.y;
  vec2 c = vec2(uSize.x * 0.5, h * 0.52);
  vec2 half_ = vec2(h * 0.19, h * 0.33);
  float body = roundBox(p, c, half_, h * 0.07);
  float lid = roundBox(p, c - vec2(0, half_.y + h * 0.035), vec2(half_.x * 0.62, h * 0.045), h * 0.015);
  float alpha = cover(min(body, lid));
  float u = clamp((p.x - c.x) / half_.x, -1.0, 1.0);
  float shade = 0.25 + 0.75 * sqrt(1.0 - 0.92 * u * u);
  vec3 rgb = shade * toLinear(vec3(47, 111, 143) / 255.0);
  float label = cover(roundBox(p, c + vec2(0, h * 0.02), vec2(half_.x, h * 0.085), 2.0));
  rgb = mix(rgb, vec3(shade * 0.8), label);
  rgb += exp(-pow((u - 0.72) / 0.07, 2.0)) * 0.5;
  return vec4(rgb * alpha, alpha);
}
`;

function elementAlpha(x, y, width, height) {
  const box = (cx, cy, hw, hh, r) => {
    const qx = Math.abs(x - cx) - hw + r, qy = Math.abs(y - cy) - hh + r;
    return Math.min(Math.max(qx, qy), 0) + Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) - r;
  };
  const cx = width / 2, cy = height * 0.52, hw = height * 0.19, hh = height * 0.33;
  const d = Math.min(box(cx, cy, hw, hh, height * 0.07),
    box(cx, cy - hh - height * 0.035, hw * 0.62, height * 0.045, height * 0.015));
  return Math.min(Math.max(0.5 - d, 0), 1);
}

export class Dissolve {
  constructor(width, height, { scale = 5, octaves = 4, seed = 7, edgeWidth = 0.012, edgeGlow = 2.5 } = {}) {
    // Rank-equalise on the CPU with the same noise, so progress means visible area.
    const samples = [];
    let slope = 0;
    const value = (x, y) => fbm(x * scale / height, y * scale / height, seed, octaves) / NOISE_PEAK;
    for (let y = 0.5; y < height; y += 1) {
      for (let x = 0.5; x < width; x += 1) {
        const a = elementAlpha(x, y, width, height);
        if (a > 0.001) {
          const v = value(x, y);
          samples.push([v, a]);
          slope += Math.hypot(value(x + 1, y) - v, value(x, y + 1) - v);
        }
      }
    }
    samples.sort((p, q) => p[0] - q[0]);
    const total = samples.reduce((sum, s) => sum + s[1], 0);
    this.table = [];
    let run = 0, k = 0;
    for (let i = 0; i < 33; i++) {
      const goal = (i / 32) * total;
      while (k < samples.length - 1 && run + samples[k][1] < goal) run += samples[k++][1];
      this.table.push(samples[k][0]);
    }
    this.pass = new FullScreen(ELEMENT_GLSL + /* glsl */ `
      uniform float uThreshold, uScale, uEnvelope, uWidth, uGlow, uSlope, uProgress;
      uniform int uSeed, uOctaves;
      float field(vec2 p) { return fbm(p * uScale, uSeed, uOctaves) / ${NOISE_PEAK.toFixed(16)}; }
      void main() {
        vec2 p = pixel();
        vec4 el = element(p);
        if (uProgress <= 0.0) { outColor = el; return; }
        if (uProgress >= 1.0) { outColor = vec4(0.0); return; }
        float f = field(p);
        float slope = max(length(vec2(dFdx(f), dFdy(f))), 1e-6);
        float keep = smoothstep(-0.75, 0.75, (f - uThreshold) / slope);
        // Band width uses the average slope: no smearing across flat noise.
        float band = exp(-max((f - uThreshold) / uSlope, 0.0) / uWidth) * keep * el.a * uEnvelope;
        vec3 hot = vec3(1.0, 0.879622, 0.552011), ember = vec3(1.0, 0.254152, 0.023153);
        vec3 colour = mix(ember, hot, smoothstep(0.55, 1.0, band));
        vec3 rgb = el.rgb * keep * (1.0 - band * 0.85) + colour * band * uGlow;
        outColor = vec4(rgb, el.a * keep);
      }`, {
      uSize: { value: new THREE.Vector2(width, height) },
      uThreshold: { value: 0 }, uProgress: { value: 0 }, uEnvelope: { value: 0 },
      uScale: { value: scale / height }, uSeed: { value: seed }, uOctaves: { value: octaves },
      uWidth: { value: Math.max(edgeWidth * height, 1) }, uGlow: { value: edgeGlow },
      uSlope: { value: slope / Math.max(samples.length, 1) },
    });
  }

  setProgress(progress) {
    const p = Math.min(Math.max(progress, 0), 1);
    const at = p * 32, i = Math.min(Math.floor(at), 31);
    const u = this.pass.material.uniforms;
    u.uProgress.value = p;
    u.uThreshold.value = this.table[i] + (this.table[i + 1] - this.table[i]) * (at - i);
    u.uEnvelope.value = Math.min(Math.max(Math.min(p, 1 - p) / 0.06, 0), 1);
  }
}

// ------------------------------------------------------------------ shockwave

export class Shockwave extends FullScreen {
  constructor(width, height, {
    seed = 7, maxRadius = 0.75, exponent = 0.4, duration = 1.2, ringWidth = 0.02,
    intensity = 3, breakup = 0.45, colour = '#9fd4ff', refraction = 0.025, shutter = 180,
  } = {}) {
    super(/* glsl */ `
      uniform float uTime, uExposure, uMaxRadius, uExponent, uDuration, uWidth, uIntensity, uBreakup, uRefraction;
      uniform vec3 uColour;
      uniform int uSeed, uSamples, uOutput;
      void main() {
        vec2 d = (pixel() - 0.5 * uSize) / uSize.y;
        float r = length(d);
        vec2 dir = d / max(r, 1e-6);
        // Noise sampled on a circle: no seam where atan() would wrap.
        float n = fbm(dir * 4.0 + vec2(11.3, 5.7), uSeed, 4) / ${NOISE_PEAK.toFixed(16)};
        float light = 0.0, shift = 0.0;
        for (int k = 0; k < uSamples; k++) {
          float t = uTime + uExposure * (float(k) + 0.5) / float(uSamples);
          float u = t / uDuration;
          if (u <= 0.0 || u >= 1.0) continue;
          float radius = uMaxRadius * pow(u, uExponent) * (1.0 + 0.035 * uBreakup * n);
          float w = uWidth * (0.5 + 1.5 * u);
          float delta = r - radius;
          float q = delta > 0.0 ? delta / (w * 0.35) : delta / (w * 2.2);
          float fade = (1.0 - u) * (1.0 - u) * smoothstep(0.0, 0.04, u);
          light += exp(-q * q) * fade * max(1.0 + uBreakup * n * 1.5, 0.0);
          float s = delta / w;
          shift += uRefraction * (1.0 - u) * s * exp(0.5 - 0.5 * s * s);
        }
        light /= float(uSamples);
        shift /= float(uSamples);
        // uOutput 0: the ring (additive, alpha 0). 1: displacement in pixels.
        outColor = uOutput == 0 ? vec4(uColour * light * uIntensity, 0.0)
                                : vec4(dir * shift * uSize.y, 0.0, 1.0);
      }`, {
      uSize: { value: new THREE.Vector2(width, height) },
      uTime: { value: 0 }, uExposure: { value: 0 }, uSamples: { value: 1 }, uOutput: { value: 0 },
      uMaxRadius: { value: maxRadius }, uExponent: { value: exponent }, uDuration: { value: duration },
      uWidth: { value: ringWidth }, uIntensity: { value: intensity }, uBreakup: { value: breakup },
      uRefraction: { value: refraction }, uColour: { value: new THREE.Color(colour) }, uSeed: { value: seed },
    });
    this.shutter = shutter;
  }

  setFrame(i, fps) {
    const u = this.material.uniforms;
    const t = i / fps, exposure = this.shutter / 360 / fps;
    const radius = (s) => u.uMaxRadius.value * Math.min(Math.max(s / u.uDuration.value, 0), 1) ** u.uExponent.value;
    const travel = radius(t + exposure) - radius(t);
    u.uTime.value = t;
    u.uExposure.value = exposure;
    u.uSamples.value = exposure > 0 ? Math.min(Math.max(Math.ceil(travel / (u.uWidth.value * 0.35)), 1), 16) : 1;
  }
}

// ------------------------------------------------------------------ flow streaks

const SIM_HZ = 120;

export class FlowStreaks {
  constructor(width, height, {
    count = 260, scale = 1.5, octaves = 2, speed = 0.4, drift = [0.14, -0.02], trail = 0.8,
    life = 2.2, thickness = 0.0045, intensity = 3, colour = '#66d9ff', colourB = '#8a6bff',
    seed = 7, seconds = 2,
  } = {}) {
    Object.assign(this, { width, height, trail, intensity, thickness });
    const psi = (x, y) => fbm(x * scale, y * scale, seed, octaves) / scale;
    const velocity = (x, y, eps = 1e-2) => [
      (psi(x, y + eps) - psi(x, y - eps)) / (2 * eps) * speed + drift[0],
      -(psi(x + eps, y) - psi(x - eps, y)) / (2 * eps) * speed + drift[1],
    ];
    const unit = (id, k) => pcg3d(id, k, seed) / 4294967296;
    const lifeSteps = Math.max(2, Math.round(life * SIM_HZ));
    const steps = Math.round(seconds * SIM_HZ);
    this.lifeSteps = lifeSteps;
    this.tracers = [];
    const a = new THREE.Color(colour), b = new THREE.Color(colourB);
    for (let id = 0; id < count; id++) {
      const start = [unit(id, 101) * (width / height), unit(id, 102)];
      const offset = Math.floor(unit(id, 103) * lifeSteps);
      const path = new Float32Array((lifeSteps + steps + 1) * 2);
      let [x, y] = start;
      for (let step = -lifeSteps; step <= steps; step++) {
        if (((step + offset) % lifeSteps + lifeSteps) % lifeSteps === 0) [x, y] = start;
        path.set([x, y], (step + lifeSteps) * 2); // index lifeSteps is time 0
        const v = velocity(x, y);
        const m = velocity(x + v[0] / SIM_HZ / 2, y + v[1] / SIM_HZ / 2);
        x += m[0] / SIM_HZ;
        y += m[1] / SIM_HZ;
      }
      this.tracers.push({ path, offset, gain: 0.35 + 0.65 * unit(id, 105), colour: a.clone().lerp(b, unit(id, 104)) });
    }
    // WebGL draws lines one pixel wide, so each segment is a quad.
    const maxVertices = count * Math.ceil(trail * SIM_HZ / 3) * 6;
    this.geometry = new THREE.BufferGeometry();
    this.positions = new THREE.BufferAttribute(new Float32Array(maxVertices * 3), 3);
    this.colours = new THREE.BufferAttribute(new Float32Array(maxVertices * 3), 3);
    this.geometry.setAttribute('position', this.positions);
    this.geometry.setAttribute('color', this.colours);
    const material = new THREE.MeshBasicMaterial({
      vertexColors: true, side: THREE.DoubleSide, depthTest: false, depthWrite: false, ...blendState('add'),
    });
    // Light only: alpha must stay 0, so keep the destination alpha.
    material.blendSrcAlpha = THREE.ZeroFactor;
    material.blendDstAlpha = THREE.OneFactor;
    this.mesh = new THREE.Mesh(this.geometry, material);
    this.mesh.frustumCulled = false;
    this.scene = new THREE.Scene();
    this.scene.add(this.mesh);
    this.camera = new THREE.OrthographicCamera(0, width, 0, height, -1, 1); // y down
  }

  setFrame(i, fps) {
    const now = Math.round(i / fps * SIM_HZ);
    const half = Math.max(this.thickness * this.height, 1) / 2;
    const trail = Math.round(this.trail * SIM_HZ);
    let vertex = 0;
    const smooth = (e0, e1, v) => { const t = Math.min(Math.max((v - e0) / (e1 - e0), 0), 1); return t * t * (3 - 2 * t); };
    for (const tracer of this.tracers) {
      const age = (now + tracer.offset) % this.lifeSteps;
      const length = Math.min(trail, age);
      const life = age / this.lifeSteps;
      const gain = smooth(0, 0.2, life) * smooth(0, 0.25, 1 - life) * tracer.gain * this.intensity;
      for (let s = 0; s + 3 <= length; s += 3) {
        const head = now + this.lifeSteps - s, tail = head - 3;
        const x0 = tracer.path[head * 2] * this.height, y0 = tracer.path[head * 2 + 1] * this.height;
        const x1 = tracer.path[tail * 2] * this.height, y1 = tracer.path[tail * 2 + 1] * this.height;
        const len = Math.hypot(x1 - x0, y1 - y0) || 1;
        const nx = -(y1 - y0) / len * half, ny = (x1 - x0) / len * half;
        const weight = Math.max(1 - (s / 3) / Math.max(trail / 3, 1), 0) ** 2 * gain;
        for (const [px, py] of [[x0 + nx, y0 + ny], [x0 - nx, y0 - ny], [x1 + nx, y1 + ny],
          [x1 + nx, y1 + ny], [x0 - nx, y0 - ny], [x1 - nx, y1 - ny]]) {
          this.positions.setXYZ(vertex, px, py, 0);
          this.colours.setXYZ(vertex, tracer.colour.r * weight, tracer.colour.g * weight, tracer.colour.b * weight);
          vertex++;
        }
      }
    }
    this.geometry.setDrawRange(0, vertex);
    this.positions.needsUpdate = true;
    this.colours.needsUpdate = true;
  }

  render(renderer, target) {
    renderer.setRenderTarget(target);
    renderer.render(this.scene, this.camera);
  }
}

// ------------------------------------------------------------------ glow stack

export class GlowStack {
  constructor(width, height, { levels = 6, falloff = 0.75, strength = 0.8 } = {}) {
    this.strength = strength;
    const raw = Array.from({ length: levels }, (_, i) => falloff ** i);
    const sum = raw.reduce((a, b) => a + b, 0);
    this.weights = raw.map((w) => w / sum);
    this.levels = this.weights.map((_, i) => {
      const w = Math.max(1, width >> i), h = Math.max(1, height >> i);
      return { down: makeTarget(w, h), blurX: makeTarget(w, h), blurY: makeTarget(w, h), w, h };
    });
    this.copy = new FullScreen(/* glsl */ `
      uniform sampler2D uSource; uniform float uGain;
      void main() { outColor = texture(uSource, gl_FragCoord.xy / uSize) * uGain; }`, {
      uSize: { value: new THREE.Vector2() }, uSource: { value: null }, uGain: { value: 1 },
    });
    this.blur = new FullScreen(/* glsl */ `
      uniform sampler2D uSource; uniform vec2 uStep; uniform float uSigma;
      void main() {
        vec2 uv = gl_FragCoord.xy / uSize;
        vec4 total = vec4(0.0); float norm = 0.0;
        int radius = int(ceil(uSigma * 3.0));
        for (int i = -radius; i <= radius; i++) {
          float w = exp(-0.5 * float(i * i) / (uSigma * uSigma));
          vec2 at = uv + uStep * float(i);
          // Outside the frame is black, not a repeated edge.
          float inside = step(0.0, at.x) * step(at.x, 1.0) * step(0.0, at.y) * step(at.y, 1.0);
          total += texture(uSource, at) * w * inside;
          norm += w;
        }
        outColor = total / norm;
      }`, {
      uSize: { value: new THREE.Vector2() }, uSource: { value: null },
      uStep: { value: new THREE.Vector2() }, uSigma: { value: Math.max(0.004 * height, 0.5) },
    });
    this.add = new FullScreen(/* glsl */ `
      uniform sampler2D uSource; uniform float uGain;
      void main() { outColor = vec4(texture(uSource, gl_FragCoord.xy / uSize).rgb * uGain, 0.0); }`, {
      uSize: { value: new THREE.Vector2(width, height) }, uSource: { value: null }, uGain: { value: 1 },
    }, blendState('add'));
    this.add.material.blendSrcAlpha = THREE.ZeroFactor;
    this.add.material.blendDstAlpha = THREE.OneFactor;
  }

  /** Add the glow of `source` (a texture) onto `target`, which already holds the base image. */
  apply(renderer, source, target) {
    let previous = source;
    for (const level of this.levels) {
      this.copy.material.uniforms.uSize.value.set(level.w, level.h);
      this.copy.material.uniforms.uSource.value = previous;
      this.copy.render(renderer, level.down);
      previous = level.down.texture;
      const u = this.blur.material.uniforms;
      u.uSize.value.set(level.w, level.h);
      u.uSource.value = level.down.texture;
      u.uStep.value.set(1 / level.w, 0);
      this.blur.render(renderer, level.blurX);
      u.uSource.value = level.blurX.texture;
      u.uStep.value.set(0, 1 / level.h);
      this.blur.render(renderer, level.blurY);
    }
    const autoClear = renderer.autoClear;
    renderer.autoClear = false;
    this.levels.forEach((level, i) => {
      this.add.material.uniforms.uSource.value = level.blurY.texture;
      this.add.material.uniforms.uGain.value = this.weights[i] * this.strength;
      this.add.render(renderer, target);
    });
    renderer.autoClear = autoClear;
  }
}

/** Draw a texture onto a target without blending. */
export function copyTexture(renderer, glow, texture, target) {
  const u = glow.copy.material.uniforms;
  u.uSize.value.set(target.width, target.height);
  u.uSource.value = texture;
  glow.copy.render(renderer, target);
}
