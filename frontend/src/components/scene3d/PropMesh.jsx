import React, { useMemo, useRef, useEffect } from 'react';
import { Object3D, Matrix4 } from 'three';
import { partGeometryArgs, matrixFrom, profileGeometry } from './sceneUtils';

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

export function PartMaterial({ part }) {
  return (
    <meshStandardMaterial
      color={part.color || '#9aa1ab'}
      roughness={part.rough ?? 0.7}
      metalness={part.metal ?? 0.05}
      transparent={(part.opacity ?? 1) < 1}
      opacity={part.opacity ?? 1}
      emissive={part.emissive || '#000000'}
      emissiveIntensity={part.emissive ? 0.9 : 0}
    />
  );
}

// A single, non-instanced prop (used for NPCs and one-off hero props).
export function PropMesh({ recipe, position = [0, 0, 0], rotation = [0, 0, 0], scale = 1, onPointerDown }) {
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
          castShadow
          receiveShadow
        >
          <PartGeometry part={part} />
          <PartMaterial part={part} />
        </mesh>
      ))}
    </group>
  );
}

// Instanced version: one InstancedMesh *per part* shared across every instance
// of the same prop id. This collapses hundreds of props into a handful of draw
// calls while keeping shared materials (web-game smoothness requirement).
export function InstancedPropGroup({ recipe, transforms }) {
  const refs = useRef([]);
  const dummy = useMemo(() => new Object3D(), []);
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
      instanceMatrices.forEach((inst, i) => {
        const m = new Matrix4().multiplyMatrices(inst, local);
        dummy.matrix.copy(m);
        dummy.matrix.decompose(dummy.position, dummy.quaternion, dummy.scale);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
      mesh.computeBoundingSphere?.();
    });
  }, [localMatrices, instanceMatrices, dummy]);

  if (!recipe || !transforms.length) return null;

  return (
    <group>
      {recipe.parts.map((part, i) => (
        <instancedMesh
          key={i}
          ref={(el) => {
            refs.current[i] = el;
          }}
          args={[undefined, undefined, transforms.length]}
          castShadow
          receiveShadow
          frustumCulled
        >
          <PartGeometry part={part} />
          <PartMaterial part={part} />
        </instancedMesh>
      ))}
    </group>
  );
}

export default PropMesh;
