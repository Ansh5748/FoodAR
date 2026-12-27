import React, { useMemo, useRef, useEffect, useState, useCallback } from 'react';
import { Canvas, useThree, useFrame } from '@react-three/fiber';
import {
  OrbitControls,
  Html,
  RoundedBox,
  Environment,
  Lightformer,
  ContactShadows,
  AdaptiveDpr,
  MeshReflectorMaterial,
} from '@react-three/drei';
import {
  Color,
  ExtrudeGeometry,
  Object3D,
  Path,
  ShaderMaterial,
  Shape,
  ShapeGeometry,
  Vector2,
  Vector3,
  BackSide,
  PCFSoftShadowMap,
} from 'three';

import { PropMesh, InstancedPropGroup } from './PropMesh';
import {
  DEFAULT_GRAPHICS_SETTINGS,
  LIGHTING_PRESETS,
  SCENE_ATMOSPHERE,
  SCENE_TABLE_STATUS,
  drawScene2D,
  hasWebGL,
} from './sceneUtils';
import { registerCompressedLoaders } from './assetLoader';
import { getPbrMaps, normalScaleForKind } from './pbrTextures';
import {
  AtmosphericParticles,
  InstancedEnvironmentDetails,
  InstancedTableware,
  seatPlacesForTable,
} from './ProceduralInstances';
import VolumetricLights from './VolumetricLights';
import PostEffects from './PostEffects';

// Shared sculpted chair recipe (replaces plain boxy chairs around tables).
// Note: backrest sits at local -Z, so local +Z faces forward toward the table.
const CHAIR_RECIPE = {
  id: 'chair_inline_upholstery',
  parts: [
    { shape: 'extrude', size: [0.46, 0.07, 0.44], pos: [0, 0.46, 0], color: '#e6ddd0', rough: 0.78, metal: 0.04, opacity: 1 },
    { shape: 'extrude', size: [0.46, 0.42, 0.07], pos: [0, 0.72, -0.19], color: '#2b313c', rough: 0.75, metal: 0.06, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [0.18, 0.22, 0.18], color: '#c9a227', rough: 0.28, metal: 0.88, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [-0.18, 0.22, 0.18], color: '#c9a227', rough: 0.28, metal: 0.88, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [0.18, 0.22, -0.18], color: '#c9a227', rough: 0.28, metal: 0.88, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [-0.18, 0.22, -0.18], color: '#c9a227', rough: 0.28, metal: 0.88, opacity: 1 },
  ],
};

const FALLBACK_RECEPTION_RECIPE = {
  id: 'luxury_reception_desk_fallback',
  parts: [
    { shape: 'extrude', size: [2.8, 1.05, 0.82], pos: [0, 0.525, 0], color: '#1a1f28', rough: 0.35, metal: 0.35, opacity: 1 },
    { shape: 'extrude', size: [2.9, 0.12, 0.94], pos: [0, 1.1, 0], color: '#ece7de', rough: 0.22, metal: 0.08, opacity: 1 },
    { shape: 'box', size: [2.6, 0.04, 0.04], pos: [0, 0.08, 0.43], color: '#ffd27a', rough: 0.2, metal: 0, opacity: 1, emissive: '#ffd27a' },
    { shape: 'box', size: [0.55, 0.36, 0.05], pos: [0.72, 1.36, -0.25], color: '#0f172a', rough: 0.4, metal: 0.4, opacity: 1, emissive: '#22d3ee' },
  ],
};

const MARKER_RECIPE = {
  candle: {
    parts: [
      { shape: 'cylinder', size: [0.05, 0.05, 0.22], pos: [0, 0.85, 0], color: '#fef3c7', rough: 0.5, metal: 0, opacity: 1 },
      { shape: 'sphere', size: [0.05, 0.05, 0.05], pos: [0, 1.0, 0], color: '#fbbf24', rough: 0.2, metal: 0, opacity: 1, emissive: '#f59e0b' },
    ],
  },
  flower: {
    parts: [
      { shape: 'cylinder', size: [0.06, 0.05, 0.3], pos: [0, 0.9, 0], color: '#c9a227', rough: 0.3, metal: 0.75, opacity: 1 },
      { shape: 'sphere', size: [0.12, 0.12, 0.12], pos: [0, 1.1, 0], color: '#e56b8a', rough: 0.7, metal: 0, opacity: 1 },
    ],
  },
  cake: {
    parts: [
      { shape: 'cylinder', size: [0.14, 0.14, 0.12], pos: [0, 0.82, 0], color: '#f6c9d6', rough: 0.7, metal: 0, opacity: 1 },
      { shape: 'cylinder', size: [0.02, 0.02, 0.14], pos: [0, 0.94, 0], color: '#22d3ee', rough: 0.25, metal: 0, opacity: 1, emissive: '#22d3ee' },
    ],
  },
};

function pbrKindFromFloorPattern(pattern = 'wood') {
  switch (String(pattern || '').toLowerCase()) {
    case 'tile':
    case 'terrazzo':
      return 'tile';
    case 'stone':
    case 'marble':
      return 'marble';
    case 'carpet':
      return 'carpet';
    case 'deck':
      return 'deck';
    case 'sand':
      return 'sand';
    case 'grass':
      return 'grass';
    case 'wood':
    default:
      return 'wood';
  }
}

// ---- Procedural Sky Dome with Horizon Glow, Sun/Moon Halo & Evening Stars ----
function SkyDome({
  topColor = '#0b1224',
  bottomColor = '#25304d',
  sunColor = '#fbbf24',
  sunDirection = [0.35, 0.65, 0.55],
  evening = true,
}) {
  const mat = useMemo(
    () =>
      new ShaderMaterial({
        side: BackSide,
        depthWrite: false,
        uniforms: {
          uTop: { value: new Color('#0b1224') },
          uBottom: { value: new Color('#25304d') },
          uSunColor: { value: new Color('#fbbf24') },
          uSunDir: { value: new Vector3(0.35, 0.65, 0.55).normalize() },
          uEvening: { value: 1.0 },
          uTime: { value: 0.0 },
        },
        vertexShader: `
          varying vec3 vWorldDir;
          void main() {
            vec4 wp = modelMatrix * vec4(position, 1.0);
            vWorldDir = normalize(wp.xyz);
            gl_Position = projectionMatrix * viewMatrix * wp;
          }
        `,
        fragmentShader: `
          uniform vec3 uTop;
          uniform vec3 uBottom;
          uniform vec3 uSunColor;
          uniform vec3 uSunDir;
          uniform float uEvening;
          uniform float uTime;
          varying vec3 vWorldDir;

          float hash31(vec3 p) {
            p = fract(p * 103.13);
            p += dot(p, p.yzx + 31.32);
            return fract((p.x + p.y) * p.z);
          }

          void main() {
            vec3 dir = normalize(vWorldDir);
            float h = clamp(dir.y, 0.0, 1.0);
            float skyT = pow(h, 0.58);
            vec3 col = mix(uBottom, uTop, skyT);

            // Warm atmospheric horizon band
            float horizonBand = exp(-abs(dir.y) * 9.0);
            col += uSunColor * horizonBand * (uEvening > 0.5 ? 0.14 : 0.22);

            // Soft solar / lunar atmospheric halo
            float sunDot = max(dot(dir, normalize(uSunDir)), 0.0);
            float halo = pow(sunDot, 12.0) * 0.28 + pow(sunDot, 96.0) * 0.65;
            col += uSunColor * halo * (uEvening > 0.5 ? 0.35 : 0.8);

            // Subtle twinkling starfield in evening / nightclub skies
            if (uEvening > 0.5 && dir.y > 0.08) {
              vec3 cell = floor(dir * 210.0);
              float starRand = hash31(cell);
              if (starRand > 0.9945) {
                float twinkle = 0.55 + 0.45 * sin(uTime * 1.8 + starRand * 120.0);
                float elevMask = smoothstep(0.08, 0.42, dir.y);
                col += vec3(0.88, 0.93, 1.0) * twinkle * elevMask * 0.85;
              }
            }

            gl_FragColor = vec4(col, 1.0);
          }
        `,
      }),
    [],
  );

  useEffect(() => {
    mat.uniforms.uTop.value.set(topColor);
    mat.uniforms.uBottom.value.set(bottomColor);
    mat.uniforms.uSunColor.value.set(sunColor);
    mat.uniforms.uSunDir.value.set(...sunDirection).normalize();
    mat.uniforms.uEvening.value = evening ? 1.0 : 0.0;
  }, [mat, topColor, bottomColor, sunColor, sunDirection, evening]);

  useFrame((state) => {
    mat.uniforms.uTime.value = state.clock.elapsedTime;
  });

  useEffect(() => () => mat.dispose(), [mat]);

  return (
    <mesh material={mat} renderOrder={-10}>
      <sphereGeometry args={[86, 32, 20]} />
    </mesh>
  );
}

