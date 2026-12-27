import React, { useMemo, useRef, useEffect } from 'react';
import { useFrame } from '@react-three/fiber';
import {
  AdditiveBlending,
  Color,
  DoubleSide,
  FrontSide,
  ShaderMaterial,
  Vector3,
} from 'three';
import { SCENE_ATMOSPHERE } from './sceneUtils';

function createVolumetricMaterial({ color = '#ffd27d', opacity = 0.14, doubleSided = false }) {
  return new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: AdditiveBlending,
    side: doubleSided ? DoubleSide : FrontSide,
    toneMapped: false,
    uniforms: {
      uColor: { value: new Color(color) },
      uOpacity: { value: opacity },
      uTime: { value: 0 },
    },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vNormalView;
      varying vec3 vViewPos;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 worldPos = modelMatrix * vec4(position, 1.0);
        vWorldPos = worldPos.xyz;
        vec4 mvPos = viewMatrix * worldPos;
        vViewPos = -mvPos.xyz;
        vNormalView = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      uniform float uOpacity;
      uniform float uTime;
      varying vec2 vUv;
      varying vec3 vNormalView;
      varying vec3 vViewPos;
      varying vec3 vWorldPos;

      void main() {
        vec3 N = normalize(vNormalView);
        vec3 V = normalize(vViewPos);
        float fresnel = pow(abs(dot(N, V)), 2.1);

        // Cylinder / cone UV: vUv.y = 0 at base (floor), 1 at top (source)
        float bottomFade = smoothstep(0.0, 0.24, vUv.y);
        float topFade = smoothstep(1.0, 0.78, vUv.y);
        float vertical = mix(0.25, 1.0, vUv.y) * bottomFade * topFade;

        // Subtle animated dust shimmer inside the light shaft
        float mist = 0.84 + 0.16 * sin(vWorldPos.y * 2.2 - uTime * 0.7 + vWorldPos.x * 1.4)
                          * cos(vWorldPos.z * 1.7 + uTime * 0.45);

        float alpha = uOpacity * fresnel * vertical * mist;
        gl_FragColor = vec4(uColor * (1.2 + vUv.y * 0.4), alpha);
      }
    `,
  });
}

function VolumetricBeam({
  position,
  rotation = [0, 0, 0],
  topRadius = 0.22,
  bottomRadius = 1.65,
  height = 4.0,
  color = '#ffd27d',
  opacity = 0.12,
  doubleSided = false,
  swaySpeed = 0,
  swayAmount = 0,
  phase = 0,
}) {
  const groupRef = useRef();
  const mat = useMemo(
    () => createVolumetricMaterial({ doubleSided }),
    [doubleSided],
  );

  useEffect(() => {
    mat.uniforms.uColor.value.set(color);
    mat.uniforms.uOpacity.value = opacity;
  }, [mat, color, opacity]);

  useEffect(() => () => mat.dispose(), [mat]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    mat.uniforms.uTime.value = t;
    if (groupRef.current && swaySpeed > 0) {
      groupRef.current.rotation.z = (rotation[2] || 0) + Math.sin(t * swaySpeed + phase) * swayAmount;
      groupRef.current.rotation.x = (rotation[0] || 0) + Math.cos(t * swaySpeed * 0.8 + phase) * swayAmount * 0.6;
    }
  });

  return (
    <group ref={groupRef} position={position} rotation={rotation}>
      <mesh position={[0, -height / 2, 0]} material={mat} renderOrder={4}>
        <cylinderGeometry args={[topRadius, bottomRadius, height, 24, 1, true]} />
      </mesh>
    </group>
  );
}

const FIXTURE_LIGHT_IDS = new Set([
  'brass_pendant_cluster',
  'chandelier',
  'pendant_lamp',
  'floor_lamp',
  'spot_light',
]);

export default function VolumetricLights({
  scene,
  lightingKey = 'warm_evening',
  activeFloor = 'all',
}) {
  const atmo = SCENE_ATMOSPHERE[lightingKey] || SCENE_ATMOSPHERE.warm_evening;
  const worldW = scene?.ground?.size?.[0] || 20;
  const worldD = scene?.ground?.size?.[1] || 20;
  const isClub = lightingKey === 'nightclub';
  const isMorningOrGolden = lightingKey === 'golden_hour' || lightingKey === 'sunny_morning';

  // Angle for architectural sun / moonlight shafts entering through front glazing / atrium
  const shaftRot = useMemo(() => {
    const [dx, dy, dz] = atmo.sunDirection || [0.4, 0.8, 0.5];
    const dir = new Vector3(dx, dy, dz).normalize();
    return [Math.atan2(dir.z, dir.y) * 0.55, 0, -Math.atan2(dir.x, dir.y) * 0.55];
  }, [atmo.sunDirection]);

  const sunShafts = useMemo(() => {
    const floors = (scene?.floors || []).length || 1;
    const h = 4.6 + floors * 1.4;
    const topY = h + 0.4;
    return [
      { pos: [-worldW * 0.18, topY, worldD * 0.18], topR: 0.7, botR: 2.35, h },
      { pos: [worldW * 0.16, topY, worldD * 0.12], topR: 0.65, botR: 2.15, h },
      { pos: [0, topY + 0.5, -worldD * 0.08], topR: 0.85, botR: 2.6, h: h + 0.6 },
    ];
  }, [scene?.floors, worldW, worldD]);

  const fixtureBeams = useMemo(() => {
    const floorVisible = (lvl = 0) => activeFloor === 'all' || activeFloor == null || lvl <= Number(activeFloor);
    const out = [];
    const props = scene?.props || [];
    for (let i = 0; i < props.length && out.length < 10; i += 1) {
      const p = props[i];
      if (!FIXTURE_LIGHT_IDS.has(p.prop_id)) continue;
      if (!floorVisible(p.floor_level ?? 0)) continue;
      const x = p.position?.x || 0;
      const y = p.position?.y || 0;
      const z = p.position?.z || 0;
      const isSpot = p.prop_id === 'spot_light';
      out.push({
        key: p.id || `beam_${i}`,
        pos: [x, y + (isSpot ? 2.85 : 2.25), z],
        topR: isSpot ? 0.14 : 0.22,
        botR: isSpot ? 1.55 : 1.25,
        h: isSpot ? 2.8 : 2.2,
        color: isClub && isSpot ? (i % 2 === 0 ? '#22d3ee' : '#ff3d81') : atmo.volumetricColor,
        opacity: isClub && isSpot ? 0.22 : atmo.volumetricOpacity,
        swaySpeed: isClub ? 0.85 : 0,
        swayAmount: isClub ? 0.24 : 0,
        phase: i * 1.3,
      });
    }
    return out;
  }, [scene?.props, activeFloor, isClub, atmo.volumetricColor, atmo.volumetricOpacity]);

  const entryPos = scene?.entry?.position;

  return (
    <group>
      {/* Architectural Sun / Moon / Atrium God-Ray Shafts */}
      {sunShafts.map((s, idx) => (
        <VolumetricBeam
          key={`shaft_${idx}`}
          position={s.pos}
          rotation={shaftRot}
          topRadius={s.topR}
          bottomRadius={s.botR}
          height={s.h}
          color={atmo.volumetricColor}
          opacity={isMorningOrGolden ? atmo.volumetricOpacity * 0.9 : atmo.volumetricOpacity * 0.62}
          doubleSided
        />
      ))}

      {/* Chandelier / Pendant / Club Spot Volumetric Cones */}
      {fixtureBeams.map((b) => (
        <VolumetricBeam
          key={b.key}
          position={b.pos}
          topRadius={b.topR}
          bottomRadius={b.botR}
          height={b.h}
          color={b.color}
          opacity={b.opacity}
          swaySpeed={b.swaySpeed}
          swayAmount={b.swayAmount}
          phase={b.phase}
        />
      ))}

      {/* Warm Welcoming Entrance Portal Light Cone */}
      {entryPos && (
        <VolumetricBeam
          position={[entryPos.x || 0, (entryPos.y || 0) + 2.75, entryPos.z || 0]}
          topRadius={0.35}
          bottomRadius={1.55}
          height={2.75}
          color={isClub ? '#c084fc' : '#ffd27a'}
          opacity={atmo.volumetricOpacity * 0.95}
        />
      )}

      {/* Nightclub Center Sweeping Beams */}
      {isClub && (
        <>
          <VolumetricBeam
            position={[-2.6, 3.8, -1.2]}
            rotation={[0.25, 0, -0.35]}
            topRadius={0.14}
            bottomRadius={1.85}
            height={3.9}
            color="#ff3d81"
            opacity={0.18}
            swaySpeed={0.9}
            swayAmount={0.32}
            phase={0.4}
          />
          <VolumetricBeam
            position={[2.6, 3.8, -1.2]}
            rotation={[0.25, 0, 0.35]}
            topRadius={0.14}
            bottomRadius={1.85}
            height={3.9}
            color="#22d3ee"
            opacity={0.18}
            swaySpeed={1.05}
            swayAmount={0.32}
            phase={2.1}
          />
        </>
      )}
    </group>
  );
}
