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
} from '@react-three/drei';
import {
  Color,
  ExtrudeGeometry,
  Matrix4,
  Object3D,
  Path,
  Quaternion,
  ShaderMaterial,
  Shape,
  Vector3,
  BackSide,
  Euler,
} from 'three';

import { PropMesh, InstancedPropGroup } from './PropMesh';
import {
  LIGHTING_PRESETS,
  SCENE_TABLE_STATUS,
  drawScene2D,
  hasWebGL,
} from './sceneUtils';
import { registerCompressedLoaders } from './assetLoader';

// Shared sculpted chair recipe (replaces plain boxy chairs around tables).
const CHAIR_RECIPE = {
  id: 'chair_inline',
  parts: [
    { shape: 'extrude', size: [0.46, 0.07, 0.44], pos: [0, 0.46, 0], color: '#e6ddd0', rough: 0.72, metal: 0.05, opacity: 1 },
    { shape: 'extrude', size: [0.46, 0.42, 0.07], pos: [0, 0.72, -0.19], color: '#2b313c', rough: 0.65, metal: 0.1, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [0.18, 0.22, 0.18], color: '#c9a227', rough: 0.3, metal: 0.85, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [-0.18, 0.22, 0.18], color: '#c9a227', rough: 0.3, metal: 0.85, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [0.18, 0.22, -0.18], color: '#c9a227', rough: 0.3, metal: 0.85, opacity: 1 },
    { shape: 'cylinder', size: [0.018, 0.014, 0.45], pos: [-0.18, 0.22, -0.18], color: '#c9a227', rough: 0.3, metal: 0.85, opacity: 1 },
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
      { shape: 'cylinder', size: [0.06, 0.05, 0.3], pos: [0, 0.9, 0], color: '#c9a227', rough: 0.4, metal: 0.6, opacity: 1 },
      { shape: 'sphere', size: [0.12, 0.12, 0.12], pos: [0, 1.1, 0], color: '#e56b8a', rough: 0.7, metal: 0, opacity: 1 },
    ],
  },
  cake: {
    parts: [
      { shape: 'cylinder', size: [0.14, 0.14, 0.12], pos: [0, 0.82, 0], color: '#f6c9d6', rough: 0.7, metal: 0, opacity: 1 },
      { shape: 'cylinder', size: [0.02, 0.02, 0.14], pos: [0, 0.94, 0], color: '#22d3ee', rough: 0.4, metal: 0, opacity: 1, emissive: '#22d3ee' },
    ],
  },
};

// ---- Procedural Twilight / Golden-Hour Sky Dome --------------------------------
function SkyDome({ topColor = '#0b1224', bottomColor = '#25304d' }) {
  const mat = useMemo(
    () =>
      new ShaderMaterial({
        side: BackSide,
        depthWrite: false,
        uniforms: {
          uTop: { value: new Color(topColor) },
          uBottom: { value: new Color(bottomColor) },
        },
        vertexShader: `
          varying vec3 vWorldPos;
          void main() {
            vec4 wp = modelMatrix * vec4(position, 1.0);
            vWorldPos = wp.xyz;
            gl_Position = projectionMatrix * viewMatrix * wp;
          }
        `,
        fragmentShader: `
          uniform vec3 uTop;
          uniform vec3 uBottom;
          varying vec3 vWorldPos;
          void main() {
            float h = normalize(vWorldPos).y;
            float t = clamp(pow(max(h, 0.0), 0.6), 0.0, 1.0);
            gl_FragColor = vec4(mix(uBottom, uTop, t), 1.0);
          }
        `,
      }),
    [],
  );

  useEffect(() => {
    mat.uniforms.uTop.value.set(topColor);
    mat.uniforms.uBottom.value.set(bottomColor);
  }, [mat, topColor, bottomColor]);

  useEffect(() => () => mat.dispose(), [mat]);

  return (
    <mesh material={mat} renderOrder={-10}>
      <sphereGeometry args={[85, 24, 16]} />
    </mesh>
  );
}