// ---- Stylized Urban Metro / Dubai Skyline Backdrop with Instanced Lit Windows ----
function MetroSkyline({ evening = true, accent = '#fbbf24' }) {
  const winRef = useRef();
  const dummy = useMemo(() => new Object3D(), []);

  const { towers, windows } = useMemo(() => {
    const out = [];
    const winList = [];
    const count = 28;
    for (let i = 0; i < count; i += 1) {
      const ang = (i / count) * Math.PI * 2;
      if (Math.sin(ang) > 0.72) continue;
      const dist = 42 + ((i * 7) % 14);
      const h = 11 + ((i * 11) % 24);
      const w = 3.2 + ((i * 3) % 4);
      const d = 3.0 + ((i * 5) % 3);
      const x = Math.cos(ang) * dist;
      const z = Math.sin(ang) * dist;
      const ry = -ang;
      const litColor = i % 3 === 0 ? '#38bdf8' : i % 2 === 0 ? accent : '#fde68a';
      out.push({ x, z, w, h, d, ry, litColor });

      // Illuminated skyscraper window bands facing the venue
      const cosR = Math.cos(ry);
      const sinR = Math.sin(ry);
      const rows = Math.min(6, Math.floor(h / 3.2));
      for (let r = 1; r <= rows; r += 1) {
        if ((i + r) % 2 === 0) continue;
        const wy = r * 2.7;
        const lx = -w * 0.52;
        winList.push({
          x: x + lx * cosR,
          y: wy,
          z: z - lx * sinR,
          ry,
          sx: 0.08,
          sy: 0.35,
          sz: d * 0.68,
          color: litColor,
        });
      }
    }
    return { towers: out, windows: winList };
  }, [accent]);

  useEffect(() => {
    if (!winRef.current || !windows.length) return;
    windows.forEach((w, i) => {
      dummy.position.set(w.x, w.y, w.z);
      dummy.rotation.set(0, w.ry, 0);
      dummy.scale.set(w.sx, w.sy, w.sz);
      dummy.updateMatrix();
      winRef.current.setMatrixAt(i, dummy.matrix);
      winRef.current.setColorAt(i, new Color(w.color));
    });
    winRef.current.instanceMatrix.needsUpdate = true;
    if (winRef.current.instanceColor) winRef.current.instanceColor.needsUpdate = true;
  }, [windows, dummy]);

  const bodyColor = evening ? '#101624' : '#7b8ba1';

  return (
    <group>
      {towers.map((t, i) => (
        <group key={i} position={[t.x, t.h / 2 - 0.5, t.z]} rotation={[0, t.ry, 0]}>
          <mesh>
            <boxGeometry args={[t.w, t.h, t.d]} />
            <meshStandardMaterial color={bodyColor} roughness={0.55} metalness={0.42} />
          </mesh>
          {/* Stepped penthouse tier on taller towers */}
          {i % 2 === 0 && (
            <mesh position={[0, t.h / 2 + 1.1, 0]}>
              <boxGeometry args={[t.w * 0.65, 2.2, t.d * 0.65]} />
              <meshStandardMaterial color={bodyColor} roughness={0.5} metalness={0.45} />
            </mesh>
          )}
          {/* Glowing roofline crown */}
          <mesh position={[0, t.h / 2 + (i % 2 === 0 ? 2.25 : 0.08), 0]}>
            <boxGeometry args={[(i % 2 === 0 ? t.w * 0.68 : t.w + 0.1), 0.15, (i % 2 === 0 ? t.d * 0.68 : t.d + 0.1)]} />
            <meshStandardMaterial
              color={t.litColor}
              emissive={t.litColor}
              emissiveIntensity={evening ? 1.85 : 0.45}
              toneMapped={false}
            />
          </mesh>
        </group>
      ))}
      {windows.length > 0 && (
        <instancedMesh
          key={`sky_wins_${windows.length}`}
          ref={winRef}
          args={[undefined, undefined, windows.length]}
          frustumCulled={false}
        >
          <boxGeometry args={[1, 1, 1]} />
          <meshBasicMaterial
            transparent
            opacity={evening ? 0.72 : 0.22}
            toneMapped={false}
          />
        </instancedMesh>
      )}
    </group>
  );
}

// ---- Non-Square Architectural Floor Slab with optional Mezzanine Cutout --------
function buildSlabShape(width, depth, footprint = 'l_shape') {
  const hw = width / 2;
  const hd = depth / 2;
  const s = new Shape();

  if (footprint === 'curved_atrium') {
    s.absellipse(0, 0, hw * 1.02, hd * 1.02, 0, Math.PI * 2, false, 0);
    return s;
  }

  if (footprint === 'hex_island') {
    const c = Math.min(hw, hd) * 0.42;
    s.moveTo(-hw + c, -hd);
    s.lineTo(hw - c, -hd);
    s.lineTo(hw, -hd + c);
    s.lineTo(hw, hd - c);
    s.lineTo(hw - c, hd);
    s.lineTo(-hw + c, hd);
    s.lineTo(-hw, hd - c);
    s.lineTo(-hw, -hd + c);
    s.closePath();
    return s;
  }

  if (footprint === 'l_shape') {
    const nx = hw * 0.22;
    const ny = -hd * 0.18;
    s.moveTo(-hw, -hd);
    s.lineTo(hw, -hd);
    s.lineTo(hw, ny);
    s.lineTo(nx, ny);
    s.lineTo(nx, hd);
    s.lineTo(-hw, hd);
    s.closePath();
    return s;
  }

  if (footprint === 'u_shape_courtyard') {
    const nw = hw * 0.36;
    const ny = hd * 0.12;
    s.moveTo(-hw, -hd);
    s.lineTo(hw, -hd);
    s.lineTo(hw, hd);
    s.lineTo(nw, hd);
    s.lineTo(nw, ny);
    s.lineTo(-nw, ny);
    s.lineTo(-nw, hd);
    s.lineTo(-hw, hd);
    s.closePath();
    return s;
  }

  // Default beveled rectangle (terraced_rooftop / container_stack / narrow_bistro)
  const r = Math.min(1.1, Math.min(hw, hd) * 0.12);
  s.moveTo(-hw + r, -hd);
  s.lineTo(hw - r, -hd);
  s.quadraticCurveTo(hw, -hd, hw, -hd + r);
  s.lineTo(hw, hd - r);
  s.quadraticCurveTo(hw, hd, hw - r, hd);
  s.lineTo(-hw + r, hd);
  s.quadraticCurveTo(-hw, hd, -hw, hd - r);
  s.lineTo(-hw, -hd + r);
  s.quadraticCurveTo(-hw, -hd, -hw + r, -hd);
  return s;
}

