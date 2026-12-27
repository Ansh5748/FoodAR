import React, { useMemo, useRef, useEffect } from 'react';
import { useFrame } from '@react-three/fiber';
import { Color, Matrix4, Object3D, Vector2 } from 'three';
import { getPbrMaps } from './pbrTextures';

// Computes realistic seat/place-setting coordinates around a round, square, or rect table.
export function seatPlacesForTable(table, inset = 0) {
  const seats = Math.max(1, table.seats || 2);
  const px = table.position?.x || 0;
  const py = table.position?.y || 0;
  const pz = table.position?.z || 0;
  const tableRy = table.rotation?.y || 0;
  const cosT = Math.cos(tableRy);
  const sinT = Math.sin(tableRy);
  const rotLocal = (lx, lz) => ({
    x: px + lx * cosT + lz * sinT,
    z: pz - lx * sinT + lz * cosT,
  });

  if (table.shape === 'rect') {
    const w = 1.3;
    const d = 0.96;
    const perSide = Math.ceil(seats / 2);
    const out = [];
    for (let i = 0; i < seats; i += 1) {
      const side = i < perSide ? 1 : -1;
      const idx = i < perSide ? i : i - perSide;
      const lx = -w / 2 + ((idx + 0.5) / perSide) * w;
      const lz = side * (d / 2 + 0.34 - inset);
      const { x, z } = rotLocal(lx, lz);
      // Face inward toward the table center line (local +Z faces -Z when ry=PI, or +Z when ry=0)
      const localRy = side > 0 ? Math.PI : 0;
      out.push({ x, y: py, z, ry: tableRy + localRy, lx, lz });
    }
    return out;
  }

  const radius = (table.shape === 'square' ? 0.72 : 0.68) + 0.28 - inset;
  const out = [];
  for (let i = 0; i < seats; i += 1) {
    const ang = (i / seats) * Math.PI * 2;
    const lx = Math.cos(ang) * radius;
    const lz = Math.sin(ang) * radius;
    const { x, z } = rotLocal(lx, lz);
    // Local +Z of chair/setting must point inward toward (-lx, -lz):
    // sin(ry) = -cos(ang), cos(ry) = -sin(ang) -> ry = -ang - PI/2
    out.push({ x, y: py, z, ry: tableRy - ang - Math.PI / 2, lx, lz });
  }
  return out;
}