// ---- Stylized Urban Metro / Dubai Skyline Backdrop -----------------------------
function MetroSkyline({ evening = true, accent = '#fbbf24' }) {
  const towers = useMemo(() => {
    const out = [];
    const count = 28;
    for (let i = 0; i < count; i += 1) {
      const ang = (i / count) * Math.PI * 2;
      // Keep the front approach open for camera sightline
      if (Math.sin(ang) > 0.72) continue;
      const dist = 42 + ((i * 7) % 14);
      const h = 10 + ((i * 11) % 24);
      const w = 3.2 + ((i * 3) % 4);
      const d = 3.0 + ((i * 5) % 3);
      out.push({
        x: Math.cos(ang) * dist,
        z: Math.sin(ang) * dist,
        w,
        h,
        d,
        ry: -ang,
        litColor: i % 3 === 0 ? '#38bdf8' : i % 2 === 0 ? accent : '#fde68a',
      });
    }
    return out;
  }, [accent]);

  const bodyColor = evening ? '#121828' : '#7b8ba1';

  return (
    <group>
      {towers.map((t, i) => (
        <group key={i} position={[t.x, t.h / 2 - 0.5, t.z]} rotation={[0, t.ry, 0]}>
          <mesh>
            <boxGeometry args={[t.w, t.h, t.d]} />
            <meshStandardMaterial color={bodyColor} roughness={0.6} metalness={0.35} />
          </mesh>
          {/* Glowing roofline crown */}
          <mesh position={[0, t.h / 2 + 0.08, 0]}>
            <boxGeometry args={[t.w + 0.1, 0.16, t.d + 0.1]} />
            <meshBasicMaterial color={t.litColor} transparent opacity={evening ? 0.65 : 0.25} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

// ---- Non-Square Architectural Floor Slab with optional Mezzanine Cutout --------
function buildSlabShape(width, depth, footprint = 'l_shape') {
  const hw = width / 2;
  const hd = depth / 2;
  const s = new Shape();

  if (footprint === 'curved_atrium') {
    const r = Math.min(hw, hd) * 1.04;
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
    // Notch top-right corner for courtyard terrace feel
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

function FloorSlab({ floorInfo, accent = '#c9a227', onClick }) {
  const { width, depth, shape = 'l_shape', y = 0, color = '#2a2e38', cutout, level = 0 } = floorInfo;
  const geom = useMemo(() => {
    const slab = buildSlabShape(width, depth, shape);
    if (cutout && cutout.w > 1 && cutout.d > 1) {
      // Note: Shape is rotated -PI/2 around X, so shape.y maps to -world.z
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
      depth: level === 0 ? 0.24 : 0.22,
      bevelEnabled: true,
      bevelThickness: 0.04,
      bevelSize: 0.04,
      bevelSegments: 2,
      curveSegments: 24,
    });
    g.rotateX(-Math.PI / 2);
    return g;
  }, [width, depth, shape, cutout, level]);

  useEffect(() => () => geom.dispose(), [geom]);

  return (
    <group position={[0, y - (level === 0 ? 0.24 : 0.22), 0]}>
      <mesh
        geometry={geom}
        receiveShadow
        castShadow={level > 0}
        onPointerDown={
          onClick
            ? (e) => {
                // Only treat plain left clicks near the floor top as walk targets
                if (e.button !== 0) return;
                e.stopPropagation();
                onClick(e.point.x, e.point.z, level);
              }
            : undefined
        }
      >
        <meshStandardMaterial
          color={color}
          roughness={level === 0 ? 0.34 : 0.42}
          metalness={level === 0 ? 0.14 : 0.12}
        />
      </mesh>
      {/* Glass safety balustrade around mezzanine cutout */}
      {cutout && cutout.w > 1 && cutout.d > 1 && (
        <group position={[cutout.x, 0.78, cutout.z]}>
          <mesh position={[0, 0, -cutout.d / 2]}>
            <boxGeometry args={[cutout.w, 1.0, 0.06]} />
            <meshStandardMaterial color="#bcd7e6" roughness={0.08} transparent opacity={0.32} />
          </mesh>
          <mesh position={[0, 0.52, -cutout.d / 2]}>
            <boxGeometry args={[cutout.w + 0.08, 0.05, 0.1]} />
            <meshStandardMaterial color={accent} roughness={0.25} metalness={0.85} />
          </mesh>
          <mesh position={[-cutout.w / 2, 0, 0]}>
            <boxGeometry args={[0.06, 1.0, cutout.d]} />
            <meshStandardMaterial color="#bcd7e6" roughness={0.08} transparent opacity={0.32} />
          </mesh>
          <mesh position={[cutout.w / 2, 0, 0]}>
            <boxGeometry args={[0.06, 1.0, cutout.d]} />
            <meshStandardMaterial color="#bcd7e6" roughness={0.08} transparent opacity={0.32} />
          </mesh>
        </group>
      )}
    </group>
  );
}

// ---- Animated Glass Elevator Cab (3-floor venues) ------------------------------
function GlassElevatorCab({ elevator }) {
  const cabRef = useRef();
  const maxY = ((elevator?.levels?.length || 3) - 1) * (elevator?.floor_height || 4.0);
  useFrame((state) => {
    if (!cabRef.current) return;
    const t = state.clock.elapsedTime * 0.45;
    cabRef.current.position.y = (Math.sin(t) * 0.5 + 0.5) * maxY + 1.25;
  });
  if (!elevator?.position) return null;
  return (
    <group position={[elevator.position.x, 0, elevator.position.z]}>
      <mesh position={[0, (maxY + 3.2) / 2, -1.0]}>
        <boxGeometry args={[2.0, maxY + 3.2, 0.08]} />
        <meshStandardMaterial color="#bcd7e6" roughness={0.08} transparent opacity={0.22} />
      </mesh>
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([cx, cz], i) => (
        <mesh key={i} position={[cx, (maxY + 3.2) / 2, cz]}>
          <boxGeometry args={[0.09, maxY + 3.2, 0.09]} />
          <meshStandardMaterial color="#c9a227" roughness={0.25} metalness={0.9} />
        </mesh>
      ))}
      <group ref={cabRef}>
        <mesh>
          <boxGeometry args={[1.76, 2.35, 1.76]} />
          <meshStandardMaterial color="#bae6fd" roughness={0.08} transparent opacity={0.28} />
        </mesh>
        <mesh position={[0, -1.12, 0]}>
          <boxGeometry args={[1.78, 0.12, 1.78]} />
          <meshStandardMaterial color="#181c24" roughness={0.35} metalness={0.6} />
        </mesh>
        <mesh position={[0, 1.12, 0]}>
          <boxGeometry args={[1.78, 0.08, 1.78]} />
          <meshBasicMaterial color="#ffe4a0" />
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
    }
  }, [triggerKey]);

  useFrame(() => {
    if (!meshRef.current) return;
    if (!activeRef.current) {
      dummy.scale.set(0, 0, 0);
      dummy.updateMatrix();
      for (let i = 0; i < count; i += 1) meshRef.current.setMatrixAt(i, dummy.matrix);
      meshRef.current.instanceMatrix.needsUpdate = true;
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
function NpcFigure({ recipe, npc, animate, showName }) {
  const ref = useRef();
  const phase = useMemo(() => (npc.id || '').length * 0.7, [npc.id]);
  const baseY = npc.position?.y || 0;

  useFrame((state) => {
    if (!ref.current || !animate) return;
    const t = state.clock.elapsedTime + phase;
    if (npc.animation === 'greeting') {
      ref.current.rotation.y = (npc.rotation?.y || 0) + Math.sin(t * 2) * 0.2;
      ref.current.position.y = baseY + Math.sin(t * 2) * 0.025;
    } else if (npc.animation === 'serving' || npc.animation === 'vibing') {
      ref.current.position.y = baseY + Math.abs(Math.sin(t * 3)) * 0.04;
    } else if (npc.animation === 'pouring') {
      ref.current.rotation.z = Math.sin(t * 2) * 0.06;
    } else {
      ref.current.position.y = baseY + Math.sin(t * 1.5) * 0.015;
    }
  });

  const label = npc.name || (npc.role === 'receptionist' ? 'Reception' : null);

  return (
    <group
      ref={ref}
      position={[npc.position?.x || 0, baseY, npc.position?.z || 0]}
      rotation={[0, npc.rotation?.y || 0, 0]}
    >
      <PropMesh recipe={recipe} />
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

// ---- Interactive 3D Table ------------------------------------------------------
function SceneTable({ table, status, marker, highlight, showLabel, onSelect }) {
  const meta = SCENE_TABLE_STATUS[status] || SCENE_TABLE_STATUS.free;
  const color = highlight ? '#fb923c' : meta.color;
  const isRound = table.shape === 'round';
  const radius = isRound ? 0.72 : 0.78;
  const h = 0.74;
  const markerRecipe = marker ? MARKER_RECIPE[marker] : null;
  const floorY = table.position?.y || 0;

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
      {isRound ? (
        <mesh position={[0, h - 0.03, 0]} castShadow receiveShadow>
          <cylinderGeometry args={[radius, radius, 0.07, 28]} />
          <meshStandardMaterial color={color} roughness={0.3} metalness={0.12} />
        </mesh>
      ) : (
        <RoundedBox args={[1.3, 0.08, 0.96]} radius={0.04} position={[0, h - 0.03, 0]} castShadow receiveShadow>
          <meshStandardMaterial color={color} roughness={0.3} metalness={0.12} />
        </RoundedBox>
      )}
      <mesh position={[0, (h - 0.06) / 2, 0]} castShadow>
        <cylinderGeometry args={[0.065, 0.09, h - 0.06, 12]} />
        <meshStandardMaterial color="#1f242c" roughness={0.35} metalness={0.75} />
      </mesh>
      <mesh position={[0, 0.03, 0]}>
        <cylinderGeometry args={[0.32, 0.36, 0.05, 16]} />
        <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.85} />
      </mesh>
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[radius + 0.1, radius + 0.2, 28]} />
        <meshBasicMaterial color={highlight ? '#fb923c' : color} transparent opacity={highlight ? 0.95 : 0.45} />
      </mesh>
      {markerRecipe && (
        <group position={[0, h, 0]}>
          <PropMesh recipe={markerRecipe} />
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
                  ? 'bg-emerald-950/85 text-emerald-200 ring-1 ring-emerald-400/40'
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

function seatTransforms(table) {
  const seats = Math.max(1, table.seats || 2);
  const radius = (table.shape === 'rect' ? 0.75 : 0.62) + 0.28;
  const y = table.position?.y || 0;
  const out = [];
  for (let i = 0; i < seats; i += 1) {
    const ang = (i / seats) * Math.PI * 2;
    out.push({
      x: (table.position?.x || 0) + Math.cos(ang) * radius,
      y,
      z: (table.position?.z || 0) + Math.sin(ang) * radius,
      ry: -ang + Math.PI / 2,
      s: 1,
    });
  }
  return out;
}

function GuestAvatar({ avatar, recipe }) {
  const ref = useRef();
  const prevPos = useRef({ x: 0, z: 0 });
  const heading = useRef(Math.PI);

  useFrame((state) => {
    if (!ref.current || !avatar) return;
    const dx = (avatar.x || 0) - prevPos.current.x;
    const dz = (avatar.z || 0) - prevPos.current.z;
    const moving = Math.hypot(dx, dz) > 0.004;
    if (moving) {
      heading.current = Math.atan2(dx, dz);
      prevPos.current = { x: avatar.x || 0, z: avatar.z || 0 };
    }
    const baseY = avatar.y || 0;
    ref.current.position.set(
      avatar.x || 0,
      baseY + (moving ? Math.abs(Math.sin(state.clock.elapsedTime * 10)) * 0.08 : Math.sin(state.clock.elapsedTime * 2) * 0.015),
      avatar.z || 0,
    );
    ref.current.rotation.y = avatar.ry ?? heading.current;
  });

  if (!avatar) return null;
  return (
    <group ref={ref} position={[avatar.x || 0, avatar.y || 0, avatar.z || 0]}>
      <PropMesh recipe={recipe} />
      <mesh position={[0, 0.03, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.32, 0.44, 24]} />
        <meshBasicMaterial color="#fb923c" transparent opacity={0.85} />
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
  className = '',
  style,
  onTableSelect,
  onGroundClick,
}) {
  const [lost, setLost] = useState(false);
  const controlsRef = useRef(null);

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
  const bg = lightingOverride ? preset.background : (scene?.background || preset.background);
  const groundColor = scene?.ground?.color || '#2a2e38';
  const catalog = scene?.catalog || {};
  const isEvening = preset.mode === 'evening';
  const accent = scene?.zones?.[0]?.color || '#fbbf24';

  // Filter visibility for cutaway floor switcher (`all` | 0 | 1 | 2)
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

  const visibleTables = useMemo(
    () => (scene?.tables || []).filter((t) => floorVisible(t.floor_level ?? 0)),
    [scene?.tables, floorVisible],
  );

  const chairTransforms = useMemo(() => {
    const out = [];
    visibleTables.forEach((t) => out.push(...seatTransforms(t)));
    return out;
  }, [visibleTables]);

  const guestFigures = useMemo(
    () =>
      (scene?.npcs || [])
        .filter((n) => ((n.station || '').startsWith('table:') || n.role === 'guest') && floorVisible(n.floor_level ?? 0))
        .map((n) => ({ x: n.position?.x || 0, y: n.position?.y || 0, z: n.position?.z || 0, ry: n.rotation?.y || 0, s: 1 })),
    [scene?.npcs, floorVisible],
  );

  const npcs = useMemo(
    () => (scene?.npcs || []).filter((n) => !(n.station || '').startsWith('table:') && floorVisible(n.floor_level ?? 0)),
    [scene?.npcs, floorVisible],
  );

  const visibleWalls = useMemo(
    () => (scene?.walls || []).filter((w) => floorVisible(w.floor_level ?? 0)),
    [scene?.walls, floorVisible],
  );

  const visibleStairs = useMemo(
    () => (scene?.stairs || []).filter((s) => floorVisible(s.from_level ?? 0) && floorVisible(s.to_level ?? 1)),
    [scene?.stairs, floorVisible],
  );

  const hasReceptionProp = useMemo(
    () => (scene?.props || []).some((p) => p.prop_id === 'luxury_reception_desk' || p.prop_id === 'reception_desk'),
    [scene?.props],
  );

  const [worldW, worldD] = scene?.ground?.size || [20, 20];

  const onCreated = useCallback(({ gl }) => {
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
        <SkyDome topColor={preset.sky_top || '#0b1224'} bottomColor={preset.sky_bottom || '#25304d'} />
        {preset.fog && <fog attach="fog" args={[bg, preset.fog_near || 32, preset.fog_far || 92]} />}

        {/* Lighting rig: crisp key + warm interior rim + sky fill */}
        <ambientLight intensity={preset.ambient ?? 0.55} />
        <hemisphereLight args={[preset.sky_top || '#cfe8ff', groundColor, (preset.ambient ?? 0.55) * 0.85]} />
        <directionalLight
          position={[14, 24, 16]}
          intensity={preset.sun ?? 0.95}
          color={preset.color || '#fff4e0'}
          castShadow
          shadow-bias={-0.0004}
          shadow-mapSize-width={1024}
          shadow-mapSize-height={1024}
          shadow-camera-near={1}
          shadow-camera-far={85}
          shadow-camera-left={-30}
          shadow-camera-right={30}
          shadow-camera-top={30}
          shadow-camera-bottom={-30}
        />
        <pointLight position={[0, 3.8, worldD / 2 + 2.5]} intensity={isEvening ? 1.4 : 0.45} distance={18} color="#ffd27a" />
        {isEvening && (
          <>
            <pointLight position={[-worldW / 3, 5, -worldD / 3]} intensity={1.1} distance={24} color={preset.color || '#fbbf24'} />
            <pointLight position={[worldW / 3, 5, worldD / 4]} intensity={0.8} distance={22} color="#38bdf8" />
          </>
        )}

        <Environment key={lightingKey} resolution={128} frames={1}>
          <Lightformer intensity={isEvening ? 0.55 : 1.35} position={[0, 8, -10]} scale={[18, 8, 1]} color={isEvening ? '#cbd5e1' : '#ffffff'} />
          <Lightformer intensity={isEvening ? 0.85 : 0.95} position={[-8, 5, 5]} scale={[10, 10, 1]} color={preset.color || '#fbbf24'} />
          <Lightformer intensity={0.6} position={[8, 4, -5]} rotation-y={-Math.PI / 2} scale={[10, 10, 1]} color={preset.sky_top || '#7dd3fc'} />
          <Lightformer intensity={0.35} position={[0, -5, 0]} rotation-x={Math.PI / 2} scale={[18, 18, 1]} color={groundColor} />
        </Environment>

        {/* Distant Metro Skyline Silhouettes */}
        <MetroSkyline evening={isEvening} accent={accent} />

        {/* Exterior Plaza / Street Approach Ground Plane */}
        <mesh
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, -0.26, 2]}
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
          <meshStandardMaterial color={isEvening ? '#171c26' : '#8d96a3'} roughness={0.82} metalness={0.08} />
        </mesh>

        {/* Illuminated Entry Walkway from street plaza -> doorway */}
        <group position={[0, -0.24, worldD / 2 + 3.2]}>
          <mesh receiveShadow>
            <boxGeometry args={[3.4, 0.04, 6.2]} />
            <meshStandardMaterial color={isEvening ? '#232938' : '#d8d0c4'} roughness={0.45} metalness={0.1} />
          </mesh>
          <mesh position={[-1.65, 0.03, 0]}>
            <boxGeometry args={[0.07, 0.03, 6.1]} />
            <meshBasicMaterial color="#ffd27a" />
          </mesh>
          <mesh position={[1.65, 0.03, 0]}>
            <boxGeometry args={[0.07, 0.03, 6.1]} />
            <meshBasicMaterial color="#ffd27a" />
          </mesh>
        </group>

        <ContactShadows
          position={[0, -0.22, 0]}
          scale={Math.max(worldW, worldD) * 1.45}
          resolution={512}
          blur={2.2}
          far={6}
          opacity={isEvening ? 0.5 : 0.32}
          frames={1}
        />

        {/* Multi-Floor Non-Square Slabs */}
        {visibleFloors.map((f) => (
          <FloorSlab
            key={`floor_${f.level}`}
            floorInfo={f}
            accent={accent}
            onClick={onGroundClick}
          />
        ))}

        {/* Architectural Walls, Glass Balustrades, Columns & Fascia Trim */}
        {visibleWalls.map((w) => {
          const isGlass = w.kind === 'glass' || w.kind === 'rail';
          const isTrim = w.kind === 'trim';
          return (
            <mesh
              key={w.id}
              position={[w.position?.x || 0, (w.position?.y || 0) + (w.size?.[1] || 3) / 2, w.position?.z || 0]}
              castShadow={!isGlass && !isTrim}
              receiveShadow={!isTrim}
            >
              <boxGeometry args={[w.size?.[0] || 1, w.size?.[1] || 3, w.size?.[2] || 0.2]} />
              <meshStandardMaterial
                color={w.color || '#2a2320'}
                roughness={isGlass ? 0.08 : isTrim ? 0.2 : 0.65}
                metalness={isGlass ? 0.15 : w.kind === 'column' ? 0.75 : 0.15}
                transparent={isGlass}
                opacity={isGlass ? 0.26 : 1}
                emissive={isTrim ? w.color || '#fbbf24' : '#000000'}
                emissiveIntensity={isTrim ? 0.9 : 0}
              />
            </mesh>
          );
        })}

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
            />
          );
        })}

        {/* Glass Elevator Shaft (3-floor venues) */}
        {scene.elevator && activeFloor === 'all' && <GlassElevatorCab elevator={scene.elevator} />}

        {/* Props (instanced per prop id) */}
        {grouped.map(({ propId, transforms }) => {
          const recipe = catalog[propId];
          if (!recipe) return null;
          return <InstancedPropGroup key={propId} recipe={recipe} transforms={transforms} />;
        })}

        {/* Sculpted Reception Desk fallback (for legacy saved scenes) */}
        {scene.reception?.position && !hasReceptionProp && (
          <PropMesh
            recipe={catalog.luxury_reception_desk || FALLBACK_RECEPTION_RECIPE}
            position={[scene.reception.position.x, scene.reception.position.y || 0, scene.reception.position.z]}
            rotation={[0, scene.reception.rotation?.y || 0.32, 0]}
          />
        )}

        {/* Entry Threshold Glow Ring */}
        {scene.entry?.position && (
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[scene.entry.position.x, 0.02, scene.entry.position.z]}>
            <ringGeometry args={[0.55, 0.85, 32]} />
            <meshBasicMaterial color="#22c55e" transparent opacity={0.65} />
          </mesh>
        )}

        {/* Entrance Welcome Celebration Confetti */}
        <EntranceConfetti origin={scene.entry?.position} triggerKey={celebrateKey} />

        {/* Chairs (single instanced draw call) */}
        {chairTransforms.length > 0 && (
          <InstancedPropGroup recipe={CHAIR_RECIPE} transforms={chairTransforms} />
        )}

        {/* Seated Ambient Guests */}
        {guestFigures.length > 0 && catalog.npc_guest_seated && (
          <InstancedPropGroup recipe={catalog.npc_guest_seated} transforms={guestFigures} />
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
            />
          );
        })}

        {/* Interactive Guest Walkthrough Avatar */}
        <GuestAvatar avatar={avatar} recipe={catalog.npc_waiter || catalog.npc_guest_seated} />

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
      </Canvas>
    </div>
  );
}