function FloorSlab({
  floorInfo,
  accent = '#c9a227',
  enablePbr = true,
  enableReflections = true,
  reflectionStrength = 0.72,
  onClick,
}) {
  const {
    width,
    depth,
    shape = 'l_shape',
    y = 0,
    color = '#2a2e38',
    pattern = 'wood',
    cutout,
    level = 0,
  } = floorInfo;

  const slabDepth = level === 0 ? 0.24 : 0.22;
  const bevelT = 0.04;

  const { geom, capGeom } = useMemo(() => {
    const slab = buildSlabShape(width, depth, shape);
    if (cutout && cutout.w > 1 && cutout.d > 1) {
      const hole = new Path();
      const hx = cutout.x || 0;
      const hy = -(cutout.z || 0);
      const cw = cutout.w / 2;
      const cd = cutout.d / 2;
      hole.moveTo(hx - cw, hy - cd);
      hole.lineTo(hx + cw, hy - cd);
      hole.lineTo(hx + cw, hy + cd);
      hole.lineTo(hx - cw, hy + cd);
      hole.closePath();
      slab.holes.push(hole);
    }
    const g = new ExtrudeGeometry(slab, {
      depth: slabDepth,
      bevelEnabled: true,
      bevelThickness: bevelT,
      bevelSize: 0.04,
      bevelSegments: 2,
      curveSegments: 24,
    });
    g.rotateX(-Math.PI / 2);

    const cap = level === 0 ? new ShapeGeometry(slab, 24) : null;
    return { geom: g, capGeom: cap };
  }, [width, depth, shape, cutout, level, slabDepth]);

  useEffect(() => () => {
    geom.dispose();
    capGeom?.dispose();
  }, [geom, capGeom]);

  const pbrKind = useMemo(() => pbrKindFromFloorPattern(pattern), [pattern]);
  const floorMaps = useMemo(
    () => (enablePbr ? getPbrMaps(pbrKind, [0.35, 0.35]) : null),
    [enablePbr, pbrKind],
  );
  const floorNormalScale = useMemo(() => {
    const [nx, ny] = normalScaleForKind(pbrKind);
    return new Vector2(nx, ny);
  }, [pbrKind]);

  const isReflectiveSurface =
    level === 0 &&
    enableReflections &&
    !['carpet', 'grass', 'sand'].includes(pbrKind) &&
    capGeom;
  const isGlossyStone = ['tile', 'marble'].includes(pbrKind);

  const handleFloorPointer = onClick
    ? (e) => {
        if (e.button !== 0) return;
        e.stopPropagation();
        onClick(e.point.x, e.point.z, level);
      }
    : undefined;

  return (
    <group position={[0, y, 0]}>
      {/* Offset by -(slabDepth + bevelT) so the TOP of the slab sits at exact world y */}
      <mesh
        position={[0, -(slabDepth + bevelT), 0]}
        geometry={geom}
        receiveShadow
        castShadow={level > 0}
        onPointerDown={!isReflectiveSurface ? handleFloorPointer : undefined}
      >
        <meshStandardMaterial
          color={color}
          map={floorMaps?.map || null}
          normalMap={floorMaps?.normalMap || null}
          normalScale={floorNormalScale}
          roughnessMap={floorMaps?.roughnessMap || null}
          roughness={isGlossyStone ? 0.28 : pbrKind === 'carpet' ? 0.92 : 0.44}
          metalness={isGlossyStone ? 0.14 : 0.08}
          envMapIntensity={1.05}
        />
      </mesh>

      {/* Real-time Planar Reflection Surface (horizontal ShapeGeometry -> normal +Y) */}
      {isReflectiveSurface && (
        <mesh
          geometry={capGeom}
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, 0.002, 0]}
          receiveShadow
          onPointerDown={handleFloorPointer}
        >
          <MeshReflectorMaterial
            resolution={512}
            blur={isGlossyStone ? [260, 80] : [320, 120]}
            mixBlur={isGlossyStone ? 0.76 : 0.88}
            mixStrength={isGlossyStone ? reflectionStrength * 1.15 : reflectionStrength * 0.55}
            mirror={isGlossyStone ? 0.46 : 0.28}
            depthScale={0.22}
            minDepthThreshold={0.45}
            maxDepthThreshold={1.35}
            mixContrast={1.06}
            color={color}
            map={floorMaps?.map || null}
            normalMap={floorMaps?.normalMap || null}
            normalScale={isGlossyStone ? [0.16, 0.16] : [0.22, 0.22]}
            roughnessMap={floorMaps?.roughnessMap || null}
            roughness={isGlossyStone ? 0.24 : 0.42}
            metalness={isGlossyStone ? 0.18 : 0.1}
          />
        </mesh>
      )}

      {/* Complete 4-sided glass safety balustrade + brass stanchions around mezzanine cutout */}
      {cutout && cutout.w > 1 && cutout.d > 1 && (
        <group position={[cutout.x, 0.52, cutout.z]}>
          {/* Back & Front glass */}
          {[-cutout.d / 2, cutout.d / 2].map((zOff, idx) => (
            <group key={`fb_${idx}`} position={[0, 0, zOff]}>
              <mesh>
                <boxGeometry args={[cutout.w, 1.0, 0.05]} />
                <meshPhysicalMaterial
                  color="#bcd7e6"
                  roughness={0.06}
                  clearcoat={0.9}
                  transparent
                  opacity={0.26}
                  depthWrite={false}
                />
              </mesh>
              <mesh position={[0, 0.52, 0]}>
                <boxGeometry args={[cutout.w + 0.08, 0.05, 0.09]} />
                <meshStandardMaterial color={accent} roughness={0.25} metalness={0.88} />
              </mesh>
            </group>
          ))}
          {/* Left & Right glass */}
          {[-cutout.w / 2, cutout.w / 2].map((xOff, idx) => (
            <group key={`lr_${idx}`} position={[xOff, 0, 0]}>
              <mesh>
                <boxGeometry args={[0.05, 1.0, cutout.d]} />
                <meshPhysicalMaterial
                  color="#bcd7e6"
                  roughness={0.06}
                  clearcoat={0.9}
                  transparent
                  opacity={0.26}
                  depthWrite={false}
                />
              </mesh>
              <mesh position={[0, 0.52, 0]}>
                <boxGeometry args={[0.09, 0.05, cutout.d + 0.08]} />
                <meshStandardMaterial color={accent} roughness={0.25} metalness={0.88} />
              </mesh>
            </group>
          ))}
          {/* Corner brass stanchions */}
          {[
            [-cutout.w / 2, -cutout.d / 2],
            [cutout.w / 2, -cutout.d / 2],
            [-cutout.w / 2, cutout.d / 2],
            [cutout.w / 2, cutout.d / 2],
          ].map(([sx, sz], idx) => (
            <mesh key={`st_${idx}`} position={[sx, 0.02, sz]} castShadow>
              <cylinderGeometry args={[0.04, 0.045, 1.06, 10]} />
              <meshStandardMaterial color={accent} roughness={0.25} metalness={0.9} />
            </mesh>
          ))}
        </group>
      )}
    </group>
  );
}

// ---- Planar Reflecting Infinity Pool Water Surface ---------------------------
function ReflectingPoolSurface({ prop, reflectionStrength = 0.85 }) {
  const normalMap = useMemo(() => {
    const maps = getPbrMaps('water', [2.4, 1.4]);
    return maps?.normalMap || null;
  }, []);

  useFrame((_, delta) => {
    if (!normalMap) return;
    normalMap.offset.x = (normalMap.offset.x + delta * 0.025) % 1;
    normalMap.offset.y = (normalMap.offset.y + delta * 0.018) % 1;
  });

  const s = prop.scale?.x || 1;
  return (
    <mesh
      position={[prop.position?.x || 0, (prop.position?.y || 0) + 0.256 * s, prop.position?.z || 0]}
      rotation={[-Math.PI / 2, 0, prop.rotation?.y || 0]}
      scale={[s, s, 1]}
    >
      <planeGeometry args={[4.86, 2.46]} />
      <MeshReflectorMaterial
        resolution={256}
        blur={[120, 40]}
        mixBlur={0.42}
        mixStrength={reflectionStrength * 1.3}
        mirror={0.74}
        color="#1898c4"
        normalMap={normalMap}
        normalScale={[0.42, 0.42]}
        distortionMap={normalMap}
        distortion={0.04}
        roughness={0.08}
        metalness={0.12}
      />
    </mesh>
  );
}

