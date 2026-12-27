import { useEffect, useMemo } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import { Vector2, Vector3 } from 'three';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { SCENE_ATMOSPHERE } from './sceneUtils';

const ColorGradingShader = {
  uniforms: {
    tDiffuse: { value: null },
    uContrast: { value: 1.08 },
    uSaturation: { value: 1.08 },
    uVibrance: { value: 0.2 },
    uTemperature: { value: 0.08 },
    uTint: { value: 0.0 },
    uShadowTint: { value: new Vector3(0.92, 0.95, 1.06) },
    uHighlightTint: { value: new Vector3(1.06, 1.0, 0.91) },
    uVignette: { value: 0.24 },
    uGrain: { value: 0.015 },
    uTime: { value: 0.0 },
  },
  vertexShader: `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `,
  fragmentShader: `
    uniform sampler2D tDiffuse;
    uniform float uContrast;
    uniform float uSaturation;
    uniform float uVibrance;
    uniform float uTemperature;
    uniform float uTint;
    uniform vec3 uShadowTint;
    uniform vec3 uHighlightTint;
    uniform float uVignette;
    uniform float uGrain;
    uniform float uTime;
    varying vec2 vUv;

    float hash12(vec2 p) {
      vec3 p3 = fract(vec3(p.xyx) * 0.1031);
      p3 += dot(p3, p3.yzx + 33.33);
      return fract((p3.x + p3.y) * p3.z);
    }

    void main() {
      vec4 texel = texture2D(tDiffuse, vUv);
      vec3 col = texel.rgb;

      // White balance temperature & tint
      col.r += uTemperature * 0.08;
      col.b -= uTemperature * 0.08;
      col.g += uTint * 0.05;

      // Split-tone shadow & highlight tinting
      float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
      float shadowW = 1.0 - smoothstep(0.05, 0.48, lum);
      float highlightW = smoothstep(0.45, 0.95, lum);
      col *= mix(vec3(1.0), uShadowTint, shadowW * 0.65);
      col *= mix(vec3(1.0), uHighlightTint, highlightW * 0.65);

      // Gentle filmic contrast around mid-grey
      col = (col - 0.5) * uContrast + 0.5;
      col = clamp(col, 0.0, 1.0);

      // Selective vibrance (protects saturated highlights & neutral whites)
      float maxC = max(col.r, max(col.g, col.b));
      float minC = min(col.r, min(col.g, col.b));
      float sat = maxC - minC;
      float vibAmt = uVibrance * (1.0 - clamp(sat * 1.4, 0.0, 1.0));
      float luma = dot(col, vec3(0.299, 0.587, 0.114));
      col = mix(vec3(luma), col, uSaturation + vibAmt);

      // Smooth radial vignette
      vec2 centered = vUv - 0.5;
      float distSq = dot(centered, centered);
      float vig = 1.0 - smoothstep(0.18, 0.76, distSq) * uVignette;
      col *= vig;

      // Sub-LSB triangular film grain & anti-banding dither
      float n1 = hash12(vUv * 1200.0 + fract(uTime * 1.7));
      float n2 = hash12(vUv * 1200.0 + fract(uTime * 1.7) + 17.3);
      col += (n1 + n2 - 1.0) * (uGrain * 0.5);

      gl_FragColor = vec4(clamp(col, 0.0, 1.0), texel.a);
    }
  `,
};

export default function PostEffects({
  lightingKey = 'warm_evening',
  enableBloom = true,
  enableColorGrading = true,
}) {
  const { gl, scene, camera, size } = useThree();
  const atmo = SCENE_ATMOSPHERE[lightingKey] || SCENE_ATMOSPHERE.warm_evening;

  const pipeline = useMemo(() => {
    const composer = new EffectComposer(gl);
    const renderPass = new RenderPass(scene, camera);
    const bloomPass = new UnrealBloomPass(
      new Vector2(256, 256),
      0.45,
      0.6,
      0.88,
    );
    const outputPass = new OutputPass();
    const gradePass = new ShaderPass(ColorGradingShader);

    composer.addPass(renderPass);
    composer.addPass(bloomPass);
    composer.addPass(outputPass);
    composer.addPass(gradePass);

    return { composer, renderPass, bloomPass, outputPass, gradePass };
  }, [gl, scene, camera]);

  useEffect(() => {
    const { composer, bloomPass, gradePass } = pipeline;
    composer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    composer.setSize(size.width, size.height);
    bloomPass.resolution.set(size.width, size.height);

    gl.toneMappingExposure = atmo.exposure ?? 1.05;

    bloomPass.enabled = Boolean(enableBloom);
    bloomPass.strength = atmo.bloomStrength;
    bloomPass.radius = atmo.bloomRadius;
    bloomPass.threshold = atmo.bloomThreshold;

    gradePass.enabled = Boolean(enableColorGrading);
    const g = atmo.grade || {};
    gradePass.uniforms.uContrast.value = g.contrast ?? 1.08;
    gradePass.uniforms.uSaturation.value = g.saturation ?? 1.08;
    gradePass.uniforms.uVibrance.value = g.vibrance ?? 0.2;
    gradePass.uniforms.uTemperature.value = g.temperature ?? 0.08;
    gradePass.uniforms.uTint.value = g.tint ?? 0.0;
    gradePass.uniforms.uShadowTint.value.set(...(g.shadowTint || [0.92, 0.95, 1.06]));
    gradePass.uniforms.uHighlightTint.value.set(...(g.highlightTint || [1.06, 1.0, 0.91]));
    gradePass.uniforms.uVignette.value = g.vignette ?? 0.24;
    gradePass.uniforms.uGrain.value = g.grain ?? 0.015;
  }, [pipeline, gl, size.width, size.height, atmo, enableBloom, enableColorGrading]);

  useEffect(() => () => {
    pipeline.bloomPass.dispose?.();
    pipeline.outputPass.dispose?.();
    pipeline.gradePass.dispose?.();
    pipeline.composer.dispose?.();
  }, [pipeline]);

  useFrame((state, delta) => {
    pipeline.gradePass.uniforms.uTime.value = state.clock.elapsedTime;
    pipeline.composer.render(delta);
  }, 1);

  return null;
}