// ---- Instanced Tableware (plates, cutlery, glassware, centerpiece votives) ----
export function InstancedTableware({
  tables = [],
  markerTableIds = [],
  evening = true,
  enablePbr = true,
}) {
  const plateRef = useRef();
  const forkRef = useRef();
  const knifeRef = useRef();
  const glassRef = useRef();
  const candleBaseRef = useRef();
  const candleFlameRef = useRef();

  const dummy = useMemo(() => new Object3D(), []);
  const markerSet = useMemo(() => new Set(markerTableIds || []), [markerTableIds]);

  const { places, candles } = useMemo(() => {
    const seatList = [];
    const candleList = [];
    tables.forEach((t) => {
      const topY = (t.position?.y || 0) + 0.775;
      const isRound = t.shape !== 'rect';
      const seats = Math.max(1, t.seats || 2);
      const tableRy = t.rotation?.y || 0;
      const cosT = Math.cos(tableRy);
      const sinT = Math.sin(tableRy);
      const toWorld = (lx, lz) => ({
        x: (t.position?.x || 0) + lx * cosT + lz * sinT,
        z: (t.position?.z || 0) - lx * sinT + lz * cosT,
      });

      if (!isRound) {
        const w = 1.3;
        const d = 0.96;
        const perSide = Math.ceil(seats / 2);
        for (let i = 0; i < seats; i += 1) {
          const side = i < perSide ? 1 : -1;
          const idx = i < perSide ? i : i - perSide;
          const lx = -w / 2 + ((idx + 0.5) / perSide) * (w - 0.16);
          const lz = side * (d / 2 - 0.2);
          const wPos = toWorld(lx, lz);
          const ry = tableRy + (side > 0 ? Math.PI : 0);
          seatList.push({ x: wPos.x, y: topY, z: wPos.z, ry });
        }
      } else {
        const rPlace = 0.44;
        for (let i = 0; i < seats; i += 1) {
          const ang = (i / seats) * Math.PI * 2;
          const lx = Math.cos(ang) * rPlace;
          const lz = Math.sin(ang) * rPlace;
          const wPos = toWorld(lx, lz);
          const ry = tableRy - ang - Math.PI / 2;
          seatList.push({ x: wPos.x, y: topY, z: wPos.z, ry });
        }
      }

      if (!markerSet.has(t.id)) {
        candleList.push({
          x: t.position?.x || 0,
          y: topY,
          z: t.position?.z || 0,
        });
      }
    });
    return { places: seatList, candles: candleList };
  }, [tables, markerSet]);

  useEffect(() => {
    if (plateRef.current) {
      places.forEach((p, i) => {
        dummy.position.set(p.x, p.y + 0.008, p.z);
        dummy.rotation.set(0, p.ry, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        plateRef.current.setMatrixAt(i, dummy.matrix);
      });
      plateRef.current.instanceMatrix.needsUpdate = true;
    }

    if (forkRef.current) {
      places.forEach((p, i) => {
        const cos = Math.cos(p.ry);
        const sin = Math.sin(p.ry);
        dummy.position.set(p.x - 0.145 * cos, p.y + 0.005, p.z + 0.145 * sin);
        dummy.rotation.set(0, p.ry, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        forkRef.current.setMatrixAt(i, dummy.matrix);
      });
      forkRef.current.instanceMatrix.needsUpdate = true;
    }

    if (knifeRef.current) {
      places.forEach((p, i) => {
        const cos = Math.cos(p.ry);
        const sin = Math.sin(p.ry);
        dummy.position.set(p.x + 0.145 * cos, p.y + 0.005, p.z - 0.145 * sin);
        dummy.rotation.set(0, p.ry, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        knifeRef.current.setMatrixAt(i, dummy.matrix);
      });
      knifeRef.current.instanceMatrix.needsUpdate = true;
    }

    if (glassRef.current) {
      places.forEach((p, i) => {
        const cos = Math.cos(p.ry);
        const sin = Math.sin(p.ry);
        // Slightly inward & right of the plate
        const gx = p.x + 0.13 * cos + 0.11 * sin;
        const gz = p.z - 0.13 * sin + 0.11 * cos;
        dummy.position.set(gx, p.y + 0.052, gz);
        dummy.rotation.set(0, p.ry, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        glassRef.current.setMatrixAt(i, dummy.matrix);
      });
      glassRef.current.instanceMatrix.needsUpdate = true;
    }

    if (candleBaseRef.current) {
      candles.forEach((c, i) => {
        dummy.position.set(c.x, c.y + 0.032, c.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        candleBaseRef.current.setMatrixAt(i, dummy.matrix);
      });
      candleBaseRef.current.instanceMatrix.needsUpdate = true;
    }

    if (candleFlameRef.current) {
      candles.forEach((c, i) => {
        dummy.position.set(c.x, c.y + 0.088, c.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1.35, 1);
        dummy.updateMatrix();
        candleFlameRef.current.setMatrixAt(i, dummy.matrix);
      });
      candleFlameRef.current.instanceMatrix.needsUpdate = true;
    }
  }, [places, candles, dummy]);

  const metalMaps = useMemo(() => (enablePbr ? getPbrMaps('metal', [1, 1]) : null), [enablePbr]);

  if (!tables.length) return null;

  return (
    <group>
      {places.length > 0 && (
        <>
          <instancedMesh
            key={`plates_${places.length}`}
            ref={plateRef}
            args={[undefined, undefined, places.length]}
            castShadow
            receiveShadow
            frustumCulled={false}
          >
            <cylinderGeometry args={[0.125, 0.095, 0.015, 18]} />
            <meshStandardMaterial color="#f5f1e8" roughness={0.22} metalness={0.04} envMapIntensity={1.1} />
          </instancedMesh>

          <instancedMesh
            key={`forks_${places.length}`}
            ref={forkRef}
            args={[undefined, undefined, places.length]}
            frustumCulled={false}
          >
            <boxGeometry args={[0.013, 0.006, 0.145]} />
            <meshStandardMaterial
              color="#d8dee9"
              roughnessMap={metalMaps?.roughnessMap || null}
              roughness={0.22}
              metalness={0.92}
              envMapIntensity={1.4}
            />
          </instancedMesh>

          <instancedMesh
            key={`knives_${places.length}`}
            ref={knifeRef}
            args={[undefined, undefined, places.length]}
            frustumCulled={false}
          >
            <boxGeometry args={[0.014, 0.006, 0.155]} />
            <meshStandardMaterial
              color="#d8dee9"
              roughnessMap={metalMaps?.roughnessMap || null}
              roughness={0.22}
              metalness={0.92}
              envMapIntensity={1.4}
            />
          </instancedMesh>

          <instancedMesh
            key={`glasses_${places.length}`}
            ref={glassRef}
            args={[undefined, undefined, places.length]}
            frustumCulled={false}
          >
            <cylinderGeometry args={[0.03, 0.022, 0.095, 14]} />
            <meshPhysicalMaterial
              color="#e6f4fa"
              roughness={0.06}
              metalness={0.0}
              transparent
              opacity={0.48}
              depthWrite={false}
              clearcoat={1.0}
              ior={1.52}
              envMapIntensity={1.7}
            />
          </instancedMesh>
        </>
      )}

      {candles.length > 0 && (
        <>
          <instancedMesh
            key={`candle_base_${candles.length}`}
            ref={candleBaseRef}
            args={[undefined, undefined, candles.length]}
            castShadow
            frustumCulled={false}
          >
            <cylinderGeometry args={[0.036, 0.044, 0.064, 14]} />
            <meshStandardMaterial
              color="#c9a227"
              roughnessMap={metalMaps?.roughnessMap || null}
              roughness={0.28}
              metalness={0.88}
            />
          </instancedMesh>

          <instancedMesh
            key={`candle_flame_${candles.length}`}
            ref={candleFlameRef}
            args={[undefined, undefined, candles.length]}
            frustumCulled={false}
          >
            <sphereGeometry args={[0.02, 10, 8]} />
            <meshStandardMaterial
              color="#ffd88a"
              emissive="#ffae34"
              emissiveIntensity={evening ? 2.4 : 1.1}
              roughness={0.15}
              toneMapped={false}
            />
          </instancedMesh>
        </>
      )}
    </group>
  );
}

// ---- Instanced Architectural & Exterior Plaza Details ------------------------
export function InstancedEnvironmentDetails({
  worldW = 20,
  worldD = 20,
  visibleFloors = [],
  evening = true,
  accent = '#fbbf24',
  enablePbr = true,
}) {
  const bollardPostRef = useRef();
  const bollardGlowRef = useRef();
  const downlightRef = useRef();
  const paverStoneRef = useRef();
  const dummy = useMemo(() => new Object3D(), []);

  const bollards = useMemo(() => {
    const out = [];
    const startZ = worldD / 2 + 0.85;
    for (let i = 0; i < 4; i += 1) {
      const z = startZ + i * 1.65;
      out.push({ x: -1.85, y: 0, z });
      out.push({ x: 1.85, y: 0, z });
    }
    return out;
  }, [worldD]);

  const downlights = useMemo(() => {
    const out = [];
    visibleFloors
      .filter((f) => (f.level || 0) > 0)
      .forEach((f) => {
        const y = (f.y || 0) - 0.27;
        const hw = (f.width || worldW) * 0.36;
        const hd = (f.depth || worldD) * 0.34;
        for (let ix = -1; ix <= 1; ix += 1) {
          for (let iz = -1; iz <= 1; iz += 1) {
            if (ix === 0 && iz === 0) continue;
            out.push({ x: ix * hw, y, z: iz * hd });
          }
        }
      });
    return out;
  }, [visibleFloors, worldW, worldD]);

  const curbs = useMemo(() => {
    const out = [];
    const baseZ = worldD / 2 + 0.45;
    for (let i = 0; i < 10; i += 1) {
      const x = -worldW * 0.45 + (i / 9) * (worldW * 0.9);
      if (Math.abs(x) < 2.1) continue;
      out.push({ x, y: -0.22, z: baseZ + (i % 2) * 0.35 });
    }
    return out;
  }, [worldW, worldD]);

  useEffect(() => {
    if (bollardPostRef.current) {
      bollards.forEach((b, i) => {
        dummy.position.set(b.x, 0.08, b.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        bollardPostRef.current.setMatrixAt(i, dummy.matrix);
      });
      bollardPostRef.current.instanceMatrix.needsUpdate = true;
    }
    if (bollardGlowRef.current) {
      bollards.forEach((b, i) => {
        dummy.position.set(b.x, 0.43, b.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        bollardGlowRef.current.setMatrixAt(i, dummy.matrix);
      });
      bollardGlowRef.current.instanceMatrix.needsUpdate = true;
    }
    if (downlightRef.current) {
      downlights.forEach((d, i) => {
        dummy.position.set(d.x, d.y, d.z);
        dummy.rotation.set(0, 0, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        downlightRef.current.setMatrixAt(i, dummy.matrix);
      });
      downlightRef.current.instanceMatrix.needsUpdate = true;
    }
    if (paverStoneRef.current) {
      curbs.forEach((c, i) => {
        dummy.position.set(c.x, c.y, c.z);
        dummy.rotation.set(0, (i % 3) * 0.25, 0);
        dummy.scale.set(1, 1, 1);
        dummy.updateMatrix();
        paverStoneRef.current.setMatrixAt(i, dummy.matrix);
      });
      paverStoneRef.current.instanceMatrix.needsUpdate = true;
    }
  }, [bollards, downlights, curbs, dummy]);

  const stoneMaps = useMemo(() => (enablePbr ? getPbrMaps('stone', [1, 1]) : null), [enablePbr]);
  const stoneScale = useMemo(() => new Vector2(0.35, 0.35), []);

  return (
    <group>
      {bollards.length > 0 && (
        <>
          <instancedMesh
            key={`bollard_post_${bollards.length}`}
            ref={bollardPostRef}
            args={[undefined, undefined, bollards.length]}
            castShadow
            frustumCulled={false}
          >
            <cylinderGeometry args={[0.065, 0.08, 0.62, 12]} />
            <meshStandardMaterial color="#1f242d" roughness={0.35} metalness={0.78} />
          </instancedMesh>
          <instancedMesh
            key={`bollard_glow_${bollards.length}`}
            ref={bollardGlowRef}
            args={[undefined, undefined, bollards.length]}
            frustumCulled={false}
          >
            <cylinderGeometry args={[0.056, 0.056, 0.14, 12]} />
            <meshStandardMaterial
              color="#ffe5a3"
              emissive="#ffca64"
              emissiveIntensity={evening ? 2.1 : 0.7}
              roughness={0.2}
              toneMapped={false}
            />
          </instancedMesh>
        </>
      )}

      {downlights.length > 0 && (
        <instancedMesh
          key={`downlight_${downlights.length}`}
          ref={downlightRef}
          args={[undefined, undefined, downlights.length]}
          frustumCulled={false}
        >
          <cylinderGeometry args={[0.14, 0.14, 0.03, 14]} />
          <meshStandardMaterial
            color="#fff4d8"
            emissive={accent || '#ffd27a'}
            emissiveIntensity={evening ? 1.85 : 0.6}
            roughness={0.2}
            toneMapped={false}
          />
        </instancedMesh>
      )}

      {curbs.length > 0 && (
        <instancedMesh
          key={`curb_stones_${curbs.length}`}
          ref={paverStoneRef}
          args={[undefined, undefined, curbs.length]}
          receiveShadow
          frustumCulled={false}
        >
          <boxGeometry args={[0.68, 0.08, 0.42]} />
          <meshStandardMaterial
            color={evening ? '#2a303d' : '#b7afa3'}
            map={stoneMaps?.map || null}
            normalMap={stoneMaps?.normalMap || null}
            normalScale={stoneScale}
            roughness={0.8}
          />
        </instancedMesh>
      )}
    </group>
  );
}

// ---- Instanced Atmospheric Particles (Golden Motes / Club Sparkle / Rain) ----
export function AtmosphericParticles({
  mode = 'embers',
  color = '#ffe09e',
  worldW = 20,
  worldD = 20,
  floorsCount = 1,
}) {
  const count = mode === 'rain' ? 180 : 96;
  const meshRef = useRef();
  const dummy = useMemo(() => new Object3D(), []);
  const scratchMat = useMemo(() => new Matrix4(), []);

  const particles = useMemo(() => {
    const spanX = Math.max(22, worldW * 1.45);
    const spanZ = Math.max(22, worldD * 1.45);
    const maxY = floorsCount * 4.0 + 4.5;
    const out = [];
    for (let i = 0; i < count; i += 1) {
      const seedA = Math.sin(i * 12.9898) * 43758.5453;
      const r1 = seedA - Math.floor(seedA);
      const seedB = Math.sin(i * 78.233) * 29431.123;
      const r2 = seedB - Math.floor(seedB);
      const seedC = Math.sin(i * 39.425) * 19283.71;
      const r3 = seedC - Math.floor(seedC);
      out.push({
        x: (r1 - 0.5) * spanX,
        y: r2 * maxY,
        z: (r3 - 0.5) * spanZ,
        speed: mode === 'rain' ? 9.5 + r1 * 4.5 : 0.18 + r1 * 0.28,
        phase: r2 * Math.PI * 2,
        size: mode === 'rain' ? 0.85 + r3 * 0.35 : 0.024 + r3 * 0.028,
        maxY,
      });
    }
    return out;
  }, [count, mode, worldW, worldD, floorsCount]);

  useEffect(() => {
    if (!meshRef.current) return;
    const palette = mode === 'club'
      ? [new Color('#ff3d81'), new Color('#22d3ee'), new Color('#c084fc'), new Color('#fbbf24')]
      : [new Color(color)];
    particles.forEach((_, i) => {
      meshRef.current.setColorAt(i, palette[i % palette.length]);
    });
    if (meshRef.current.instanceColor) meshRef.current.instanceColor.needsUpdate = true;
  }, [particles, mode, color]);

  useFrame((state) => {
    if (!meshRef.current) return;
    const t = state.clock.elapsedTime;
    const isRain = mode === 'rain';
    for (let i = 0; i < particles.length; i += 1) {
      const p = particles[i];
      if (isRain) {
        const y = ((p.y - t * p.speed) % p.maxY + p.maxY) % p.maxY;
        const x = p.x + Math.sin(p.phase) * 0.35;
        dummy.position.set(x, y, p.z);
        dummy.rotation.set(0.08, 0, -0.1);
        dummy.scale.set(0.012, 0.58 * p.size, 0.012);
      } else {
        const y = ((p.y + t * p.speed) % p.maxY);
        const x = p.x + Math.sin(t * 0.65 + p.phase) * 0.45;
        const z = p.z + Math.cos(t * 0.55 + p.phase) * 0.45;
        const twinkle = 0.6 + 0.4 * Math.sin(t * 2.4 + p.phase);
        const s = p.size * twinkle;
        dummy.position.set(x, y, z);
        dummy.rotation.set(t * 0.4, p.phase, 0);
        dummy.scale.set(s, s, s);
      }
      dummy.updateMatrix();
      scratchMat.copy(dummy.matrix);
      meshRef.current.setMatrixAt(i, scratchMat);
    }
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh
      key={`particles_${mode}_${count}`}
      ref={meshRef}
      args={[undefined, undefined, count]}
      frustumCulled={false}
    >
      <boxGeometry args={[1, 1, 1]} />
      <meshBasicMaterial
        transparent
        opacity={mode === 'rain' ? 0.36 : 0.85}
        depthWrite={false}
        toneMapped={false}
      />
    </instancedMesh>
  );
}