// ---- Architectural Wall / Glass Curtain / Column Renderer with PBR & Mullions -
function ArchitecturalElement({ wall, enablePbr = true }) {
  const w = wall.size?.[0] || 1;
  const h = wall.size?.[1] || 3;
  const d = wall.size?.[2] || 0.2;
  const ry = wall.rotation?.y || 0;
  const px = wall.position?.x || 0;
  const py = wall.position?.y || 0;
  const pz = wall.position?.z || 0;

  const isGlass = wall.kind === 'glass' || wall.kind === 'rail';
  const isTrim = wall.kind === 'trim';
  const isCol = wall.kind === 'column';

  const pbrKind = useMemo(() => {
    if (!enablePbr || isGlass || isTrim) return null;
    if (isCol) return 'metal';
    return pbrKindFromFloorPattern(wall.pattern || 'stone');
  }, [enablePbr, isGlass, isTrim, isCol, wall.pattern]);

  const maps = useMemo(() => {
    if (!pbrKind) return null;
    const span = Math.max(w, d);
    return getPbrMaps(pbrKind, [Math.max(1, span / 2.6), Math.max(1, h / 2.6)]);
  }, [pbrKind, w, d, h]);

  const normalScale = useMemo(() => {
    if (!pbrKind) return undefined;
    const [nx, ny] = normalScaleForKind(pbrKind);
    return new Vector2(nx, ny);
  }, [pbrKind]);

  // Intermediate glass curtain mullions along wide glazed panels
  const mullions = useMemo(() => {
    if (!isGlass) return [];
    const span = Math.max(w, d);
    const count = Math.max(2, Math.floor(span / 2.1) + 1);
    const alongX = w >= d;
    const pts = [];
    for (let i = 0; i < count; i += 1) {
      const offset = -span / 2 + (i / (count - 1)) * span;
      pts.push(alongX ? [offset, 0, 0] : [0, 0, offset]);
    }
    return pts;
  }, [isGlass, w, d]);

  return (
    <group position={[px, py + h / 2, pz]} rotation={[0, ry, 0]}>
      <mesh castShadow={!isGlass && !isTrim} receiveShadow={!isTrim}>
        <boxGeometry args={[w, h, d]} />
        {isGlass ? (
          <meshPhysicalMaterial
            color={wall.color || '#bcd7e6'}
            roughness={0.06}
            metalness={0.08}
            clearcoat={0.92}
            clearcoatRoughness={0.06}
            ior={1.5}
            transparent
            opacity={0.24}
            depthWrite={false}
            envMapIntensity={1.5}
          />
        ) : (
          <meshStandardMaterial
            color={wall.color || '#2a2320'}
            map={maps?.map || null}
            normalMap={maps?.normalMap || null}
            normalScale={normalScale}
            roughnessMap={maps?.roughnessMap || null}
            roughness={isTrim ? 0.2 : isCol ? 0.3 : 0.68}
            metalness={isCol ? 0.78 : isTrim ? 0.2 : 0.12}
            emissive={isTrim ? wall.color || '#fbbf24' : '#000000'}
            emissiveIntensity={isTrim ? 1.65 : 0}
            toneMapped={!isTrim}
          />
        )}
      </mesh>

      {/* Glass curtain frames & mullions */}
      {isGlass && (
        <>
          <mesh position={[0, h / 2, 0]}>
            <boxGeometry args={[w + 0.04, 0.06, d + 0.05]} />
            <meshStandardMaterial color="#1f242e" roughness={0.3} metalness={0.8} />
          </mesh>
          <mesh position={[0, -h / 2 + 0.03, 0]}>
            <boxGeometry args={[w + 0.04, 0.06, d + 0.05]} />
            <meshStandardMaterial color="#1f242e" roughness={0.3} metalness={0.8} />
          </mesh>
          {mullions.map((mPos, idx) => (
            <mesh key={idx} position={mPos}>
              <boxGeometry args={[0.055, h, 0.09]} />
              <meshStandardMaterial color="#232833" roughness={0.32} metalness={0.78} />
            </mesh>
          ))}
        </>
      )}

      {/* Architectural skirting / baseboard on solid walls */}
      {wall.kind === 'wall' && (
        <mesh position={[0, -h / 2 + 0.06, 0]}>
          <boxGeometry args={[w + 0.02, 0.12, d + 0.03]} />
          <meshStandardMaterial color="#191d26" roughness={0.4} metalness={0.4} />
        </mesh>
      )}

      {/* Brass collar & plinth on structural columns */}
      {isCol && (
        <>
          <mesh position={[0, -h / 2 + 0.08, 0]}>
            <boxGeometry args={[w + 0.1, 0.16, d + 0.1]} />
            <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.88} />
          </mesh>
          <mesh position={[0, h / 2 - 0.08, 0]}>
            <boxGeometry args={[w + 0.1, 0.14, d + 0.1]} />
            <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.88} />
          </mesh>
        </>
      )}
    </group>
  );
}

// ---- Animated Glass Elevator Cab (3-floor venues) ------------------------------
function GlassElevatorCab({ elevator }) {
  const cabRef = useRef();
  const maxY = ((elevator?.levels?.length || 3) - 1) * (elevator?.floor_height || 4.0);
  const shaftH = maxY + 3.2;

  useFrame((state) => {
    if (!cabRef.current) return;
    const t = state.clock.elapsedTime * 0.45;
    cabRef.current.position.y = (Math.sin(t) * 0.5 + 0.5) * maxY + 1.25;
  });

  if (!elevator?.position) return null;
  return (
    <group position={[elevator.position.x, 0, elevator.position.z]}>
      {/* Back + Left + Right glass shaft walls */}
      <mesh position={[0, shaftH / 2, -1.0]}>
        <boxGeometry args={[2.0, shaftH, 0.06]} />
        <meshPhysicalMaterial color="#bcd7e6" roughness={0.06} clearcoat={0.9} transparent opacity={0.22} depthWrite={false} />
      </mesh>
      <mesh position={[-1.0, shaftH / 2, 0]}>
        <boxGeometry args={[0.06, shaftH, 2.0]} />
        <meshPhysicalMaterial color="#bcd7e6" roughness={0.06} clearcoat={0.9} transparent opacity={0.22} depthWrite={false} />
      </mesh>
      <mesh position={[1.0, shaftH / 2, 0]}>
        <boxGeometry args={[0.06, shaftH, 2.0]} />
        <meshPhysicalMaterial color="#bcd7e6" roughness={0.06} clearcoat={0.9} transparent opacity={0.22} depthWrite={false} />
      </mesh>
      {/* Shaft cap */}
      <mesh position={[0, shaftH + 0.06, 0]}>
        <boxGeometry args={[2.16, 0.14, 2.16]} />
        <meshStandardMaterial color="#181c24" roughness={0.3} metalness={0.85} />
      </mesh>
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([cx, cz], i) => (
        <mesh key={i} position={[cx, shaftH / 2, cz]}>
          <boxGeometry args={[0.09, shaftH, 0.09]} />
          <meshStandardMaterial color="#c9a227" roughness={0.24} metalness={0.9} />
        </mesh>
      ))}
      <group ref={cabRef}>
        <mesh>
          <boxGeometry args={[1.76, 2.35, 1.76]} />
          <meshPhysicalMaterial color="#bae6fd" roughness={0.06} clearcoat={0.9} transparent opacity={0.28} depthWrite={false} />
        </mesh>
        <mesh position={[0, -1.12, 0]}>
          <boxGeometry args={[1.78, 0.12, 1.78]} />
          <meshStandardMaterial color="#181c24" roughness={0.35} metalness={0.65} />
        </mesh>
        <mesh position={[0, 1.12, 0]}>
          <boxGeometry args={[1.78, 0.08, 1.78]} />
          <meshStandardMaterial color="#fff3d1" emissive="#ffd27a" emissiveIntensity={1.9} toneMapped={false} />
        </mesh>
      </group>
    </group>
  );
}

