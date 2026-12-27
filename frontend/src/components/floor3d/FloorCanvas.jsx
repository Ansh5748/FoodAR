import React, { useMemo, useEffect, useRef } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls } from '@react-three/drei';

import { FloorObject, InstancedChairs, InstancedFigures } from './SceneObjects';
import { chairTransformsForObject, seatedFigureTransforms, heatColor } from './sceneUtils';
import { LIGHTING_PRESETS, TABLE_STATUS_META } from './constants';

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
  const ambient = lighting?.ambient_intensity ?? preset.ambient_intensity;
  const sun = lighting?.sun_intensity ?? preset.sun_intensity;
  const bg = backgroundColor || preset.bg;
  const ground = groundColor || (lighting?.mode === 'evening' ? '#1e293b' : '#eef2f7');
  const controlsRef = useRef(null);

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
      onPointerMissed={() => onMissed && onMissed()}
      gl={{ antialias: true, powerPreference: 'high-performance' }}
    >
      <color attach="background" args={[bg]} />
      {preset.fog && <fog attach="fog" args={[bg, 18, 42]} />}

      <ambientLight intensity={ambient} />
      <hemisphereLight args={['#ffffff', ground, ambient]} />
      <directionalLight
        position={[8, 16, 6]}
        intensity={sun}
        color={lighting?.mode === 'evening' ? '#fcd34d' : '#ffffff'}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-left={-18}
        shadow-camera-right={18}
        shadow-camera-top={18}
        shadow-camera-bottom={-18}
      />
      {lighting?.mode === 'evening' && (
        <>
          <pointLight position={[-8, 6, -6]} intensity={0.6} color="#f59e0b" />
          <pointLight position={[8, 6, 6]} intensity={0.5} color="#fb7185" />
        </>
      )}

      {/* Grounded drag target + visual floor */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, 0, 0]}
        receiveShadow
        onPointerMove={handleMove}
      >
        <planeGeometry args={[gridSize, gridSize]} />
        <meshStandardMaterial color={ground} roughness={0.95} />
      </mesh>
      <gridHelper args={[gridSize, Math.round(gridSize), '#94a3b8', '#cbd5e1']} position={[0, 0.002, 0]} />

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
