import React, { useMemo, useRef, useEffect } from 'react';
import { Object3D, Matrix4, Vector2 } from 'three';
import { partGeometryArgs, matrixFrom, profileGeometry } from './sceneUtils';
import {
  getPbrMaps,
  inferPbrKind,
  normalScaleForKind,
  pbrRepeatForPart,
} from './pbrTextures';

// Renders a single primitive part's geometry element (no material).
// Plain primitives are declared as r3f JSX; the richer `lathe`/`extrude`
// profiles are built as THREE geometries (memoised + disposed) so curved,
// bevelled props render without shipping any asset files.
export function PartGeometry({ part }) {
  const profile = useMemo(() => profileGeometry(part), [part]);
  useEffect(() => () => profile?.dispose?.(), [profile]);

  if (profile) return <primitive object={profile} attach="geometry" />;

  const [kind, args] = partGeometryArgs(part);
  switch (kind) {
    case 'box':
      return <boxGeometry args={args} />;
    case 'cylinder':
      return <cylinderGeometry args={args} />;
    case 'cone':
      return <coneGeometry args={args} />;
    case 'sphere':
      return <sphereGeometry args={args} />;
    case 'torus':
      return <torusGeometry args={args} />;
    case 'capsule':
      return <capsuleGeometry args={args} />;
    case 'plane':
      return <planeGeometry args={args} />;
    default:
      return <boxGeometry args={args} />;
  }
}

function emissiveBoostFor(part, propId = '') {
  if (!part?.emissive) return 0;
  const id = String(propId || '').toLowerCase();
  if (/onyx|pool|dance_floor/.test(id) && (part.size?.[0] || 0) > 1.5) return 1.25;
  if (/neon|bulb|candle|lantern|pendant|chandelier|string_light|champagne|led|welcome|sign/.test(id)) {
    return 2.15;
  }
  return (part.rough ?? 0.5) <= 0.3 ? 1.95 : 1.45;
}

export function PartMaterial({ part, propId = '', enablePbr = true }) {
  const opacity = part.opacity ?? 1;
  const isGlass = opacity < 0.88;
  const rough = part.rough ?? 0.7;
  const metal = part.metal ?? 0.05;
  const emissiveStrength = emissiveBoostFor(part, propId);

  const pbrKind = useMemo(
    () => (enablePbr ? inferPbrKind(part, propId) : null),
    [enablePbr, part, propId],
  );
  const repeat = useMemo(() => pbrRepeatForPart(part), [part]);
  const maps = useMemo(
    () => (pbrKind ? getPbrMaps(pbrKind, repeat) : null),
    [pbrKind, repeat],
  );
  const normalScale = useMemo(() => {
    if (!pbrKind) return undefined;
    const [nx, ny] = normalScaleForKind(pbrKind);
    return new Vector2(nx, ny);
  }, [pbrKind]);

  if (isGlass) {
    return (
      <meshPhysicalMaterial
        color={part.color || '#bcd7e6'}
        roughness={Math.min(rough, 0.14)}
        metalness={metal}
        transparent
        opacity={opacity}
        depthWrite={opacity > 0.65}
        clearcoat={0.9}
        clearcoatRoughness={0.08}
        ior={1.5}
        reflectivity={0.9}
        envMapIntensity={1.6}
        emissive={part.emissive || '#000000'}
        emissiveIntensity={emissiveStrength}
        toneMapped={!part.emissive}
      />
    );
  }

  return (
    <meshStandardMaterial
      color={part.color || '#9aa1ab'}
      map={maps?.map || null}
      normalMap={maps?.normalMap || null}
      normalScale={normalScale}
      roughnessMap={maps?.roughnessMap || null}
      roughness={rough}
      metalness={metal}
      envMapIntensity={metal >= 0.45 ? 1.4 : 0.95}
      emissive={part.emissive || '#000000'}
      emissiveIntensity={emissiveStrength}
      toneMapped={!part.emissive}
    />
  );
}

// A single, non-instanced prop (used for NPCs and one-off hero props).
export function PropMesh({
  recipe,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  scale = 1,
  enablePbr = true,
  onPointerDown,
}) {
  if (!recipe || !recipe.parts) return null;
  return (
    <group
      position={position}
      rotation={rotation}
      scale={scale}
      onPointerDown={onPointerDown}
    >
      {recipe.parts.map((part, i) => (
        <mesh
          key={i}
          position={part.pos || [0, 0, 0]}
          rotation={part.rot || [0, 0, 0]}
          castShadow={(part.opacity ?? 1) >= 0.7}
          receiveShadow
        >
          <PartGeometry part={part} />
          <PartMaterial part={part} propId={recipe.id} enablePbr={enablePbr} />
        </mesh>
      ))}
    </group>
  );
}

// Instanced version: one InstancedMesh *per part* shared across every instance
// of the same prop id. Collapses hundreds of props into minimal draw calls while
// preserving per-material PBR textures and HDR emissives.
export function InstancedPropGroup({ recipe, transforms, enablePbr = true }) {
  const refs = useRef([]);
  const dummy = useMemo(() => new Object3D(), []);
  const scratch = useMemo(() => new Matrix4(), []);

  const localMatrices = useMemo(
    () =>
      (recipe?.parts || []).map((part) =>
        matrixFrom({
          x: part.pos?.[0], y: part.pos?.[1], z: part.pos?.[2],
          rx: part.rot?.[0], ry: part.rot?.[1], rz: part.rot?.[2],
        }),
      ),
    [recipe],
  );
  const instanceMatrices = useMemo(
    () => transforms.map((t) => matrixFrom({ x: t.x, y: t.y, z: t.z, ry: t.ry, s: t.s })),
    [transforms],
  );

  useEffect(() => {
    refs.current.forEach((mesh, partIdx) => {
      if (!mesh) return;
      const local = localMatrices[partIdx];
      if (!local) return;
      instanceMatrices.forEach((inst, i) => {
        scratch.multiplyMatrices(inst, local);
        dummy.matrix.copy(scratch);
        dummy.matrix.decompose(dummy.position, dummy.quaternion, dummy.scale);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
      mesh.computeBoundingSphere?.();
    });
  }, [localMatrices, instanceMatrices, dummy, scratch]);

  if (!recipe || !transforms.length) return null;

  return (
    <group>
      {recipe.parts.map((part, i) => (
        <instancedMesh
          key={`${i}_${transforms.length}`}
          ref={(el) => {
            refs.current[i] = el;
          }}
          args={[undefined, undefined, transforms.length]}
          castShadow={(part.opacity ?? 1) >= 0.7}
          receiveShadow
          frustumCulled={false}
        >
          <PartGeometry part={part} />
          <PartMaterial part={part} propId={recipe.id} enablePbr={enablePbr} />
        </instancedMesh>
      ))}
    </group>
  );
}

export default PropMesh;