// ---- Entrance Welcome Confetti / Sparkler Burst (instanced, auto-fades) --------
function EntranceConfetti({ origin, triggerKey }) {
  const count = 90;
  const meshRef = useRef();
  const startRef = useRef(0);
  const activeRef = useRef(false);
  const clearedRef = useRef(false);
  const dummy = useMemo(() => new Object3D(), []);
  const colors = useMemo(
    () => [new Color('#fbbf24'), new Color('#fb7185'), new Color('#38bdf8'), new Color('#fef3c7'), new Color('#a855f7')],
    [],
  );

  const particles = useMemo(
    () =>
      Array.from({ length: count }, (_, i) => {
        const ang = (i / count) * Math.PI * 2 + Math.random() * 0.6;
        const speed = 1.6 + Math.random() * 3.4;
        return {
          vx: Math.cos(ang) * speed * (0.6 + Math.random() * 0.5),
          vy: 3.4 + Math.random() * 3.8,
          vz: Math.sin(ang) * speed * (0.6 + Math.random() * 0.5),
          rx: Math.random() * 6,
          ry: Math.random() * 6,
          s: 0.08 + Math.random() * 0.09,
          color: colors[i % colors.length],
        };
      }),
    [colors],
  );

  useEffect(() => {
    if (!meshRef.current) return;
    particles.forEach((p, i) => meshRef.current.setColorAt(i, p.color));
    if (meshRef.current.instanceColor) meshRef.current.instanceColor.needsUpdate = true;
  }, [particles]);

  useEffect(() => {
    if (triggerKey > 0) {
      startRef.current = performance.now();
      activeRef.current = true;
      clearedRef.current = false;
    }
  }, [triggerKey]);

  useFrame(() => {
    if (!meshRef.current) return;
    if (!activeRef.current) {
      if (!clearedRef.current) {
        dummy.scale.set(0, 0, 0);
        dummy.updateMatrix();
        for (let i = 0; i < count; i += 1) meshRef.current.setMatrixAt(i, dummy.matrix);
        meshRef.current.instanceMatrix.needsUpdate = true;
        clearedRef.current = true;
      }
      return;
    }
    const elapsed = (performance.now() - startRef.current) / 1000;
    const dur = 3.2;
    if (elapsed > dur) {
      activeRef.current = false;
      return;
    }
    const fade = Math.max(0, 1 - Math.max(0, elapsed - 1.8) / 1.4);
    for (let i = 0; i < count; i += 1) {
      const p = particles[i];
      const x = (origin?.x || 0) + p.vx * elapsed;
      const y = (origin?.y || 1.6) + 1.4 + p.vy * elapsed - 4.2 * elapsed * elapsed;
      const z = (origin?.z || 0) + p.vz * elapsed;
      dummy.position.set(x, Math.max(0.08, y), z);
      dummy.rotation.set(p.rx + elapsed * 6, p.ry + elapsed * 4, elapsed * 5);
      const sc = p.s * fade;
      dummy.scale.set(sc, sc * 0.45, sc * 1.4);
      dummy.updateMatrix();
      meshRef.current.setMatrixAt(i, dummy.matrix);
    }
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh ref={meshRef} args={[undefined, undefined, count]} frustumCulled={false}>
      <boxGeometry args={[1, 1, 1]} />
      <meshBasicMaterial toneMapped={false} />
    </instancedMesh>
  );
}

// ---- Smooth Camera Glide Rig ---------------------------------------------------
function CameraRig({ view, controlsRef, follow }) {
  const { camera } = useThree();
  const goalPos = useRef(null);
  const goalTarget = useRef(null);
  const userDragging = useRef(false);

  useEffect(() => {
    const controls = controlsRef.current;
    if (!controls) return undefined;
    const onStart = () => {
      userDragging.current = true;
      goalPos.current = null;
      goalTarget.current = null;
    };
    const onEnd = () => {
      userDragging.current = false;
    };
    controls.addEventListener('start', onStart);
    controls.addEventListener('end', onEnd);
    return () => {
      controls.removeEventListener('start', onStart);
      controls.removeEventListener('end', onEnd);
    };
  }, [controlsRef]);

  useEffect(() => {
    if (view?.position && view?.target) {
      goalPos.current = new Vector3(view.position[0], view.position[1], view.position[2]);
      goalTarget.current = new Vector3(view.target[0], view.target[1], view.target[2]);
    } else {
      goalPos.current = null;
      goalTarget.current = null;
    }
  }, [view]);

  useFrame((_, delta) => {
    const controls = controlsRef.current;
    if (!controls || userDragging.current) return;
    const alpha = Math.min(1, delta * 3.8);

    if (goalPos.current && goalTarget.current) {
      camera.position.lerp(goalPos.current, alpha);
      controls.target.lerp(goalTarget.current, alpha);
      controls.update();
      if (camera.position.distanceTo(goalPos.current) < 0.08) {
        goalPos.current = null;
        goalTarget.current = null;
      }
    } else if (follow) {
      const target = new Vector3(follow.x || 0, (follow.y || 0) + 1.0, follow.z || 0);
      controls.target.lerp(target, alpha);
      controls.update();
    }
  });

  return null;
}

// ---- Named Animated NPCs -------------------------------------------------------
function NpcFigure({ recipe, npc, animate, showName, enablePbr = true }) {
  const ref = useRef();
  const phase = useMemo(() => (npc.id || '').length * 0.7, [npc.id]);
  const baseY = npc.position?.y || 0;

  useFrame((state) => {
    if (!ref.current || !animate) return;
    const t = state.clock.elapsedTime + phase;
    if (npc.animation === 'greeting') {
      ref.current.rotation.y = (npc.rotation?.y || 0) + Math.sin(t * 1.8) * 0.16;
      ref.current.position.y = baseY + Math.sin(t * 2.1) * 0.02;
    } else if (npc.animation === 'serving' || npc.animation === 'vibing') {
      ref.current.position.y = baseY + Math.abs(Math.sin(t * 2.8)) * 0.032;
      ref.current.rotation.y = (npc.rotation?.y || 0) + Math.sin(t * 1.1) * 0.08;
    } else if (npc.animation === 'pouring') {
      ref.current.rotation.z = Math.sin(t * 2) * 0.055;
      ref.current.position.y = baseY + Math.sin(t * 1.5) * 0.012;
    } else {
      ref.current.position.y = baseY + Math.sin(t * 1.5) * 0.014;
    }
  });

  const label = npc.name || (npc.role === 'receptionist' ? 'Reception' : null);

  return (
    <group
      ref={ref}
      position={[npc.position?.x || 0, baseY, npc.position?.z || 0]}
      rotation={[0, npc.rotation?.y || 0, 0]}
    >
      <PropMesh recipe={recipe} enablePbr={enablePbr} />
      {showName && label && (
        <Html center position={[0, 1.85, 0]} distanceFactor={15} zIndexRange={[18, 0]}>
          <div className="pointer-events-none whitespace-nowrap rounded-full border border-white/20 bg-slate-950/80 px-2.5 py-0.5 text-[10px] font-medium text-amber-200 shadow-lg backdrop-blur">
            {label}
          </div>
        </Html>
      )}
    </group>
  );
}

// ---- Interactive 3D Table (PBR Marble / Wood top + Crisp Status Halo) --------
function SceneTable({
  table,
  status,
  marker,
  highlight,
  showLabel,
  evening = true,
  enablePbr = true,
  onSelect,
}) {
  const meta = SCENE_TABLE_STATUS[status] || SCENE_TABLE_STATUS.free;
  const statusColor = highlight ? '#fb923c' : meta.color;
  const isRound = table.shape !== 'rect';
  const isSquare = table.shape === 'square';
  const radius = isRound ? (isSquare ? 0.68 : 0.72) : 0.78;
  const h = 0.74;
  const markerRecipe = marker ? MARKER_RECIPE[marker] : null;
  const floorY = table.position?.y || 0;

  // Alternate marble / warm walnut look deterministically so dining tables look realistic
  const isMarbleTop = useMemo(() => {
    const num = parseInt(String(table.label || '').replace(/\D/g, ''), 10);
    return Number.isFinite(num) ? num % 2 === 1 : true;
  }, [table.label]);

  const topKind = isMarbleTop ? 'marble' : 'wood';
  const topColor = isMarbleTop ? '#ede8df' : '#7b5233';
  const topMaps = useMemo(
    () => (enablePbr ? getPbrMaps(topKind, [1, 1]) : null),
    [enablePbr, topKind],
  );
  const metalMaps = useMemo(() => (enablePbr ? getPbrMaps('metal', [1, 1]) : null), [enablePbr]);
  const topNormalScale = useMemo(() => {
    const [nx, ny] = normalScaleForKind(topKind);
    return new Vector2(nx, ny);
  }, [topKind]);

  return (
    <group
      position={[table.position?.x || 0, floorY, table.position?.z || 0]}
      rotation={[table.rotation?.x || 0, table.rotation?.y || 0, table.rotation?.z || 0]}
      onPointerDown={
        onSelect
          ? (e) => {
              e.stopPropagation();
              onSelect(table.id);
            }
          : undefined
      }
    >
      {/* Realistic PBR Marble / Walnut Tabletop */}
      {isRound ? (
        <>
          <mesh position={[0, h - 0.02, 0]} castShadow receiveShadow>
            <cylinderGeometry args={[radius, radius, 0.065, 32]} />
            <meshStandardMaterial
              color={topColor}
              map={topMaps?.map || null}
              normalMap={topMaps?.normalMap || null}
              normalScale={topNormalScale}
              roughnessMap={topMaps?.roughnessMap || null}
              roughness={isMarbleTop ? 0.24 : 0.42}
              metalness={isMarbleTop ? 0.06 : 0.04}
              envMapIntensity={1.15}
            />
          </mesh>
          {/* Brushed brass tabletop edge trim */}
          <mesh position={[0, h - 0.032, 0]}>
            <cylinderGeometry args={[radius + 0.012, radius + 0.012, 0.022, 32]} />
            <meshStandardMaterial
              color="#c9a227"
              roughnessMap={metalMaps?.roughnessMap || null}
              roughness={0.28}
              metalness={0.88}
            />
          </mesh>
        </>
      ) : (
        <>
          <RoundedBox args={[1.3, 0.075, 0.96]} radius={0.035} position={[0, h - 0.02, 0]} castShadow receiveShadow>
            <meshStandardMaterial
              color={topColor}
              map={topMaps?.map || null}
              normalMap={topMaps?.normalMap || null}
              normalScale={topNormalScale}
              roughnessMap={topMaps?.roughnessMap || null}
              roughness={isMarbleTop ? 0.24 : 0.42}
              metalness={isMarbleTop ? 0.06 : 0.04}
              envMapIntensity={1.15}
            />
          </RoundedBox>
          <mesh position={[0, h - 0.038, 0]}>
            <boxGeometry args={[1.32, 0.02, 0.98]} />
            <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.88} />
          </mesh>
        </>
      )}

      {/* Cast iron pedestal + brass plinth */}
      <mesh position={[0, (h - 0.06) / 2, 0]} castShadow>
        <cylinderGeometry args={[0.065, 0.09, h - 0.06, 14]} />
        <meshStandardMaterial color="#1f242c" roughness={0.35} metalness={0.78} />
      </mesh>
      <mesh position={[0, 0.028, 0]}>
        <cylinderGeometry args={[0.32, 0.36, 0.048, 20]} />
        <meshStandardMaterial
          color="#c9a227"
          roughnessMap={metalMaps?.roughnessMap || null}
          roughness={0.26}
          metalness={0.88}
        />
      </mesh>

      {/* Subtle status LED under-rim beacon + unmistakable floor status glow ring */}
      <mesh position={[0, h - 0.06, 0]}>
        <cylinderGeometry args={[isRound ? radius * 0.72 : 0.44, isRound ? radius * 0.72 : 0.44, 0.014, 24]} />
        <meshStandardMaterial
          color={statusColor}
          emissive={statusColor}
          emissiveIntensity={highlight ? 2.1 : evening ? 1.35 : 0.85}
          toneMapped={false}
        />
      </mesh>
      <mesh position={[0, 0.008, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[radius + 0.1, radius + 0.21, 32]} />
        <meshBasicMaterial
          color={statusColor}
          transparent
          opacity={highlight ? 0.95 : status === 'free' ? 0.62 : 0.42}
          toneMapped={false}
        />
      </mesh>

      {markerRecipe && (
        <group position={[0, h, 0]}>
          <PropMesh recipe={markerRecipe} enablePbr={enablePbr} />
        </group>
      )}
      {showLabel && (
        <Html center position={[0, h + 0.58, 0]} distanceFactor={14} zIndexRange={[16, 0]}>
          <div
            className={[
              'pointer-events-none whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-semibold shadow-md backdrop-blur',
              highlight
                ? 'bg-orange-500 text-white ring-2 ring-orange-200'
                : status === 'free'
                  ? 'bg-emerald-950/85 text-emerald-200 ring-1 ring-emerald-400/50'
                  : 'bg-slate-950/80 text-slate-200 ring-1 ring-white/15',
            ].join(' ')}
          >
            {table.label}
            {table.seats ? ` · ${table.seats}p` : ''}
          </div>
        </Html>
      )}
    </group>
  );
}

function GuestAvatar({ avatar, recipe, enablePbr = true }) {
  const ref = useRef();
  const prevPos = useRef({ x: 0, z: 0 });
  const heading = useRef(Math.PI);

  useFrame((state, delta) => {
    if (!ref.current || !avatar) return;
    const dx = (avatar.x || 0) - prevPos.current.x;
    const dz = (avatar.z || 0) - prevPos.current.z;
    const moving = Math.hypot(dx, dz) > 0.004;
    if (moving) {
      heading.current = Math.atan2(dx, dz);
      prevPos.current = { x: avatar.x || 0, z: avatar.z || 0 };
    }
    const targetYaw = avatar.ry ?? heading.current;
    // Shortest-path smooth yaw interpolation
    let diff = targetYaw - ref.current.rotation.y;
    while (diff > Math.PI) diff -= Math.PI * 2;
    while (diff < -Math.PI) diff += Math.PI * 2;
    ref.current.rotation.y += diff * Math.min(1, delta * 10);

    const baseY = avatar.y || 0;
    ref.current.position.set(
      avatar.x || 0,
      baseY + (moving ? Math.abs(Math.sin(state.clock.elapsedTime * 10)) * 0.075 : Math.sin(state.clock.elapsedTime * 2) * 0.015),
      avatar.z || 0,
    );
  });

  if (!avatar) return null;
  return (
    <group ref={ref} position={[avatar.x || 0, avatar.y || 0, avatar.z || 0]}>
      <PropMesh recipe={recipe} enablePbr={enablePbr} />
      <mesh position={[0, 0.012, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.32, 0.44, 24]} />
        <meshBasicMaterial color="#fb923c" transparent opacity={0.9} toneMapped={false} />
      </mesh>
      <Html center position={[0, 1.85, 0]} distanceFactor={14} zIndexRange={[20, 0]}>
        <div className="pointer-events-none whitespace-nowrap rounded-full bg-orange-500 px-2 py-0.5 text-[10px] font-bold text-white shadow">
          You
        </div>
      </Html>
    </group>
  );
}

// ---- 2D fallback canvas ---------------------------------------------------------
function Scene2D({ scene, statusById, highlightTableId, markerTableIds, activeFloor, className, style }) {
  const canvasRef = useRef(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    const filtered =
      activeFloor === 'all' || activeFloor == null
        ? scene
        : {
            ...scene,
            tables: (scene.tables || []).filter((t) => (t.floor_level ?? 0) === activeFloor),
            props: (scene.props || []).filter((p) => (p.floor_level ?? 0) === activeFloor),
          };
    const render = () =>
      drawScene2D(ctx, canvas, filtered, { statusById, highlightTableId, markerTableIds });
    render();
    window.addEventListener('resize', render);
    return () => window.removeEventListener('resize', render);
  }, [scene, statusById, highlightTableId, markerTableIds, activeFloor]);
  return (
    <div className={className} style={style}>
      <canvas ref={canvasRef} className="h-full w-full" style={{ background: '#0f172a' }} />
    </div>
  );
}

