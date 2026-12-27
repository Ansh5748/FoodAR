import React, { useMemo, useRef, useEffect } from 'react';
import { Object3D, Vector2 } from 'three';
import { Html, RoundedBox } from '@react-three/drei';
import { dimsOf } from './sceneUtils';
import PropMesh from '../scene3d/PropMesh';
import { getPbrMaps, normalScaleForKind } from '../scene3d/pbrTextures';

// Single 3D node from the floor scene graph. Renders detailed multi-part
// procedural Venue Studio recipes when `propRecipe` is supplied, falling back
// to PBR-textured hospitality geometry for the 11 quick-draft objects.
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
  const accentStatus = heatColor || statusColor;
  const baseColor = accentStatus || obj.color || '#cbd5e1';
  const emissive = selected ? '#fb923c' : marked ? '#f97316' : '#000000';
  const emissiveIntensity = selected ? 0.45 : marked ? 0.25 : 0;

  const groupProps = {
    position: [obj.position?.x || 0, obj.position?.y || 0, obj.position?.z || 0],
    rotation: [obj.rotation?.x || 0, obj.rotation?.y || 0, obj.rotation?.z || 0],
    scale: [obj.scale?.x || 1, obj.scale?.y || 1, obj.scale?.z || 1],
  };

  const pbrKind = useMemo(() => {
    if (obj.kind === 'table') return obj.shape === 'round' ? 'marble' : 'wood';
    if (obj.kind === 'booth') return 'fabric';
    if (obj.kind === 'wall' || obj.kind === 'pillar') return 'stone';
    if (obj.kind === 'bar' || obj.kind === 'counter') return 'wood';
    return 'stone';
  }, [obj.kind, obj.shape]);

  const maps = useMemo(() => getPbrMaps(pbrKind, [1.5, 1.5]), [pbrKind]);
  const normalScale = useMemo(() => {
    const [nx, ny] = normalScaleForKind(pbrKind);
    return new Vector2(nx, ny);
  }, [pbrKind]);

  const material = (color, overrideKind = null) => (
    <meshStandardMaterial
      color={color}
      map={overrideKind ? null : maps?.map || null}
      normalMap={overrideKind ? null : maps?.normalMap || null}
      normalScale={overrideKind ? undefined : normalScale}
      roughnessMap={overrideKind ? null : maps?.roughnessMap || null}
      emissive={emissive}
      emissiveIntensity={emissiveIntensity}
      roughness={obj.kind === 'table' ? 0.34 : 0.65}
      metalness={0.08}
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
  const isTable = obj.kind === 'table' || obj.kind === 'booth';

  if (propRecipe && propRecipe.parts?.length) {
    mesh = <PropMesh recipe={propRecipe} />;
  } else if (obj.kind === 'table' && obj.shape === 'round') {
    const radius = Math.max(width, depth) / 2;
    mesh = (
      <>
        <mesh position={[0, height - 0.03, 0]} castShadow receiveShadow>
          <cylinderGeometry args={[radius, radius, 0.06, 28]} />
          {material(accentStatus ? '#ede8df' : baseColor)}
        </mesh>
        <mesh position={[0, height - 0.035, 0]}>
          <cylinderGeometry args={[radius + 0.01, radius + 0.01, 0.02, 28]} />
          <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.85} />
        </mesh>
        <mesh position={[0, (height - 0.06) / 2, 0]} castShadow>
          <cylinderGeometry args={[0.07, 0.09, height - 0.06, 12]} />
          <meshStandardMaterial color="#1f242c" roughness={0.35} metalness={0.75} />
        </mesh>
        <mesh position={[0, 0.03, 0]} castShadow>
          <cylinderGeometry args={[radius * 0.4, radius * 0.45, 0.06, 20]} />
          <meshStandardMaterial color="#c9a227" roughness={0.28} metalness={0.85} />
        </mesh>
      </>
    );
  } else if (obj.kind === 'table') {
    const legX = width / 2 - 0.1;
    const legZ = depth / 2 - 0.1;
    mesh = (
      <>
        <RoundedBox args={[width, 0.075, depth]} radius={0.03} position={[0, height - 0.04, 0]} castShadow receiveShadow>
          {material(accentStatus ? '#7b5233' : baseColor)}
        </RoundedBox>
        {[[legX, legZ], [-legX, legZ], [legX, -legZ], [-legX, -legZ]].map(([lx, lz], i) => (
          <mesh key={i} position={[lx, (height - 0.08) / 2, lz]} castShadow>
            <boxGeometry args={[0.07, height - 0.08, 0.07]} />
            <meshStandardMaterial color="#1f242c" roughness={0.35} metalness={0.75} />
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
          {material('#a16207', 'solid')}
        </mesh>
        <mesh position={[0, height * 0.72, 0]} castShadow>
          <icosahedronGeometry args={[width / 2, 1]} />
          {material(baseColor, 'solid')}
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
    mesh = (
      <RoundedBox args={[width, height, depth]} radius={0.05} position={[0, height / 2, 0]} castShadow receiveShadow>
        {material(baseColor)}
      </RoundedBox>
    );
  }

  return (
    <group {...groupProps} onPointerDown={handlePointerDown}>
      {mesh}
      {/* Status floor ring when table status or heatmap is active */}
      {isTable && accentStatus && !selected && (
        <mesh position={[0, 0.009, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[Math.max(width, depth) / 2 + 0.06, Math.max(width, depth) / 2 + 0.18, 32]} />
          <meshBasicMaterial color={accentStatus} transparent opacity={0.78} toneMapped={false} />
        </mesh>
      )}
      {selected && (
        <mesh position={[0, 0.012, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[Math.max(width, depth) / 2 + 0.06, Math.max(width, depth) / 2 + 0.18, 32]} />
          <meshBasicMaterial color="#fb923c" transparent opacity={0.92} toneMapped={false} />
        </mesh>
      )}
      {showLabel && isTable && (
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

// Sculpted multi-part instanced chairs across the floor (seat, backrest, brass legs).
export function InstancedChairs({ transforms, color = '#475569' }) {
  const seatRef = useRef();
  const backRef = useRef();
  const dummy = useMemo(() => new Object3D(), []);
  const fabricMaps = useMemo(() => getPbrMaps('fabric', [1, 1]), []);

  useEffect(() => {
    if (!transforms.length) return;
    if (seatRef.current) {
      transforms.forEach((t, i) => {
        dummy.position.set(t.x, 0.45, t.z);
        dummy.rotation.set(0, t.ry || 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        seatRef.current.setMatrixAt(i, dummy.matrix);
      });
      seatRef.current.instanceMatrix.needsUpdate = true;
    }
    if (backRef.current) {
      transforms.forEach((t, i) => {
        const ry = t.ry || 0;
        const bx = t.x - Math.sin(ry) * 0.18;
        const bz = t.z - Math.cos(ry) * 0.18;
        dummy.position.set(bx, 0.72, bz);
        dummy.rotation.set(0, ry, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        backRef.current.setMatrixAt(i, dummy.matrix);
      });
      backRef.current.instanceMatrix.needsUpdate = true;
    }
  }, [transforms, dummy]);

  if (!transforms.length) return null;
  return (
    <group>
      <instancedMesh
        key={`fchairs_seat_${transforms.length}`}
        ref={seatRef}
        args={[undefined, undefined, transforms.length]}
        castShadow
        receiveShadow
        frustumCulled={false}
      >
        <boxGeometry args={[0.42, 0.07, 0.42]} />
        <meshStandardMaterial
          color="#e2d9cb"
          map={fabricMaps?.map || null}
          normalMap={fabricMaps?.normalMap || null}
          roughness={0.8}
        />
      </instancedMesh>
      <instancedMesh
        key={`fchairs_back_${transforms.length}`}
        ref={backRef}
        args={[undefined, undefined, transforms.length]}
        castShadow
        receiveShadow
        frustumCulled={false}
      >
        <boxGeometry args={[0.42, 0.44, 0.06]} />
        <meshStandardMaterial
          color={color}
          map={fabricMaps?.map || null}
          normalMap={fabricMaps?.normalMap || null}
          roughness={0.78}
        />
      </instancedMesh>
    </group>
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
        key={`ffig_torso_${transforms.length}`}
        args={[undefined, undefined, transforms.length]}
        castShadow
        frustumCulled={false}
        ref={(m) => build(m, 0.62, 1)}
      >
        <capsuleGeometry args={[0.16, 0.34, 4, 12]} />
        <meshStandardMaterial color={color} roughness={0.6} />
      </instancedMesh>
      <instancedMesh
        key={`ffig_head_${transforms.length}`}
        args={[undefined, undefined, transforms.length]}
        castShadow
        frustumCulled={false}
        ref={(m) => build(m, 1.02, 1)}
      >
        <sphereGeometry args={[0.15, 16, 16]} />
        <meshStandardMaterial color="#f8b27a" roughness={0.5} />
      </instancedMesh>
    </group>
  );
}
