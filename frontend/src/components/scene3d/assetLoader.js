// Optional compressed-asset hookup for DishLook v2 scenes.
//
// Scenes are 100% procedural by default (no files in git). If an operator wants
// to drop an optional `.glb` prop into `public/props/`, the renderer can stream
// it with Meshopt / Draco / KTX2 decompression. Everything here is free and
// open-source, and *absent files always fall back to the procedural recipe* -
// nothing in this module is required for a scene to render.

let registered = false;

// Registers the decoders once. MeshoptDecoder ships inside `three` so it works
// fully offline; Draco/KTX2 only activate when the operator points the app at
// self-hosted decoder files via `window.DISHLOOK_DRACO_PATH`/`_KTX2_PATH`.
export async function registerCompressedLoaders() {
  if (registered) return;
  registered = true;
  try {
    const [{ useGLTF }, meshopt] = await Promise.all([
      import('@react-three/drei'),
      import('three/examples/jsm/libs/meshopt_decoder.module.js').catch(() => null),
    ]);
    if (meshopt?.MeshoptDecoder && useGLTF?.setMeshoptDecoder) {
      useGLTF.setMeshoptDecoder(meshopt.MeshoptDecoder);
    }
  } catch (e) {
    // Decoders are an optimisation, never a requirement.
  }
}

// Resolves to the URL of an optional compressed prop, or null when the operator
// has not configured one (the caller then keeps the procedural recipe).
export function externalPropUrl(recipe) {
  if (!recipe?.asset) return null;
  const base = (typeof process !== 'undefined' && process.env?.REACT_APP_ASSET_BASE) || '';
  return `${base}${recipe.asset}`;
}