export default function SceneRenderer({
  scene: rawScene,
  statusById = {},
  highlightTableId = null,
  markerTableIds = [],
  showLabels = false,
  showZones = false,
  showNpcNames = true,
  interactive = true,
  animateNpcs = true,
  viewPreset = null,
  avatar = null,
  followCamera = false,
  activeFloor = 'all',
  celebrateKey = 0,
  lightingOverride = null,
  graphicsSettings = null,
  className = '',
  style,
  onTableSelect,
  onGroundClick,
}) {
  const [lost, setLost] = useState(false);
  const controlsRef = useRef(null);

  const gfx = useMemo(
    () => ({ ...DEFAULT_GRAPHICS_SETTINGS, ...(graphicsSettings || {}) }),
    [graphicsSettings],
  );

  // Unwrap stored slot docs ({ id, slot, scene: {…} }) cleanly.
  const scene =
    rawScene && !(rawScene.props || rawScene.tables || rawScene.npcs || rawScene.catalog)
      ? rawScene.scene || rawScene
      : rawScene;

  const lightingKey = lightingOverride || scene?.lighting || 'warm_evening';
  const preset =
    (lightingOverride && LIGHTING_PRESETS[lightingOverride]) ||
    LIGHTING_PRESETS[lightingKey] ||
    scene?.lighting_values ||
    LIGHTING_PRESETS.warm_evening;
  const atmo = SCENE_ATMOSPHERE[lightingKey] || SCENE_ATMOSPHERE.warm_evening;
  const bg = lightingOverride ? preset.background : (scene?.background || preset.background);
  const groundColor = scene?.ground?.color || '#2a2e38';
  const catalog = scene?.catalog || {};
  const isEvening = preset.mode === 'evening';
  const accent = scene?.zones?.[0]?.color || '#fbbf24';

  const floorVisible = useCallback(
    (lvl = 0) => activeFloor === 'all' || activeFloor == null || lvl <= Number(activeFloor),
    [activeFloor],
  );

  const floorLevels = useMemo(() => {
    if (Array.isArray(scene?.floors) && scene.floors.length) return scene.floors;
    const [w, d] = scene?.ground?.size || [20, 20];
    return [
      {
        level: 0,
        name: 'Ground Floor',
        y: 0,
        width: w,
        depth: d,
        shape: scene?.ground?.shape || scene?.footprint || 'l_shape',
        color: groundColor,
        pattern: scene?.ground?.pattern || 'wood',
      },
    ];
  }, [scene, groundColor]);

  const visibleFloors = useMemo(() => floorLevels.filter((f) => floorVisible(f.level)), [floorLevels, floorVisible]);

  const grouped = useMemo(() => {
    const map = new Map();
    (scene?.props || [])
      .filter((p) => floorVisible(p.floor_level ?? 0))
      .forEach((p) => {
        const id = p.prop_id;
        if (!id) return;
        if (!map.has(id)) map.set(id, []);
        map.get(id).push({
          x: p.position?.x || 0,
          y: p.position?.y || 0,
          z: p.position?.z || 0,
          ry: p.rotation?.y || 0,
          s: p.scale?.x || 1,
        });
      });
    return Array.from(map.entries()).map(([propId, transforms]) => ({ propId, transforms }));
  }, [scene?.props, floorVisible]);

  const infinityPools = useMemo(
    () =>
      (scene?.props || []).filter(
        (p) => p.prop_id === 'infinity_pool_edge' && floorVisible(p.floor_level ?? 0),
      ),
    [scene?.props, floorVisible],
  );

  const visibleTables = useMemo(
    () => (scene?.tables || []).filter((t) => floorVisible(t.floor_level ?? 0)),
    [scene?.tables, floorVisible],
  );

  const tablesById = useMemo(() => {
    const m = new Map();
    (scene?.tables || []).forEach((t) => m.set(t.id, t));
    return m;
  }, [scene?.tables]);

  const chairTransforms = useMemo(() => {
    const out = [];
    visibleTables.forEach((t) => out.push(...seatPlacesForTable(t)));
    return out;
  }, [visibleTables]);

  // Auto-orient seated guest figures toward their assigned table center.
  const guestFigures = useMemo(
    () =>
      (scene?.npcs || [])
        .filter((n) => ((n.station || '').startsWith('table:') || n.role === 'guest') && floorVisible(n.floor_level ?? 0))
        .map((n) => {
          const nx = n.position?.x || 0;
          const nz = n.position?.z || 0;
          let ry = n.rotation?.y || 0;
          const station = String(n.station || '');
          if (station.startsWith('table:')) {
            const tbl = tablesById.get(station.slice(6));
            if (tbl?.position) {
              ry = Math.atan2((tbl.position.x || 0) - nx, (tbl.position.z || 0) - nz);
            }
          }
          return { x: nx, y: n.position?.y || 0, z: nz, ry, s: 1 };
        }),
    [scene?.npcs, floorVisible, tablesById],
  );

  const npcs = useMemo(
    () => (scene?.npcs || []).filter((n) => !(n.station || '').startsWith('table:') && floorVisible(n.floor_level ?? 0)),
    [scene?.npcs, floorVisible],
  );

  // Filter legacy overhanging rectangular side walls on curved/hex slabs so they don't float in mid-air
  const visibleWalls = useMemo(() => {
    const fp = scene?.footprint || scene?.ground?.shape || 'l_shape';
    return (scene?.walls || []).filter((w) => {
      if (!floorVisible(w.floor_level ?? 0)) return false;
      if ((fp === 'curved_atrium' || fp === 'hex_island') && /^l\d+_wall_(left|right)$/.test(w.id || '')) {
        return false;
      }
      return true;
    });
  }, [scene?.walls, scene?.footprint, scene?.ground?.shape, floorVisible]);

  const visibleStairs = useMemo(
    () => (scene?.stairs || []).filter((s) => floorVisible(s.from_level ?? 0) && floorVisible(s.to_level ?? 1)),
    [scene?.stairs, floorVisible],
  );

  const hasReceptionProp = useMemo(
    () => (scene?.props || []).some((p) => p.prop_id === 'luxury_reception_desk' || p.prop_id === 'reception_desk'),
    [scene?.props],
  );

  const [worldW, worldD] = scene?.ground?.size || [20, 20];

  const plazaMaps = useMemo(
    () => (gfx.pbrTextures ? getPbrMaps('plaza', [18, 18]) : null),
    [gfx.pbrTextures],
  );
  const walkwayMaps = useMemo(
    () => (gfx.pbrTextures ? getPbrMaps('stone', [2, 3]) : null),
    [gfx.pbrTextures],
  );
  const plazaNormalScale = useMemo(() => new Vector2(0.45, 0.45), []);

  const onCreated = useCallback(({ gl }) => {
    gl.shadowMap.enabled = true;
    gl.shadowMap.type = PCFSoftShadowMap;
    const canvas = gl.domElement;
    const handleLost = (e) => {
      e.preventDefault();
      setLost(true);
    };
    canvas.addEventListener('webglcontextlost', handleLost, false);
  }, []);

  useEffect(() => {
    registerCompressedLoaders();
  }, []);

  const webglOk = useMemo(() => hasWebGL(), []);

  if (!scene) return null;
  if (lost || !webglOk) {
    return (
      <Scene2D
        scene={scene}
        statusById={statusById}
        highlightTableId={highlightTableId}
        markerTableIds={markerTableIds}
        activeFloor={activeFloor}
        className={className}
        style={style}
      />
    );
  }

  return (
    <div className={className} style={style}>
      <Canvas
        shadows
        dpr={[1, 1.5]}
        camera={{ position: [worldW * 0.55, 11 + floorLevels.length * 2.4, worldD * 0.92 + 7], fov: 44 }}
        onCreated={onCreated}
        gl={{ antialias: true, powerPreference: 'high-performance' }}
      >
        <color attach="background" args={[bg]} />
        <SkyDome
          topColor={preset.sky_top || '#0b1224'}
          bottomColor={preset.sky_bottom || '#25304d'}
          sunColor={preset.color || '#fbbf24'}
          sunDirection={atmo.sunDirection}
          evening={isEvening}
        />
        {preset.fog && <fog attach="fog" args={[bg, preset.fog_near || 32, preset.fog_far || 92]} />}

        {/* Layered Architectural Lighting Rig */}
        <ambientLight intensity={preset.ambient ?? 0.55} />
        <hemisphereLight args={[preset.sky_top || '#cfe8ff', groundColor, (preset.ambient ?? 0.55) * 0.85]} />
        <directionalLight
          position={[14, 24, 16]}
          intensity={preset.sun ?? 0.95}
          color={preset.color || '#fff4e0'}
          castShadow
          shadow-bias={-0.0003}
          shadow-normalBias={0.025}
          shadow-mapSize-width={2048}
          shadow-mapSize-height={2048}
          shadow-camera-near={1}
          shadow-camera-far={85}
          shadow-camera-left={-30}
          shadow-camera-right={30}
          shadow-camera-top={30}
          shadow-camera-bottom={-30}
        />
        {/* Entry threshold warm welcome light */}
        <pointLight
          position={[scene.entry?.position?.x || 0, 3.6, (scene.entry?.position?.z || worldD / 2) + 2.2]}
          intensity={isEvening ? 1.7 : 0.55}
          distance={18}
          decay={2}
          color="#ffd27a"
        />
        {/* Reception warm task light */}
        {scene.reception?.position && (
          <pointLight
            position={[scene.reception.position.x, 2.8, scene.reception.position.z]}
            intensity={isEvening ? 1.45 : 0.45}
            distance={12}
            decay={2}
            color="#ffe0a3"
          />
        )}
        {isEvening && (
          <>
            <pointLight position={[-worldW / 3, 4.8, -worldD / 3]} intensity={1.35} distance={24} decay={2} color={preset.color || '#fbbf24'} />
            <pointLight position={[worldW / 3, 4.8, worldD / 4]} intensity={0.95} distance={22} decay={2} color="#38bdf8" />
          </>
        )}

        <Environment key={lightingKey} resolution={128} frames={1}>
          <Lightformer intensity={isEvening ? 0.65 : 1.45} position={[0, 8, -10]} scale={[18, 8, 1]} color={isEvening ? '#cbd5e1' : '#ffffff'} />
          <Lightformer intensity={isEvening ? 1.05 : 1.0} position={[-8, 5, 5]} scale={[10, 10, 1]} color={preset.color || '#fbbf24'} />
          <Lightformer intensity={0.7} position={[8, 4, -5]} rotation-y={-Math.PI / 2} scale={[10, 10, 1]} color={preset.sky_top || '#7dd3fc'} />
          <Lightformer intensity={0.4} position={[0, -5, 0]} rotation-x={Math.PI / 2} scale={[18, 18, 1]} color={groundColor} />
        </Environment>

        {/* Distant Metro Skyline Silhouettes */}
        <MetroSkyline evening={isEvening} accent={accent} />

        {/* Exterior Plaza / Street Approach Ground Plane with Ashlar Stone PBR */}
        <mesh
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, -0.282, 2]}
          receiveShadow
          onPointerDown={
            onGroundClick
              ? (e) => {
                  if (e.button !== 0) return;
                  e.stopPropagation();
                  onGroundClick(e.point.x, e.point.z, 0);
                }
              : undefined
          }
        >
          <planeGeometry args={[92, 92]} />
          <meshStandardMaterial
            color={isEvening ? '#181e2a' : '#8d96a3'}
            map={plazaMaps?.map || null}
            normalMap={plazaMaps?.normalMap || null}
            normalScale={plazaNormalScale}
            roughnessMap={plazaMaps?.roughnessMap || null}
            roughness={0.76}
            metalness={0.1}
          />
        </mesh>

        {/* Illuminated Entry Walkway from street plaza -> doorway */}
        <group position={[0, -0.26, worldD / 2 + 3.2]}>
          <mesh receiveShadow>
            <boxGeometry args={[3.4, 0.04, 6.2]} />
            <meshStandardMaterial
              color={isEvening ? '#252b3b' : '#d8d0c4'}
              map={walkwayMaps?.map || null}
              normalMap={walkwayMaps?.normalMap || null}
              roughness={0.42}
              metalness={0.12}
            />
          </mesh>
          <mesh position={[-1.65, 0.03, 0]}>
            <boxGeometry args={[0.07, 0.03, 6.1]} />
            <meshStandardMaterial color="#ffe196" emissive="#ffd27a" emissiveIntensity={1.8} toneMapped={false} />
          </mesh>
          <mesh position={[1.65, 0.03, 0]}>
            <boxGeometry args={[0.07, 0.03, 6.1]} />
            <meshStandardMaterial color="#ffe196" emissive="#ffd27a" emissiveIntensity={1.8} toneMapped={false} />
          </mesh>
        </group>

        {/* Grounded Contact Shadows sitting right on the Ground floor surface */}
        <ContactShadows
          position={[0, 0.004, 0]}
          scale={Math.max(worldW, worldD) * 1.45}
          resolution={512}
          blur={2.1}
          far={4.5}
          opacity={isEvening ? 0.52 : 0.36}
          frames={1}
        />

        {/* Multi-Floor Non-Square Slabs + Planar Ground Reflections */}
        {visibleFloors.map((f) => (
          <FloorSlab
            key={`floor_${f.level}`}
            floorInfo={f}
            accent={accent}
            enablePbr={gfx.pbrTextures}
            enableReflections={gfx.reflections}
            reflectionStrength={atmo.reflectionStrength}
            onClick={onGroundClick}
          />
        ))}

        {/* Reflecting Infinity Pool Planar Water Surfaces */}
        {gfx.reflections &&
          infinityPools.map((pool, idx) => (
            <ReflectingPoolSurface
              key={pool.id || `pool_${idx}`}
              prop={pool}
              reflectionStrength={atmo.reflectionStrength}
            />
          ))}

        {/* Architectural Walls, Glass Balustrades, Columns & Fascia Trim */}
        {visibleWalls.map((w) => (
          <ArchitecturalElement key={w.id} wall={w} enablePbr={gfx.pbrTextures} />
        ))}

        {/* Optional Zone Overlay */}
        {showZones &&
          (scene.zones || []).map((z) => (
            <mesh key={z.id} rotation={[-Math.PI / 2, 0, 0]} position={[z.bounds?.x || 0, 0.015, z.bounds?.z || 0]}>
              <planeGeometry args={[z.bounds?.w || 3, z.bounds?.d || 3]} />
              <meshBasicMaterial color={z.color || '#f59e0b'} transparent opacity={0.14} />
            </mesh>
          ))}

        {/* Working Staircases */}
        {visibleStairs.map((st) => {
          const recipe = catalog[st.prop_id] || catalog.glass_staircase_modern;
          if (!recipe) return null;
          return (
            <PropMesh
              key={st.id}
              recipe={recipe}
              position={[st.position?.x || 0, st.position?.y || 0, st.position?.z || 0]}
              rotation={[st.rotation?.x || 0, st.rotation?.y || 0, st.rotation?.z || 0]}
              enablePbr={gfx.pbrTextures}
            />
          );
        })}

        {/* Glass Elevator Shaft (3-floor venues) */}
        {scene.elevator && activeFloor === 'all' && <GlassElevatorCab elevator={scene.elevator} />}

        {/* Props (instanced per prop id) */}
        {grouped.map(({ propId, transforms }) => {
          const recipe = catalog[propId];
          if (!recipe) return null;
          if (!gfx.instancing) {
            return transforms.map((t, idx) => (
              <PropMesh
                key={`${propId}_${idx}`}
                recipe={recipe}
                position={[t.x, t.y, t.z]}
                rotation={[0, t.ry, 0]}
                scale={t.s}
                enablePbr={gfx.pbrTextures}
              />
            ));
          }
          return (
            <InstancedPropGroup
              key={propId}
              recipe={recipe}
              transforms={transforms}
              enablePbr={gfx.pbrTextures}
            />
          );
        })}

        {/* Sculpted Reception Desk fallback (for legacy saved scenes) */}
        {scene.reception?.position && !hasReceptionProp && (
          <PropMesh
            recipe={catalog.luxury_reception_desk || FALLBACK_RECEPTION_RECIPE}
            position={[scene.reception.position.x, scene.reception.position.y || 0, scene.reception.position.z]}
            rotation={[0, scene.reception.rotation?.y || 0.32, 0]}
            enablePbr={gfx.pbrTextures}
          />
        )}

        {/* Entry Threshold Glow Ring */}
        {scene.entry?.position && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[scene.entry.position.x, 0.01, scene.entry.position.z]}>
            <ringGeometry args={[0.55, 0.85, 32]} />
            <meshBasicMaterial color="#22c55e" transparent opacity={0.75} toneMapped={false} />
          </mesh>
        )}

        {/* Entrance Welcome Celebration Confetti */}
        <EntranceConfetti origin={scene.entry?.position} triggerKey={celebrateKey} />

        {/* Chairs (single instanced draw call, properly facing inward) */}
        {chairTransforms.length > 0 && (
          <InstancedPropGroup recipe={CHAIR_RECIPE} transforms={chairTransforms} enablePbr={gfx.pbrTextures} />
        )}

        {/* Procedural Instanced Tableware (plates, cutlery, glassware, glowing votives) */}
        {gfx.instancing && visibleTables.length > 0 && (
          <InstancedTableware
            tables={visibleTables}
            markerTableIds={markerTableIds}
            evening={isEvening || lightingKey === 'golden_hour'}
            enablePbr={gfx.pbrTextures}
          />
        )}

        {/* Procedural Instanced Architectural & Plaza Details (bollards, downlights, curb stones) */}
        {gfx.instancing && (
          <InstancedEnvironmentDetails
            worldW={worldW}
            worldD={worldD}
            visibleFloors={visibleFloors}
            evening={isEvening}
            accent={accent}
            enablePbr={gfx.pbrTextures}
          />
        )}

        {/* Seated Ambient Guests */}
        {guestFigures.length > 0 && catalog.npc_guest_seated && (
          <InstancedPropGroup recipe={catalog.npc_guest_seated} transforms={guestFigures} enablePbr={gfx.pbrTextures} />
        )}

        {/* Interactive Tables */}
        {visibleTables.map((t) => (
          <SceneTable
            key={t.id}
            table={t}
            status={statusById[t.id] || 'free'}
            marker={markerTableIds.includes(t.id) ? (t.marker || 'candle') : null}
            highlight={highlightTableId === t.id}
            showLabel={showLabels}
            evening={isEvening}
            enablePbr={gfx.pbrTextures}
            onSelect={onTableSelect}
          />
        ))}

        {/* Named Animated NPCs */}
        {npcs.map((npc) => {
          const recipe = catalog[npc.prop_id];
          if (!recipe) return null;
          return (
            <NpcFigure
              key={npc.id}
              recipe={recipe}
              npc={npc}
              animate={animateNpcs}
              showName={showNpcNames}
              enablePbr={gfx.pbrTextures}
            />
          );
        })}

        {/* Interactive Guest Walkthrough Avatar */}
        <GuestAvatar avatar={avatar} recipe={catalog.npc_waiter || catalog.npc_guest_seated} enablePbr={gfx.pbrTextures} />

        {/* Volumetric Light Cones & God-Ray Shafts */}
        {gfx.volumetrics && (
          <VolumetricLights scene={scene} lightingKey={lightingKey} activeFloor={activeFloor} />
        )}

        {/* Instanced Atmospheric Motes / Club Sparkle / Rain Streaks */}
        {gfx.particles && (
          <AtmosphericParticles
            mode={atmo.particleMode}
            color={atmo.particleColor}
            worldW={worldW}
            worldD={worldD}
            floorsCount={floorLevels.length}
          />
        )}

        <OrbitControls
          ref={controlsRef}
          enabled={interactive}
          enablePan
          enableDamping
          dampingFactor={0.07}
          maxPolarAngle={Math.PI / 2.08}
          minDistance={3.5}
          maxDistance={65}
          target={[0, 1.2, 0]}
        />
        <AdaptiveDpr pixelated />
        <CameraRig view={viewPreset} controlsRef={controlsRef} follow={followCamera ? avatar : null} />

        {/* HDR Emissive Bloom + Cinematic Color Grading + ACES OutputPass */}
        {(gfx.bloom || gfx.colorGrading) && (
          <PostEffects
            lightingKey={lightingKey}
            enableBloom={gfx.bloom}
            enableColorGrading={gfx.colorGrading}
          />
        )}
      </Canvas>
    </div>
  );
}
