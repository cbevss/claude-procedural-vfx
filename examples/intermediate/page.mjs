// Page code: builds one effect and renders frame i into a float target for read-back.
import * as THREE from 'three';
import { blendState, copyTexture, Dissolve, FlowStreaks, GlowStack, makeTarget, Shockwave } from './effects.mjs';

const query = new URLSearchParams(location.search);
const name = query.get('effect') ?? 'dissolve';
const width = Number(query.get('width') ?? 640);
const height = Number(query.get('height') ?? 360);
const frames = Number(query.get('frames') ?? 36);
const fps = Number(query.get('fps') ?? 24);
const seed = Number(query.get('seed') ?? 7);

const renderer = new THREE.WebGLRenderer({ alpha: true, premultipliedAlpha: true, antialias: false });
renderer.setSize(width, height);
renderer.setClearColor(0x000000, 0);
renderer.toneMapping = THREE.NoToneMapping;
document.body.appendChild(renderer.domElement);

const output = makeTarget(width, height, THREE.FloatType);
const scratch = makeTarget(width, height, THREE.HalfFloatType, name === 'flow' ? 4 : 0);
const glow = new GlowStack(width, height, { strength: name === 'glow' ? 0.8 : 0.7 });

let draw;
if (name === 'dissolve') {
  const effect = new Dissolve(width, height, { seed });
  draw = (i) => {
    effect.setProgress(i / Math.max(frames - 1, 1));
    effect.pass.render(renderer, output);
  };
} else if (name === 'shockwave' || name === 'displacement') {
  const effect = new Shockwave(width, height, { seed });
  effect.material.uniforms.uOutput.value = name === 'displacement' ? 1 : 0;
  draw = (i) => {
    effect.setFrame(i, fps);
    effect.render(renderer, output);
  };
} else if (name === 'flow' || name === 'glow') {
  const effect = new FlowStreaks(width, height, { seed, seconds: frames / fps });
  draw = (i) => {
    effect.setFrame(i, fps);
    effect.render(renderer, scratch);
    copyTexture(renderer, glow, scratch.texture, output);
    if (name === 'glow') glow.apply(renderer, scratch.texture, output);
  };
} else {
  throw new Error(`unknown effect ${name}`);
}

function toBase64(floats) {
  const bytes = new Uint8Array(floats.buffer);
  let text = '';
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

/** Frame i as base64 RGBA float32, rows top to bottom, linear premultiplied. */
window.renderFrame = (i) => {
  draw(i);
  const pixels = new Float32Array(width * height * 4);
  renderer.readRenderTargetPixels(output, 0, 0, width, height, pixels);
  const flipped = new Float32Array(pixels.length);
  const row = width * 4;
  for (let y = 0; y < height; y++) flipped.set(pixels.subarray(y * row, (y + 1) * row), (height - 1 - y) * row);
  return toBase64(flipped);
};

/** Two alpha traps, measured rather than assumed. */
window.alphaProbe = () => {
  const make = (premultipliedAlpha) => new THREE.ShaderMaterial({
    fragmentShader: 'void main() { gl_FragColor = vec4(0.5, 0.0, 0.0, 0.0); }',
    vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
    blending: THREE.AdditiveBlending, premultipliedAlpha, transparent: true, depthTest: false,
  });
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
  const scene = new THREE.Scene().add(quad);
  const read = (premultipliedAlpha) => {
    quad.material = make(premultipliedAlpha);
    const target = makeTarget(4, 4, THREE.FloatType);
    renderer.setRenderTarget(target);
    renderer.render(scene, camera);
    const px = new Float32Array(4 * 4 * 4);
    renderer.readRenderTargetPixels(target, 0, 0, 4, 4, px);
    target.dispose();
    return [...px.slice(0, 4)];
  };
  // Trap 2: light with alpha 0 on the premultiplied canvas, exported as PNG.
  quad.material = new THREE.ShaderMaterial({
    fragmentShader: 'void main() { gl_FragColor = vec4(0.5, 0.0, 0.0, 0.0); }',
    vertexShader: 'void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }',
    ...blendState('add'), depthTest: false,
  });
  renderer.setRenderTarget(null);
  renderer.render(scene, camera);
  const png = renderer.domElement.toDataURL('image/png');
  return new Promise((resolve) => {
    const image = new Image();
    image.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = image.width;
      canvas.height = image.height;
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0);
      resolve({
        additiveEmissionStraightMaterial: read(false),
        additiveEmissionPremultipliedMaterial: read(true),
        canvasPngOfEmission: [...context.getImageData(0, 0, 1, 1).data],
      });
    };
    image.src = png;
  });
};

const gl = renderer.getContext();
const info = gl.getExtension('WEBGL_debug_renderer_info');
window.vfxInfo = {
  three: THREE.REVISION,
  renderer: info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
};
window.ready = true;
