import React, { useMemo, useEffect, useRef } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import {
  ContactShadows,
  Environment,
  Lightformer,
  MeshReflectorMaterial,
  OrbitControls,
} from '@react-three/drei';
import { PCFSoftShadowMap, Vector2 } from 'three';

import { FloorObject, InstancedChairs, InstancedFigures } from './SceneObjects';
import { chairTransformsForObject, seatedFigureTransforms, heatColor } from './sceneUtils';
import { LIGHTING_PRESETS, TABLE_STATUS_META } from './constants';
import { getPbrMaps, normalScaleForKind } from '../scene3d/pbrTextures';

// Moves the camera when a preset ("view from table") is requested.
function CameraRig({ view, controlsRef }) {
  const { camera } = useThree();
  useEffect(() => {
    if (!view || !controlsRef.current) return;
    const controls = controlsRef.current;
    controls.target.set(view.target[0], view.target[1], view.target[2]);
    camera.position.set(view.position[0], view.position[1], view.position[2]);
    controls.update();
  }, [view, camera, controlsRef]);
  return null;
}

export default function FloorCanvas({
  objects = [],
  propCatalogById = {},
  lighting,
  backgroundColor,
  selectedId = null,
  markedIds = [],
  interactive = false,
  draggingId = null,
  showChairs = true,
  showLabels = true,
  statusById = {},
  seatedByTable = {},
  heatById = {},
  gridSize = 20,
  groundColor,
  viewPreset = null,
  className = '',
  style,
  onSelect,
  onBeginDrag,
  onDragMove,
  onMissed,
}) {
  const preset = LIGHTING_PRESETS[lighting?.mode] || LIGHTING_PRESETS.day;
  const isEvening = lighting?.mode === 'evening';
  const ambient = lighting?.ambient_intensity ?? preset.ambient_intensity;
  const sun = lighting?.sun_intensity ?? preset.sun_intensity;
  const bg = backgroundColor || preset.bg;
  const ground = groundColor || (isEvening ? '#1e293b' : '#e6dfd4');
  const controlsRef = useRef(null);

  const floorKind = isEvening ? 'tile' : 'wood';
  const floorMaps = useMemo(
    () => getPbrMaps(floorKind, [Math.max(2, gridSize / 3.5), Math.max(2, gridSize / 3.5)]),
    [floorKind, gridSize],
  );
  const floorNormalScale = useMemo(() => {
    const [nx, ny] = normalScaleForKind(floorKind);
    return new Vector2(nx, ny);
  }, [floorKind]);

  const { chairTransforms, figureTransforms } = useMemo(() => {
    const chairs = [];
    const figures = [];
    objects.forEach((obj) => {
      if (!['table', 'booth'].includes(obj.kind)) return;
      if (showChairs) chairs.push(...chairTransformsForObject(obj));
      const party = obj.table_id ? seatedByTable[obj.table_id] : 0;
      if (party) figures.push(...seatedFigureTransforms(obj, party));
    });
    return { chairTransforms: chairs, figureTransforms: figures };
  }, [objects, showChairs, seatedByTable]);

  const statusColorFor = (obj) => {
    if (!obj.table_id) return null;
    const status = statusById[obj.table_id];
    if (!status) return null;
    return TABLE_STATUS_META[status]?.color || null;
  };

  const heatColorFor = (obj) => {
    if (!obj.table_id) return null;
    const entry = heatById[obj.table_id];
    if (!entry) return null;
    return heatColor(entry.intensity);
  };

  const handleMove = (event) => {
    if (!interactive || !draggingId || !onDragMove) return;
    event.stopPropagation();
    onDragMove(event.point.x, event.point.z);
  };

  return (
    <Canvas
      shadows
      dpr={[1, 1.5]}
      camera={{ position: [0, 13, 15], fov: 45 }}
      className={className}
      style={style}
      onCreated={({ gl }) => {
        gl.shadowMap.enabled = true;
        gl.shadowMap.type = PCFSoftShadowMap;
      }}
      onPointerMissed={() => onMissed && onMissed()}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
    >
      <color attach="background" args={[bg]} />
      {preset.fog && <fog attach="fog" args={[bg, 18, 42]} />}

      <ambientLight intensity={ambient} />
      <hemisphereLight args={['#ffffff', ground, ambient * 0.85]} />
      <directionalLight
        position={[8, 16, 6]}
        intensity={sun}
        color={isEvening ? '#fcd34d' : '#ffffff'}
        castShadow
        shadow-bias={-0.0003}
        shadow-normalBias={0.02}
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-left={-18}
        shadow-camera-right={18}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
      />
      {isEvening && (
        <>
          <pointLight position={[-8, 6, -6]} intensity={0.85} distance={24} color="#f59e0b" />
          <pointLight position={[8, 6, 6]} intensity={0.7} distance={24} color="#fb7185" />
        </>
      )}

      <Environment key={isEvening ? 'ev' : 'day'} resolution={128} frames={1}>
        <Lightformer intensity={isEvening ? 0.6 : 1.4} position={[0, 8, -8]} scale={[16, 8, 1]} color="#ffffff" />
        <Lightformer intensity={isEvening ? 0.9 : 0.8} position={[-8, 5, 5]} scale={[10, 10, 1]} color={isEvening ? '#fbbf24' : '#fff4e0'} />
      </Environment>

      {/* Grounded drag target + PBR textured / reflective floor */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, 0, 0]}
        receiveShadow
        onPointerMove={handleMove}
      >
        <planeGeometry args={[gridSize, gridSize]} />
        {isEvening ? (
          <MeshReflectorMaterial
            resolution={512}
            blur={[260, 80]}
            mixBlur={0.78}
            mixStrength={0.65}
            mirror={0.35}
            color={ground}
            map={floorMaps?.map || null}
            normalMap={floorMaps?.normalMap || null}
            normalScale={floorNormalScale}
            roughnessMap={floorMaps?.roughnessMap || null}
            roughness={0.32}
            metalness={0.14}
          />
        ) : (
          <meshStandardMaterial
            color={ground}
            map={floorMaps?.map || null}
            normalMap={floorMaps?.normalMap || null}
            normalScale={floorNormalScale}
            roughnessMap={floorMaps?.roughnessMap || null}
            roughness={0.55}
            metalness={0.05}
          />
        )}
      </mesh>
      <ContactShadows
        position={[0, 0.003, 0]}
        scale={gridSize * 1.15}
        resolution={512}
        blur={2.0}
        far={4}
        opacity={isEvening ? 0.45 : 0.26}
        frames={1}
      />
      <gridHelper args={[gridSize, Math.round(gridSize), '#94a3b8', '#cbd5e1']} position={[0, 0.004, 0]} />

      {objects.map((obj) => {
        const pid = obj.meta?.prop_id || obj.prop_id;
        return (
          <FloorObject
            key={obj.id}
            obj={obj}
            propRecipe={pid ? propCatalogById[pid] : null}
            selected={obj.id === selectedId}
            marked={markedIds.includes(obj.id)}
            statusColor={statusColorFor(obj)}
            heatColor={heatColorFor(obj)}
            showLabel={showLabels}
            interactive={interactive}
            onSelect={onSelect}
            onDragStart={interactive && onBeginDrag ? onBeginDrag : undefined}
          />
        );
      })}

      {chairTransforms.length > 0 && <InstancedChairs transforms={chairTransforms} />}
      {figureTransforms.length > 0 && <InstancedFigures transforms={figureTransforms} />}

      <OrbitControls
        ref={controlsRef}
        enabled={!draggingId}
        enablePan
        maxPolarAngle={Math.PI / 2.15}
        minDistance={3}
        maxDistance={42}
        target={[0, 0, 0]}
      />
      <CameraRig view={viewPreset} controlsRef={controlsRef} />
    </Canvas>
  );
}
