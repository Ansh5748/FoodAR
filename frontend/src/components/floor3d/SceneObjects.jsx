import React from 'react';
import { Object3D } from 'three';
import { Html, RoundedBox } from '@react-three/drei';
import { dimsOf } from './sceneUtils';
import PropMesh from '../scene3d/PropMesh';

// Single 3D node from the floor scene graph. Renders detailed multi-part
// procedural Venue Studio recipes when `propRecipe` is supplied, falling back
// to crisp basic geometry for the 11 quick-draft objects.
export function FloorObject({
  obj,
  propRecipe = null,
  selected = false,
  marked = false,
  statusColor = null,
  heatColor = null,
  showLabel = false,
  interactive = false,
  onSelect,
  onDragStart,
}) {
  const { width, depth, height } = dimsOf(obj);
  const baseColor = heatColor || statusColor || obj.color || '#cbd5e1';
  const emissive = selected ? '#fb923c' : marked ? '#f97316' : '#000000';
  const emissiveIntensity = selected ? 0.45 : marked ? 0.25 : 0;

  const groupProps = {
    position: [obj.position?.x || 0, obj.position?.y || 0, obj.position?.z || 0],
    rotation: [obj.rotation?.x || 0, obj.rotation?.y || 0, obj.rotation?.z || 0],
    scale: [obj.scale?.x || 1, obj.scale?.y || 1, obj.scale?.z || 1],
  };

  const material = (color) => (
    <meshStandardMaterial
      color={color}
      emissive={emissive}
      emissiveIntensity={emissiveIntensity}
      roughness={0.7}
      metalness={0.05}
    />
  );

  const handlePointerDown = interactive
    ? (e) => {
        e.stopPropagation();
        if (onSelect) onSelect(obj.id, e);
        if (onDragStart) onDragStart(obj.id, e);
      }
    : undefined;

  let mesh = null;

  if (propRecipe && propRecipe.parts?.length) {
    mesh = <PropMesh recipe={propRecipe} />;
  } else if (obj.kind === 'table' && obj.shape === 'round') {
    const radius = Math.max(width, depth) / 2;
    mesh = (
      <>
        <mesh position={[0, height - 0.03, 0]} castShadow receiveShadow>
          <cylinderGeometry args={[radius, radius, 0.06, 28]} />
          {material(baseColor)}
        </mesh>
        <mesh position={[0, (height - 0.06) / 2, 0]} castShadow>
          <cylinderGeometry args={[0.07, 0.09, height - 0.06, 12]} />
          {material('#8b5e34')}
        </mesh>
        <mesh position={[0, 0.03, 0]} castShadow>
          <cylinderGeometry args={[radius * 0.4, radius * 0.45, 0.06, 20]} />
          {material('#8b5e34')}
        </mesh>
      </>
    );
  } else if (obj.kind === 'table') {
    const legX = width / 2 - 0.1;
    const legZ = depth / 2 - 0.1;
    mesh = (
      <>
        <mesh position={[0, height - 0.04, 0]} castShadow receiveShadow>
          <boxGeometry args={[width, 0.08, depth]} />
          {material(baseColor)}
        </mesh>
        {[[legX, legZ], [-legX, legZ], [legX, -legZ], [-legX, -legZ]].map(([lx, lz], i) => (
          <mesh key={i} position={[lx, (height - 0.08) / 2, lz]} castShadow>
            <boxGeometry args={[0.07, height - 0.08, 0.07]} />
            {material('#8b5e34')}
          </mesh>
        ))}
      </>
    );
  } else if (obj.kind === 'booth') {
    mesh = (
      <>
        <RoundedBox args={[width, height - 0.35, depth]} radius={0.08} position={[0, (height - 0.35) / 2, 0]} castShadow receiveShadow>
          {material(baseColor)}
        </RoundedBox>
        <RoundedBox args={[width, 0.5, 0.2]} radius={0.06} position={[0, 0.35, -depth / 2 + 0.1]} castShadow>
          {material(baseColor)}
        </RoundedBox>
      </>
    );
  } else if (obj.kind === 'pillar') {
    mesh = (
      <mesh position={[0, height / 2, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[width / 2, width / 2, height, 24]} />
        {material(baseColor)}
      </mesh>
    );
  } else if (obj.kind === 'plant') {
    mesh = (
      <>
        <mesh position={[0, 0.18, 0]} castShadow>
          <cylinderGeometry args={[width / 2.4, width / 2.8, 0.36, 16]} />
          {material('#a16207')}
        </mesh>
        <mesh position={[0, height * 0.72, 0]} castShadow>
          <icosahedronGeometry args={[width / 2, 0]} />
          {material(baseColor)}
        </mesh>
      </>
    );
  } else if (obj.kind === 'entrance') {
    mesh = (
      <mesh position={[0, 0.02, 0]} receiveShadow>
        <boxGeometry args={[width, 0.04, depth]} />
        {material(baseColor)}
      </mesh>
    );
  } else {
    // counter, bar, wall, decor
    mesh = (
      <RoundedBox args={[width, height, depth]} radius={0.05} position={[0, height / 2, 0]} castShadow receiveShadow>
        {material(baseColor)}
      </RoundedBox>
    );
  }

  return (
    <group {...groupProps} onPointerDown={handlePointerDown}>
      {mesh}
      {selected && (
        <mesh position={[0, 0.01, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[Math.max(width, depth) / 2 + 0.06, Math.max(width, depth) / 2 + 0.16, 32]} />
          <meshBasicMaterial color="#fb923c" transparent opacity={0.85} />
        </mesh>
      )}
      {showLabel && (obj.kind === 'table' || obj.kind === 'booth') && (
        <Html center position={[0, height + 0.4, 0]} distanceFactor={12} zIndexRange={[20, 0]}>
          <div className="pointer-events-none whitespace-nowrap rounded-full bg-white/90 px-2 py-0.5 text-[10px] font-semibold text-gray-800 shadow ring-1 ring-black/5">
            {obj.label}
            {obj.max_seats ? ` · ${obj.max_seats}p` : ''}
          </div>
        </Html>
      )}
    </group>
  );
}

// All chairs across the floor rendered as one instanced draw call.
export function InstancedChairs({ transforms, color = '#475569' }) {
  if (!transforms.length) return null;
  return (
    <instancedMesh
      args={[undefined, undefined, transforms.length]}
      castShadow
      ref={(mesh) => {
        if (!mesh) return;
        const dummy = new Object3D();
        transforms.forEach((t, i) => {
          dummy.position.set(t.x, 0.22, t.z);
          dummy.rotation.set(0, t.ry || 0, 0);
          dummy.updateMatrix();
          mesh.setMatrixAt(i, dummy.matrix);
        });
        mesh.instanceMatrix.needsUpdate = true;
      }}
    >
      <boxGeometry args={[0.42, 0.44, 0.42]} />
      <meshStandardMaterial color={color} roughness={0.85} />
    </instancedMesh>
  );
}

// Seated guest figures (head + torso) rendered as two instanced groups.
export function InstancedFigures({ transforms, color = '#fb923c' }) {
  if (!transforms.length) return null;

  const build = (mesh, y, scale) => {
    if (!mesh) return;
    const dummy = new Object3D();
    transforms.forEach((t, i) => {
      dummy.position.set(t.x, y, t.z);
      dummy.rotation.set(0, t.ry || 0, 0);
      dummy.scale.set(scale, scale, scale);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
  };

  return (
    <group>
      <instancedMesh
        args={[undefined, undefined, transforms.length]}
        castShadow
        ref={(m) => build(m, 0.62, 1)}
      >
        <capsuleGeometry args={[0.16, 0.34, 4, 12]} />
        <meshStandardMaterial color={color} roughness={0.6} />
      </instancedMesh>
      <instancedMesh
        args={[undefined, undefined, transforms.length]}
        castShadow
        ref={(m) => build(m, 1.02, 1)}
      >
        <sphereGeometry args={[0.15, 16, 16]} />
        <meshStandardMaterial color="#f8b27a" roughness={0.5} />
      </instancedMesh>
    </group>
  );
}
