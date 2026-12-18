import React, { useCallback, useRef, useState } from 'react';
import { dimsOf, heatColor } from './sceneUtils';
import { TABLE_STATUS_META } from './constants';

// Lightweight SVG fallback for low-end devices / accessibility. Mirrors the
// 3D scene graph and supports the same select + drag interactions.
export default function Floor2DMap({
  objects = [],
  gridSize = 20,
  selectedId = null,
  markedIds = [],
  interactive = false,
  draggingId = null,
  showLabels = true,
  statusById = {},
  heatById = {},
  className = '',
  onSelect,
  onBeginDrag,
  onDragMove,
  onEndDrag,
  onMissed,
}) {
  const svgRef = useRef(null);
  const [localDrag, setLocalDrag] = useState(null);
  const dragId = draggingId ?? localDrag;
  const VB = 1000;

  const toSvg = (value) => ((value + gridSize / 2) / gridSize) * VB;

  const pointerToWorld = useCallback(
    (event) => {
      const rect = svgRef.current?.getBoundingClientRect();
      if (!rect) return null;
      const px = ((event.clientX - rect.left) / rect.width) * VB;
      const pz = ((event.clientY - rect.top) / rect.height) * VB;
      return {
        x: (px / VB) * gridSize - gridSize / 2,
        z: (pz / VB) * gridSize - gridSize / 2,
      };
    },
    [gridSize]
  );

  const handlePointerMove = (event) => {
    if (!interactive || !dragId || !onDragMove) return;
    const world = pointerToWorld(event);
    if (world) onDragMove(world.x, world.z);
  };

  const endDrag = () => {
    setLocalDrag(null);
    if (onEndDrag) onEndDrag();
  };

  return (
    <div className={`relative h-full w-full overflow-hidden rounded-xl bg-slate-50 ${className}`}>
      <svg
        ref={svgRef}
        viewBox={`0 0 ${VB} ${VB}`}
        className="h-full w-full touch-none select-none"
        onPointerMove={handlePointerMove}
        onPointerUp={endDrag}
        onPointerLeave={endDrag}
        onPointerDown={() => {
          if (!interactive) return;
          if (onMissed) onMissed();
          else if (onSelect) onSelect(null);
        }}
      >
        <defs>
          <pattern id="grid2d" width={VB / gridSize} height={VB / gridSize} patternUnits="userSpaceOnUse">
            <path d={`M ${VB / gridSize} 0 L 0 0 0 ${VB / gridSize}`} fill="none" stroke="#e2e8f0" strokeWidth="1" />
          </pattern>
        </defs>
        <rect width={VB} height={VB} fill="url(#grid2d)" />

        {objects.map((obj) => {
          const { width, depth } = dimsOf(obj);
          const cx = toSvg(obj.position?.x || 0);
          const cz = toSvg(obj.position?.z || 0);
          const w = (width / gridSize) * VB;
          const d = (depth / gridSize) * VB;
          const status = obj.table_id ? statusById[obj.table_id] : null;
          const heat = obj.table_id ? heatById[obj.table_id] : null;
          const fill = heat ? heatColor(heat.intensity) : status ? TABLE_STATUS_META[status]?.color : obj.color || '#cbd5e1';
          const isSelected = obj.id === selectedId;
          const isMarked = markedIds.includes(obj.id);
          const stroke = isSelected ? '#ea580c' : isMarked ? '#f97316' : '#0f172a';
          const rot = (obj.rotation?.y || 0) * (180 / Math.PI);
          const isRound = obj.kind === 'table' && obj.shape === 'round';
          const isPillar = obj.kind === 'pillar' || obj.kind === 'plant';

          return (
            <g
              key={obj.id}
              transform={`translate(${cx} ${cz}) rotate(${rot})`}
              className={interactive ? 'cursor-move' : 'cursor-default'}
              onPointerDown={(event) => {
                if (!interactive) return;
                event.stopPropagation();
                if (onSelect) onSelect(obj.id, event);
                setLocalDrag(obj.id);
                if (onBeginDrag) onBeginDrag(obj.id);
              }}
            >
              {isRound || isPillar ? (
                <circle r={Math.max(w, d) / 2} fill={fill} fillOpacity={0.85} stroke={stroke} strokeWidth={isSelected || isMarked ? 8 : 3} />
              ) : (
                <rect
                  x={-w / 2}
                  y={-d / 2}
                  width={w}
                  height={d}
                  rx={obj.kind === 'booth' ? 16 : 6}
                  fill={fill}
                  fillOpacity={0.85}
                  stroke={stroke}
                  strokeWidth={isSelected || isMarked ? 8 : 3}
                />
              )}
              {showLabels && (obj.kind === 'table' || obj.kind === 'booth') && (
                <text
                  y={6}
                  textAnchor="middle"
                  fontSize={34}
                  fontWeight="700"
                  fill="#0f172a"
                  style={{ pointerEvents: 'none' }}
                >
                  {obj.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {objects.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground">
          No layout yet
        </div>
      )}
    </div>
  );
}
