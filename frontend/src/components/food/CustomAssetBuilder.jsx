import React, { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { toast } from 'sonner';
import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Badge } from '../ui/badge';
import { Progress } from '../ui/progress';
import { Checkbox } from '../ui/checkbox';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter
} from '../ui/dialog';
import {
  Upload,
  Link as LinkIcon,
  Sparkles,
  Camera,
  Video,
  Box,
  CheckCircle2,
  Trash2,
  Zap,
  Info,
  RefreshCw,
  Sliders,
  Search,
  Plus,
  Minus,
  Loader2,
  Wand2,
  Utensils,
  X
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const formatBytes = (bytes, decimals = 1) => {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
};

const rgbCss = (c) => `rgb(${c?.[0] ?? 200}, ${c?.[1] ?? 200}, ${c?.[2] ?? 200})`;
const rgbHex = (c) =>
  `#${[0, 1, 2].map((i) => Math.max(0, Math.min(255, Math.round(c?.[i] ?? 200))).toString(16).padStart(2, '0')).join('')}`;
const hexToRgb = (hex) => {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ''));
  if (!m) return [236, 232, 225];
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const sameColor = (a, b) =>
  !!a && !!b && [0, 1, 2].every((i) => Math.abs((a[i] || 0) - (b[i] || 0)) < 6);

export default function CustomAssetBuilder({
  previewUrl,
  onUrlChange,
  foodName = '',
  onMediaTypeChange
}) {
  // Main view mode: 'build' (Build Studio) or 'url' (Custom Preview URL)
  const isUploadedAsset = previewUrl?.startsWith('/uploads/') || previewUrl?.includes('/uploads/');
  const [activeMode, setActiveMode] = useState('build');

  // Under Build: selected media type: 'image', 'model', 'video'
  const [buildType, setBuildType] = useState('model');

  // Under 3D Model: 'convert_image' or 'upload_model'
  const [modelMode, setModelMode] = useState('convert_image');

  // Fallback plate style for the legacy direct converter
  const [plateColor, setPlateColor] = useState('auto');

  // Upload/Processing state
  const [isProcessing, setIsProcessing] = useState(false);
  const [progressPercent, setProgressPercent] = useState(0);
  const [progressStatus, setProgressStatus] = useState('');
  const [processingStats, setProcessingStats] = useState(null);

  // ---- Dish detection popup state ----
  const [analysis, setAnalysis] = useState(null);
  const [detectOpen, setDetectOpen] = useState(false);
  const [foodRows, setFoodRows] = useState([]);
  const [extraCounts, setExtraCounts] = useState({});
  const [servingKey, setServingKey] = useState('plate');
  const [servingColor, setServingColor] = useState([236, 232, 225]);
  const [missingInput, setMissingInput] = useState('');
  const [libraryQuery, setLibraryQuery] = useState('');
  const [libraryResults, setLibraryResults] = useState([]);
  const [libraryLoading, setLibraryLoading] = useState(false);

  // Hidden file input refs
  const imageInputRef = useRef(null);
  const videoInputRef = useRef(null);
  const modelInputRef = useRef(null);
  const imageTo3dInputRef = useRef(null);

  // Auto-detect preview URL type and ALWAYS open build studio for uploaded assets
  useEffect(() => {
    if (!previewUrl) return;
    const urlLower = previewUrl.toLowerCase();

    if (previewUrl.includes('/uploads/')) {
      setActiveMode('build');
    }

    if (urlLower.endsWith('.glb') || urlLower.endsWith('.gltf')) {
      setBuildType('model');
      if (onMediaTypeChange) onMediaTypeChange('3d_model');
    } else if (urlLower.endsWith('.mp4') || urlLower.endsWith('.webm') || urlLower.endsWith('.mov')) {
      setBuildType('video');
      if (onMediaTypeChange) onMediaTypeChange('360_video');
    } else {
      setBuildType('image');
      if (onMediaTypeChange) onMediaTypeChange('2d_image');
    }
  }, [previewUrl, onMediaTypeChange]);

  const simulateProgress = (stages) => {
    setProgressPercent(10);
    setProgressStatus(stages[0] || 'Uploading...');

    const interval = setInterval(() => {
      setProgressPercent((prev) => {
        if (prev >= 88) {
          clearInterval(interval);
          return 88;
        }
        const next = prev + Math.floor(Math.random() * 18) + 8;
        if (next > 40 && stages[1]) setProgressStatus(stages[1]);
        if (next > 70 && stages[2]) setProgressStatus(stages[2]);
        return Math.min(next, 88);
      });
    }, 180);

    return () => {
      clearInterval(interval);
      setProgressPercent(100);
      setProgressStatus(stages[stages.length - 1] || 'Completed!');
    };
  };

  // 1. Handle Image Upload & Compression
  const handleImageUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      toast.error('Please choose a valid image file (PNG, JPG, WEBP, etc.)');
      return;
    }

    setIsProcessing(true);
    const finishProgress = simulateProgress([
      'Uploading image...',
      'Optimizing & compressing to WebP...',
      'Finalizing lightweight asset...'
    ]);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await axios.post(`${API}/media/upload-image`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      finishProgress();
      setProcessingStats({
        type: 'image',
        originalSize: res.data.original_size,
        compressedSize: res.data.compressed_size,
        savingsPercent: res.data.savings_percent,
        format: res.data.format,
        dimensions: res.data.dimensions
      });

      onUrlChange(res.data.url);
      if (onMediaTypeChange) onMediaTypeChange('2d_image');
      toast.success(`Image compressed! Saved ${res.data.savings_percent}% size.`);
    } catch (err) {
      finishProgress();
      toast.error(err.response?.data?.detail || 'Image compression failed');
    } finally {
      setIsProcessing(false);
      if (imageInputRef.current) imageInputRef.current.value = '';
    }
  };

  // 2. Handle Video Upload & Optimization
  const handleVideoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('video/') && !file.name.match(/\.(mp4|webm|mov|mkv)$/i)) {
      toast.error('Please select a valid video file (.mp4, .webm, .mov)');
      return;
    }

    setIsProcessing(true);
    const finishProgress = simulateProgress([
      'Uploading video...',
      'Compressing with FFmpeg H.264 & Web-Streaming...',
      'Finalizing optimized video...'
    ]);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await axios.post(`${API}/media/upload-video`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      finishProgress();
      setProcessingStats({
        type: 'video',
        originalSize: res.data.original_size,
        compressedSize: res.data.compressed_size,
        savingsPercent: res.data.savings_percent,
        format: res.data.format
      });

      onUrlChange(res.data.url);
      if (onMediaTypeChange) onMediaTypeChange('360_video');
      toast.success(`Video optimized! Saved ${res.data.savings_percent}% file size.`);
    } catch (err) {
      finishProgress();
      toast.error(err.response?.data?.detail || 'Video compression failed');
    } finally {
      setIsProcessing(false);
      if (videoInputRef.current) videoInputRef.current.value = '';
    }
  };

  // 3. Handle Direct 3D Model Upload (.glb/.gltf)
  const handleModelUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.name.match(/\.(glb|gltf)$/i)) {
      toast.error('Please select a 3D model file (.glb or .gltf)');
      return;
    }

    setIsProcessing(true);
    const finishProgress = simulateProgress([
      'Uploading 3D model...',
      'Validating GLTF 2.0 geometry & textures...',
      'Compressing binary GLB container...'
    ]);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await axios.post(`${API}/media/upload-model`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      finishProgress();
      setProcessingStats({
        type: 'model',
        originalSize: res.data.original_size,
        compressedSize: res.data.compressed_size,
        savingsPercent: res.data.savings_percent,
        triangles: res.data.triangles,
        format: 'glb'
      });

      onUrlChange(res.data.url);
      if (onMediaTypeChange) onMediaTypeChange('3d_model');
      toast.success('3D model verified and ready for AR!');
    } catch (err) {
      finishProgress();
      toast.error(err.response?.data?.detail || '3D model processing failed');
    } finally {
      setIsProcessing(false);
      if (modelInputRef.current) modelInputRef.current.value = '';
    }
  };

  // 3b. Legacy direct converter — used only as a safety fallback so a model is
  // never missing if photo analysis is unavailable.
  const legacyConvertImageTo3D = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('plate_color', plateColor);
    if (foodName) formData.append('food_name', foodName);

    const res = await axios.post(`${API}/media/convert-image-to-3d`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });

    setProcessingStats({
      type: 'model_generated',
      thumbnailUrl: res.data.thumbnail_url,
      fileSize: res.data.file_size,
      triangles: res.data.triangles,
      processingTime: res.data.processing_time,
      watertight: res.data.watertight_meshes,
      totalMeshes: res.data.total_meshes,
      engine: 'legacy',
      containerType: res.data.container_type
    });

    onUrlChange(res.data.url);
    if (onMediaTypeChange) onMediaTypeChange('3d_model');
    toast.success(`3D model generated in ${res.data.processing_time}s • ${formatBytes(res.data.file_size)}`);
  };

  const fetchLibrary = async (query) => {
    setLibraryLoading(true);
    try {
      const res = await axios.get(`${API}/media/dish-library`, { params: { q: query || '' } });
      setLibraryResults(res.data?.results || []);
    } catch (err) {
      setLibraryResults([]);
    } finally {
      setLibraryLoading(false);
    }
  };

  // Debounced library search while the popup is open
  useEffect(() => {
    if (!detectOpen) return undefined;
    const t = setTimeout(() => {
      fetchLibrary(libraryQuery.trim());
    }, 300);
    return () => clearTimeout(t);
  }, [libraryQuery, detectOpen]);

  const openDetection = (payload) => {
    setAnalysis(payload);

    // Build the confirmed-item list, collapsing any repeated detection into ONE row so a
    // duplicate reading (same item + type) can never spawn the same dish twice.
    const seen = new Map();
    const rows = [];
    (payload.detected || []).forEach((d, i) => {
      const name = d.name || d.label || 'Item';
      const ident = `${name.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()}|${(d.type || '').toLowerCase()}`;
      if (seen.has(ident)) {
        seen.get(ident).count += (d.count || 1);
        return;
      }
      const row = {
        id: `det_${i}_${d.key}`,
        // ``name`` is what gets modelled — keep the exact wording the detector returned.
        name,
        label: name,
        type: d.type,
        color: d.color,
        count: d.count || 1,
        // Keep the item's detected bounding box so the backend can crop THIS item out of
        // the photo (clean object isolation) before the free Image-to-3D generator runs.
        bbox: d.bbox || (Array.isArray(d.bboxes) ? d.bboxes[0] : undefined),
        confidence: d.confidence,
        detector: d.source,
        checked: true,
        source: 'detected'
      };
      seen.set(ident, row);
      rows.push(row);
    });
    setFoodRows(rows);

    const ex = {};
    (payload.suggested_extras || []).forEach((s) => {
      ex[s.key] = Math.max(ex[s.key] || 0, s.count || 1);
    });
    setExtraCounts(ex);

    setServingKey(payload.serving?.key || 'plate');
    setServingColor(payload.serving?.color || [236, 232, 225]);
    setLibraryQuery('');
    setMissingInput('');
    setDetectOpen(true);
  };

  // 4. Handle Food Photo -> analyse -> detection popup -> unified 3D model
  const handleAnalyzeImage = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      toast.error('Please choose a food image to convert into a 3D model');
      return;
    }

    setIsProcessing(true);
    const finishProgress = simulateProgress([
      'Uploading photo...',
      'Understanding what is on the plate...',
      'Detecting food, serving surface & tableware...'
    ]);

    try {
      const formData = new FormData();
      formData.append('file', file);

      const res = await axios.post(`${API}/media/analyze-food-image`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });

      finishProgress();
      openDetection(res.data);
      toast.success(res.data.message || 'Photo analysed — confirm the items to model');
    } catch (err) {
      finishProgress();
      toast.warning('Detection unavailable — generating the model directly instead');
      try {
        await legacyConvertImageTo3D(file);
      } catch (fallbackErr) {
        toast.error(fallbackErr.response?.data?.detail || '3D generation failed');
      }
    } finally {
      setIsProcessing(false);
      if (imageTo3dInputRef.current) imageTo3dInputRef.current.value = '';
    }
  };

  // ---- popup helpers ----
  const toggleRow = (id) => {
    setFoodRows((prev) => prev.map((r) => (r.id === id ? { ...r, checked: !r.checked } : r)));
  };

  const removeRow = (id) => {
    setFoodRows((prev) => prev.filter((r) => r.id !== id));
  };

  const bumpRowCount = (id, delta) => {
    setFoodRows((prev) =>
      prev.map((r) => (r.id === id ? { ...r, count: Math.max(1, Math.min(8, (r.count || 1) + delta)) } : r))
    );
  };

  const addFoodRow = (item) => {
    const name = item.name || item.label;
    setFoodRows((prev) => [
      ...prev,
      {
        id: `add_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        name,
        label: name,
        matched: item.matched,
        type: item.type || 'unknown',
        color: item.color || [184, 133, 87],
        count: 1,
        checked: true,
        source: 'added'
      }
    ]);
  };

  const handleAddMissing = async () => {
    const name = missingInput.trim();
    if (!name) return;
    setMissingInput('');

    try {
      const res = await axios.get(`${API}/media/dish-library`, { params: { q: name } });
      const hit = (res.data?.results || []).find((r) => r.kind === 'food');
      if (hit) {
        // Keep the *exact* typed wording ("Veg Sandwich" must not collapse to "Sandwich");
        // the library hit only supplies the geometry + material hints.
        addFoodRow({ name, label: name, type: hit.type, color: hit.color, matched: hit.label });
        toast.success(`Added "${name}" — modelled as ${hit.label}`);
      } else {
        addFoodRow({ name, label: name, type: 'unknown', color: [184, 133, 87] });
        toast.info(`Added "${name}" — built from knowledge`);
      }
    } catch (err) {
      addFoodRow({ name, label: name, type: 'unknown', color: [184, 133, 87] });
    }
  };

  const bumpExtra = (key, delta) => {
    const item = (analysis?.additional_items || []).find((i) => i.key === key);
    const max = item?.max || 6;
    setExtraCounts((prev) => {
      const cur = prev[key] || 0;
      const next = Math.max(0, Math.min(max, cur + delta));
      return { ...prev, [key]: next };
    });
  };

  const handleLibraryPick = (entry) => {
    if (entry.kind === 'extra') {
      bumpExtra(entry.key, 1);
      toast.success(`Added ${entry.label}`);
    } else {
      addFoodRow({ label: entry.label, type: entry.type, color: entry.color });
      toast.success(`Added ${entry.label}`);
    }
  };

  // 5. Build ONE unified, genuinely 3D model from the confirmed list
  const handleCompose = async () => {
    const foods = foodRows
      .filter((r) => r.checked)
      .map((r) => ({
        name: r.name,
        type: r.type,
        color: r.color,
        count: r.count || 1,
        // The per-item detection box drives clean object isolation on the backend.
        bbox: r.bbox
      }));
    const extras = Object.entries(extraCounts)
      .filter(([, c]) => c > 0)
      .map(([key, count]) => ({ key, count }));

    if (!foods.length && !extras.length) {
      toast.error('Select at least one item to model');
      return;
    }

    setDetectOpen(false);
    setIsProcessing(true);
    const finishProgress = simulateProgress([
      'Laying out the dish on the serving surface...',
      'Building unified 3D geometry with Sculpta...',
      'Rendering PBR materials & packaging GLB...'
    ]);

    try {
      const spec = {
        serving: servingKey,
        serving_color: servingColor,
        foods,
        extras,
        // hand the original photo to the backend so the free / open-source
        // Image-to-3D stage (Hunyuan3D / Pixal3D / TripoSR) can be used when configured
        image: analysis?.image_url || (isUploadedAsset ? previewUrl : undefined)
      };
      const res = await axios.post(`${API}/media/compose-dish-3d`, spec, {
        headers: { 'Content-Type': 'application/json' }
      });
      const d = res.data;

      finishProgress();
      setProcessingStats({
        type: 'model_generated',
        thumbnailUrl: d.thumbnail_url,
        fileSize: d.file_size,
        triangles: d.triangles,
        processingTime: d.processing_time,
        watertight: d.watertight ? d.total_meshes : 0,
        totalMeshes: d.total_meshes,
        engine: d.engine,
        parts: d.parts
      });

      onUrlChange(d.url);
      if (onMediaTypeChange) onMediaTypeChange('3d_model');
      toast.success(
        `Unified 3D dish built with ${d.total_meshes} solid parts (${d.engine}) in ${d.processing_time}s`
      );
    } catch (err) {
      finishProgress();
      toast.error(err.response?.data?.detail || 'Dish composition failed');
      setDetectOpen(true);
    } finally {
      setIsProcessing(false);
    }
  };

  // Resolve media preview URL for display
  const resolvedUrl = previewUrl?.startsWith('/uploads/')
    ? `${BACKEND_URL}${previewUrl}`
    : previewUrl;

  const isModel = previewUrl?.toLowerCase().endsWith('.glb') || previewUrl?.toLowerCase().endsWith('.gltf');
  const isVideo = previewUrl?.toLowerCase().endsWith('.mp4') || previewUrl?.toLowerCase().endsWith('.webm');
  const isImage = previewUrl && !isModel && !isVideo;

  const checkedFoodCount = foodRows.filter((r) => r.checked).length;
  const extraTotal = Object.values(extraCounts).reduce((a, b) => a + (b || 0), 0);

  return (
    <div className="space-y-4 rounded-xl border border-orange-200/80 dark:border-border/80 bg-gradient-to-b from-orange-50/40 via-white to-amber-50/30 dark:from-muted/30 dark:via-card dark:to-muted/20 p-4 shadow-sm">
      {/* Top Toggle: Custom URL vs Build Studio */}
      <div className="flex items-center justify-between pb-2 border-b border-orange-100 dark:border-border">
        <div className="flex items-center space-x-1.5">
          <Sparkles className="w-4 h-4 text-orange-500 animate-pulse" />
          <Label className="text-sm font-semibold text-gray-900 dark:text-foreground">
            Custom Asset Creation
          </Label>
        </div>

        <div className="inline-flex rounded-lg bg-gray-100 dark:bg-muted p-1 border border-gray-200/60 dark:border-border">
          <button
            type="button"
            onClick={() => setActiveMode('url')}
            className={`flex items-center space-x-1.5 px-3 py-1 text-xs font-medium rounded-md transition-all duration-150 ${activeMode === 'url'
                ? 'bg-white dark:bg-card text-orange-600 dark:text-orange-400 shadow-sm'
                : 'text-gray-600 dark:text-muted-foreground hover:text-gray-900 dark:hover:text-foreground'
              }`}
          >
            <LinkIcon className="w-3.5 h-3.5" />
            <span>Custom Preview URL</span>
          </button>

          <button
            type="button"
            onClick={() => setActiveMode('build')}
            className={`flex items-center space-x-1.5 px-3 py-1 text-xs font-medium rounded-md transition-all duration-150 ${activeMode === 'build'
                ? 'bg-gradient-to-r from-orange-500 to-amber-500 text-white shadow-sm'
                : 'text-gray-600 dark:text-muted-foreground hover:text-gray-900 dark:hover:text-foreground'
              }`}
          >
            <Zap className="w-3.5 h-3.5" />
            <span>Build / Studio</span>
          </button>
        </div>
      </div>

      {/* MODE 1: Direct Custom Preview URL */}
      {activeMode === 'url' && (
        <div className="space-y-3 pt-1">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <Label htmlFor="preview_url_input" className="text-xs font-medium text-gray-700 dark:text-gray-300">
                Direct Media URL
              </Label>
              {previewUrl && !isUploadedAsset && (
                <Badge variant="outline" className="text-[10px] px-1.5 py-0 border-orange-200 text-orange-600 dark:text-orange-400">
                  {isModel ? '🧊 3D GLB Model' : isVideo ? '🎬 Video Asset' : '🖼️ 2D Image'}
                </Badge>
              )}
              {isUploadedAsset && (
                <Badge className="bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-400 text-[10px] border-none font-medium">
                  Build Studio Asset Active
                </Badge>
              )}
            </div>
            <Input
              id="preview_url_input"
              name="preview_url"
              value={isUploadedAsset ? '' : (previewUrl || '')}
              onChange={(e) => onUrlChange(e.target.value)}
              placeholder={isUploadedAsset ? 'Uploaded asset active in Build Studio. Enter external URL to replace...' : 'Paste external URL (.glb, .mp4, or image link)...'}
              className="dark:bg-muted dark:border-border dark:text-foreground text-sm font-mono"
            />
          </div>
          <p className="text-xs text-gray-500 dark:text-muted-foreground flex items-center">
            <Info className="w-3.5 h-3.5 mr-1 text-blue-500 flex-shrink-0" />
            Paste a direct URL to a <span className="font-semibold mx-1">.glb</span> model, <span className="font-semibold mx-1">.mp4</span> video, or image.
          </p>
        </div>
      )}

      {/* MODE 2: Build / Studio */}
      {activeMode === 'build' && (
        <div className="space-y-4 pt-1">
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              onClick={() => setBuildType('image')}
              className={`flex flex-col items-center justify-center p-2.5 rounded-lg border text-center transition-all duration-200 ${buildType === 'image'
                  ? 'border-orange-500 bg-orange-50/70 dark:bg-orange-950/30 text-orange-600 dark:text-orange-400 ring-2 ring-orange-400/20 shadow-sm'
                  : 'border-gray-200 dark:border-border bg-white dark:bg-card hover:border-gray-300 dark:hover:border-border/80 text-gray-700 dark:text-gray-300'
                }`}
            >
              <Camera className="w-5 h-5 mb-1 text-orange-500" />
              <span className="text-xs font-semibold">Image</span>
              <span className="text-[10px] text-gray-500 dark:text-muted-foreground">Auto-compressed WebP</span>
            </button>

            <button
              type="button"
              onClick={() => setBuildType('model')}
              className={`flex flex-col items-center justify-center p-2.5 rounded-lg border text-center transition-all duration-200 relative ${buildType === 'model'
                  ? 'border-orange-500 bg-orange-50/70 dark:bg-orange-950/30 text-orange-600 dark:text-orange-400 ring-2 ring-orange-400/20 shadow-sm'
                  : 'border-gray-200 dark:border-border bg-white dark:bg-card hover:border-gray-300 dark:hover:border-border/80 text-gray-700 dark:text-gray-300'
                }`}
            >
              <div className="absolute -top-1.5 -right-1 bg-gradient-to-r from-orange-500 to-amber-500 text-white text-[9px] font-bold px-1.5 py-0.2 rounded-full uppercase tracking-wider">
                AR
              </div>
              <Box className="w-5 h-5 mb-1 text-amber-500" />
              <span className="text-xs font-semibold">3D Model</span>
              <span className="text-[10px] text-gray-500 dark:text-muted-foreground">GLB or Image-to-3D</span>
            </button>

            <button
              type="button"
              onClick={() => setBuildType('video')}
              className={`flex flex-col items-center justify-center p-2.5 rounded-lg border text-center transition-all duration-200 ${buildType === 'video'
                  ? 'border-orange-500 bg-orange-50/70 dark:bg-orange-950/30 text-orange-600 dark:text-orange-400 ring-2 ring-orange-400/20 shadow-sm'
                  : 'border-gray-200 dark:border-border bg-white dark:bg-card hover:border-gray-300 dark:hover:border-border/80 text-gray-700 dark:text-gray-300'
                }`}
            >
              <Video className="w-5 h-5 mb-1 text-orange-500" />
              <span className="text-xs font-semibold">Video</span>
              <span className="text-[10px] text-gray-500 dark:text-muted-foreground">H.264 Fast Stream</span>
            </button>
          </div>

          {/* Processing Progress Bar */}
          {isProcessing && (
            <div className="p-3 bg-white dark:bg-card rounded-lg border border-orange-200 dark:border-border shadow-sm space-y-2 animate-in fade-in">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-orange-600 dark:text-orange-400 flex items-center">
                  <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                  {progressStatus}
                </span>
                <span className="font-mono text-gray-600 dark:text-muted-foreground">{progressPercent}%</span>
              </div>
              <Progress value={progressPercent} className="h-1.5 bg-orange-100 dark:bg-muted" />
            </div>
          )}

          {/* BUILD TAB 1: 2D IMAGE */}
          {buildType === 'image' && !isProcessing && (
            <div className="space-y-3">
              <input ref={imageInputRef} type="file" accept="image/*" onChange={handleImageUpload} className="hidden" />
              <div
                onClick={() => imageInputRef.current?.click()}
                className="border-2 border-dashed border-orange-200 hover:border-orange-400 dark:border-border dark:hover:border-orange-500 rounded-xl p-5 text-center cursor-pointer bg-white/70 dark:bg-card/70 hover:bg-orange-50/40 dark:hover:bg-muted/40 transition-colors"
              >
                <div className="w-10 h-10 bg-orange-100 dark:bg-orange-950/50 rounded-full flex items-center justify-center mx-auto mb-2 text-orange-600 dark:text-orange-400">
                  <Upload className="w-5 h-5" />
                </div>
                <h4 className="text-xs font-semibold text-gray-900 dark:text-foreground mb-0.5">
                  Click to Upload Food Image
                </h4>
                <p className="text-[11px] text-gray-500 dark:text-muted-foreground">
                  PNG, JPG, WEBP • Automatically compressed into lightweight WebP
                </p>
              </div>
            </div>
          )}

          {/* BUILD TAB 2: VIDEO */}
          {buildType === 'video' && !isProcessing && (
            <div className="space-y-3">
              <input
                ref={videoInputRef}
                type="file"
                accept="video/mp4,video/webm,video/quicktime"
                onChange={handleVideoUpload}
                className="hidden"
              />
              <div
                onClick={() => videoInputRef.current?.click()}
                className="border-2 border-dashed border-orange-200 hover:border-orange-400 dark:border-border dark:hover:border-orange-500 rounded-xl p-5 text-center cursor-pointer bg-white/70 dark:bg-card/70 hover:bg-orange-50/40 dark:hover:bg-muted/40 transition-colors"
              >
                <div className="w-10 h-10 bg-orange-100 dark:bg-orange-950/50 rounded-full flex items-center justify-center mx-auto mb-2 text-orange-600 dark:text-orange-400">
                  <Video className="w-5 h-5" />
                </div>
                <h4 className="text-xs font-semibold text-gray-900 dark:text-foreground mb-0.5">
                  Click to Upload Video (.mp4, .webm)
                </h4>
                <p className="text-[11px] text-gray-500 dark:text-muted-foreground">
                  Compressed with FFmpeg H.264 & Web-Streaming for smooth 360° AR playback
                </p>
              </div>
            </div>
          )}

          {/* BUILD TAB 3: 3D MODEL */}
          {buildType === 'model' && !isProcessing && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 p-1 bg-gray-100 dark:bg-muted rounded-lg border border-gray-200/80 dark:border-border">
                <button
                  type="button"
                  onClick={() => setModelMode('convert_image')}
                  className={`flex items-center justify-center space-x-1.5 py-1.5 px-2 rounded-md text-xs font-semibold transition-all ${modelMode === 'convert_image'
                      ? 'bg-gradient-to-r from-orange-500 to-amber-500 text-white shadow-sm'
                      : 'text-gray-600 dark:text-muted-foreground hover:text-gray-900 dark:hover:text-foreground'
                    }`}
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>Convert Image to 3D</span>
                </button>

                <button
                  type="button"
                  onClick={() => setModelMode('upload_model')}
                  className={`flex items-center justify-center space-x-1.5 py-1.5 px-2 rounded-md text-xs font-semibold transition-all ${modelMode === 'upload_model'
                      ? 'bg-white dark:bg-card text-orange-600 dark:text-orange-400 shadow-sm'
                      : 'text-gray-600 dark:text-muted-foreground hover:text-gray-900 dark:hover:text-foreground'
                    }`}
                >
                  <Box className="w-3.5 h-3.5" />
                  <span>Upload 3D File (.glb)</span>
                </button>
              </div>

              {modelMode === 'convert_image' && (
                <div className="space-y-3">
                  <input
                    ref={imageTo3dInputRef}
                    type="file"
                    accept="image/*"
                    onChange={handleAnalyzeImage}
                    className="hidden"
                  />

                  <div className="flex items-center justify-between px-1 text-xs">
                    <span className="text-gray-600 dark:text-muted-foreground flex items-center font-medium">
                      <Sliders className="w-3 h-3 mr-1 text-orange-500" />
                      Fallback presentation style:
                    </span>
                    <div className="flex space-x-1.5">
                      {[
                        { id: 'auto', label: '✨ Auto' },
                        { id: 'white', label: 'White' },
                        { id: 'slate', label: 'Slate' },
                        { id: 'wood', label: 'Wood' }
                      ].map((style) => (
                        <button
                          key={style.id}
                          type="button"
                          onClick={() => setPlateColor(style.id)}
                          className={`px-2 py-0.5 rounded text-[10px] font-medium transition-all ${plateColor === style.id
                              ? 'bg-orange-500 text-white font-semibold shadow-sm'
                              : 'bg-white dark:bg-card text-gray-600 dark:text-muted-foreground border border-gray-200 dark:border-border'
                            }`}
                        >
                          {style.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div
                    onClick={() => imageTo3dInputRef.current?.click()}
                    className="border-2 border-dashed border-amber-300 hover:border-orange-500 dark:border-amber-900/60 dark:hover:border-amber-600 rounded-xl p-5 text-center cursor-pointer bg-amber-50/50 dark:bg-amber-950/20 hover:bg-amber-100/40 dark:hover:bg-amber-900/30 transition-all duration-200 group"
                  >
                    <div className="w-12 h-12 bg-gradient-to-tr from-amber-400 to-orange-500 text-white rounded-full flex items-center justify-center mx-auto mb-2 shadow-sm group-hover:scale-105 transition-transform">
                      <Wand2 className="w-6 h-6" />
                    </div>
                    <h4 className="text-xs font-bold text-gray-900 dark:text-foreground mb-0.5">
                      Upload Food Photo to Detect &amp; Build a 3D Dish
                    </h4>
                    <p className="text-[11px] text-gray-600 dark:text-muted-foreground max-w-sm mx-auto">
                      We first work out what is actually on the plate, show it to you to confirm,
                      then build ONE unified, fully three-dimensional AR model with real front &amp; back
                      geometry. Runs locally — no cloud or GPU required.
                    </p>
                  </div>
                </div>
              )}

              {modelMode === 'upload_model' && (
                <div className="space-y-3">
                  <input ref={modelInputRef} type="file" accept=".glb,.gltf" onChange={handleModelUpload} className="hidden" />
                  <div
                    onClick={() => modelInputRef.current?.click()}
                    className="border-2 border-dashed border-orange-200 hover:border-orange-400 dark:border-border dark:hover:border-orange-500 rounded-xl p-5 text-center cursor-pointer bg-white/70 dark:bg-card/70 hover:bg-orange-50/40 dark:hover:bg-muted/40 transition-colors"
                  >
                    <div className="w-10 h-10 bg-orange-100 dark:bg-orange-950/50 rounded-full flex items-center justify-center mx-auto mb-2 text-orange-600 dark:text-orange-400">
                      <Box className="w-5 h-5" />
                    </div>
                    <h4 className="text-xs font-semibold text-gray-900 dark:text-foreground mb-0.5">
                      Click to Upload 3D Model File (.glb)
                    </h4>
                    <p className="text-[11px] text-gray-500 dark:text-muted-foreground">
                      Direct binary GLTF format • Verified for A-Frame and AR.js compatibility
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Active Asset Preview Card */}
          {previewUrl && (
            <div className="p-3 bg-white dark:bg-card rounded-xl border border-orange-200 dark:border-border shadow-sm space-y-2.5 animate-in fade-in">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-1.5">
                  <CheckCircle2 className="w-4 h-4 text-green-500" />
                  <span className="text-xs font-semibold text-gray-900 dark:text-foreground">
                    Active Preview Asset Attached
                  </span>
                </div>
                <div className="flex items-center space-x-1">
                  <Badge className="bg-emerald-100 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-400 text-[10px] font-bold border-none">
                    {isModel ? '🧊 3D Model' : isVideo ? '🎬 Video' : '🖼️ 2D Image'}
                  </Badge>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="h-6 w-6 text-red-500 hover:bg-red-50 dark:hover:bg-red-950/20"
                    onClick={() => {
                      onUrlChange('');
                      setProcessingStats(null);
                    }}
                    title="Remove asset"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              </div>

              <div className="rounded-lg overflow-hidden bg-gray-50 dark:bg-muted/40 border border-gray-100 dark:border-border flex items-center justify-center p-2 max-h-48">
                {isImage && (
                  <img src={resolvedUrl} alt="Custom preview" className="max-h-40 max-w-full object-contain rounded-md" />
                )}
                {isVideo && (
                  <video src={resolvedUrl} controls muted className="max-h-40 max-w-full rounded-md" />
                )}
                {isModel && (
                  <div className="w-full rounded-md overflow-hidden bg-gradient-to-b from-gray-900 to-black relative flex items-center justify-center" style={{ minHeight: '220px', height: '220px' }}>
                    <model-viewer
                      src={resolvedUrl}
                      loading="lazy"
                      reveal="auto"
                      camera-controls
                      environment-image="neutral"
                      tone-mapping="aces"
                      exposure="1.05"
                      shadow-intensity="0.9"
                      shadow-softness="1"
                      interpolation-decay="120"
                      camera-orbit="0deg 72deg auto"
                      field-of-view="30deg"
                      interaction-prompt="none"
                      touch-action="pan-y"
                      style={{ width: '100%', height: '100%' }}
                    ></model-viewer>
                  </div>
                )}
              </div>

              {processingStats && (
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-1 text-[11px]">
                  {processingStats.originalSize && processingStats.compressedSize && (
                    <div className="bg-gray-50 dark:bg-muted p-1.5 rounded-md">
                      <span className="text-gray-500 dark:text-muted-foreground block text-[10px]">Compression:</span>
                      <span className="font-semibold text-gray-800 dark:text-gray-200">
                        {formatBytes(processingStats.originalSize)} → {formatBytes(processingStats.compressedSize)}
                      </span>
                    </div>
                  )}

                  {processingStats.savingsPercent !== undefined && (
                    <div className="bg-emerald-50 dark:bg-emerald-950/30 p-1.5 rounded-md text-emerald-700 dark:text-emerald-400">
                      <span className="block text-[10px]">Saved Size:</span>
                      <span className="font-bold flex items-center">
                        <Zap className="w-3 h-3 mr-0.5" />
                        {processingStats.savingsPercent}% lighter
                      </span>
                    </div>
                  )}

                  {processingStats.fileSize && (
                    <div className="bg-amber-50 dark:bg-amber-950/30 p-1.5 rounded-md text-amber-700 dark:text-amber-400">
                      <span className="block text-[10px]">GLB Size:</span>
                      <span className="font-bold">{formatBytes(processingStats.fileSize)}</span>
                    </div>
                  )}

                  {processingStats.triangles && (
                    <div className="bg-gray-50 dark:bg-muted p-1.5 rounded-md text-gray-700 dark:text-gray-300">
                      <span className="block text-[10px]">3D Geometry:</span>
                      <span className="font-semibold">{processingStats.triangles.toLocaleString()} Triangles</span>
                    </div>
                  )}

                  {processingStats.engine && (
                    <div className="bg-gray-50 dark:bg-muted p-1.5 rounded-md text-gray-700 dark:text-gray-300">
                      <span className="block text-[10px]">Engine:</span>
                      <span className="font-semibold capitalize">{processingStats.engine}</span>
                    </div>
                  )}

                  {processingStats.watertight !== undefined && processingStats.totalMeshes > 0 && (
                    <div className="bg-gray-50 dark:bg-muted p-1.5 rounded-md text-gray-700 dark:text-gray-300">
                      <span className="block text-[10px]">Solid parts / watertight:</span>
                      <span className="font-semibold">{processingStats.watertight}/{processingStats.totalMeshes}</span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* ---- DETECTION POPUP ---- */}
      <Dialog open={detectOpen} onOpenChange={setDetectOpen}>
        <DialogContent
          overlayClassName="z-[100]"
          className="max-w-2xl w-[95vw] max-h-[88vh] overflow-y-auto z-[100]"
        >
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-base">
              <Sparkles className="w-4 h-4 text-orange-500" />
              Here&apos;s what we found in your photo
            </DialogTitle>
            <DialogDescription className="text-xs">
              {analysis?.message} — tick what belongs, add anything we missed, then build ONE unified 3D model.
            </DialogDescription>
          </DialogHeader>

          {analysis && (
            <div className="space-y-5">
              {/* Detected items */}
              <section className="space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold text-gray-900 dark:text-foreground flex items-center gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                    Found on the plate
                  </h4>
                  <Badge variant="outline" className="text-[10px]">
                    {checkedFoodCount} selected
                  </Badge>
                </div>

                {foodRows.length === 0 ? (
                  <p className="text-xs text-gray-500 dark:text-muted-foreground italic">
                    Nothing detected automatically — add items below.
                  </p>
                ) : (
                  <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                    {foodRows.map((row) => (
                      <div
                        key={row.id}
                        className={`flex items-center gap-2 rounded-lg border px-2 py-1.5 ${
                          row.checked ? 'border-orange-300 bg-orange-50/50 dark:bg-orange-950/20' : 'border-gray-200 dark:border-border'
                        }`}
                      >
                        <Checkbox checked={row.checked} onCheckedChange={() => toggleRow(row.id)} />
                        <span
                          className="w-3.5 h-3.5 rounded-full border border-black/10 flex-shrink-0"
                          style={{ backgroundColor: rgbCss(row.color) }}
                        />
                        <span className="flex-1 text-sm text-gray-900 dark:text-foreground truncate">{row.label}</span>
                        <Badge className="text-[9px] capitalize bg-gray-100 dark:bg-muted text-gray-600 dark:text-gray-300 border-none">
                          {row.type}
                        </Badge>
                        {row.source === 'added' && (
                          <Badge className="text-[9px] bg-amber-100 text-amber-800 dark:bg-amber-950/40 dark:text-amber-400 border-none">
                            added
                          </Badge>
                        )}
                        {row.source === 'detected' && row.detector && row.detector !== 'heuristic' && (
                          <Badge
                            className="text-[9px] bg-sky-100 text-sky-700 dark:bg-sky-950/40 dark:text-sky-300 border-none"
                            title={`Identified by the local ${row.detector} vision model`}
                          >
                            {row.detector}
                          </Badge>
                        )}
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            onClick={() => bumpRowCount(row.id, -1)}
                            className="w-5 h-5 rounded border border-gray-200 dark:border-border flex items-center justify-center text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-muted"
                          >
                            <Minus className="w-3 h-3" />
                          </button>
                          <span className="w-4 text-center text-xs font-semibold">{row.count}</span>
                          <button
                            type="button"
                            onClick={() => bumpRowCount(row.id, 1)}
                            className="w-5 h-5 rounded border border-gray-200 dark:border-border flex items-center justify-center text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-muted"
                          >
                            <Plus className="w-3 h-3" />
                          </button>
                        </div>
                        <button
                          type="button"
                          onClick={() => removeRow(row.id)}
                          className="text-gray-400 hover:text-red-500"
                          title="Remove"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Missed items textbox */}
              <section className="space-y-2">
                <Label className="text-xs font-semibold text-gray-900 dark:text-foreground">
                  Missed something? Type it (you can add several)
                </Label>
                <div className="flex gap-2">
                  <Input
                    value={missingInput}
                    onChange={(e) => setMissingInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleAddMissing();
                      }
                    }}
                    placeholder="e.g. paneer tikka, extra lime, mint chutney…"
                    className="text-sm"
                  />
                  <Button type="button" onClick={handleAddMissing} variant="outline" className="flex-shrink-0">
                    <Plus className="w-4 h-4 mr-1" />
                    Add
                  </Button>
                </div>
                <p className="text-[11px] text-gray-500 dark:text-muted-foreground">
                  We look it up in our library first, then rebuild it from knowledge if it&apos;s new.
                </p>
              </section>

              {/* Library search */}
              <section className="space-y-2">
                <Label className="text-xs font-semibold text-gray-900 dark:text-foreground flex items-center gap-1.5">
                  <Search className="w-3.5 h-3.5 text-orange-500" />
                  Search our library
                </Label>
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-gray-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <Input
                    value={libraryQuery}
                    onChange={(e) => setLibraryQuery(e.target.value)}
                    placeholder="Search foods & tableware…"
                    className="text-sm pl-8"
                  />
                  {libraryLoading && (
                    <Loader2 className="w-3.5 h-3.5 text-orange-500 absolute right-2.5 top-1/2 -translate-y-1/2 animate-spin" />
                  )}
                </div>
                <div className="max-h-40 overflow-y-auto rounded-lg border border-gray-200 dark:border-border divide-y divide-gray-100 dark:divide-border">
                  {libraryResults.length === 0 ? (
                    <p className="text-[11px] text-gray-500 dark:text-muted-foreground p-2 italic">
                      {libraryLoading ? 'Searching…' : 'No matches — try another word.'}
                    </p>
                  ) : (
                    libraryResults.map((entry) => (
                      <button
                        key={`${entry.kind}_${entry.key}`}
                        type="button"
                        onClick={() => handleLibraryPick(entry)}
                        className="w-full flex items-center gap-2 px-2 py-1.5 text-left hover:bg-orange-50/60 dark:hover:bg-muted/60 transition-colors"
                      >
                        <span
                          className="w-3.5 h-3.5 rounded-full border border-black/10 flex-shrink-0"
                          style={{ backgroundColor: rgbCss(entry.color) }}
                        />
                        <span className="flex-1 text-xs text-gray-900 dark:text-foreground truncate">{entry.label}</span>
                        <Badge
                          className={`text-[9px] border-none ${
                            entry.kind === 'extra'
                              ? 'bg-blue-100 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300'
                              : 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400'
                          }`}
                        >
                          {entry.kind === 'extra' ? 'extra' : entry.type}
                        </Badge>
                        <Plus className="w-3.5 h-3.5 text-gray-400" />
                      </button>
                    ))
                  )}
                </div>
              </section>

              {/* Serving surface */}
              <section className="space-y-2">
                <Label className="text-xs font-semibold text-gray-900 dark:text-foreground flex items-center gap-1.5">
                  <Utensils className="w-3.5 h-3.5 text-orange-500" />
                  Serving surface
                  {analysis.serving?.detected && (
                    <Badge className="text-[9px] bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400 border-none">
                      detected
                    </Badge>
                  )}
                </Label>
                <div className="flex flex-wrap gap-2">
                  {(analysis.serving_surfaces || []).map((s) => (
                    <button
                      key={s.key}
                      type="button"
                      onClick={() => {
                        setServingKey(s.key);
                        setServingColor(s.color);
                      }}
                      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-xs font-medium transition-all ${
                        servingKey === s.key
                          ? 'border-orange-500 bg-orange-50/70 dark:bg-orange-950/30 text-orange-600 dark:text-orange-400 ring-2 ring-orange-400/20'
                          : 'border-gray-200 dark:border-border bg-white dark:bg-card text-gray-700 dark:text-gray-300'
                      }`}
                    >
                      <span
                        className="w-3 h-3 rounded-full border border-black/10"
                        style={{ backgroundColor: rgbCss(s.color) }}
                      />
                      {s.label}
                    </button>
                  ))}
                </div>

                {servingKey !== 'none' && (
                  <div className="rounded-lg border border-gray-200 dark:border-border p-2 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] text-gray-600 dark:text-gray-300">
                        {analysis.serving?.detected && sameColor(servingColor, analysis.serving?.color)
                          ? 'Surface colour (auto-detected from your photo)'
                          : 'Surface colour'}
                      </span>
                      <div className="flex items-center gap-2">
                        <input
                          type="color"
                          value={rgbHex(servingColor)}
                          onChange={(e) => setServingColor(hexToRgb(e.target.value))}
                          title="Pick any colour"
                          className="w-7 h-7 rounded border border-gray-200 dark:border-border bg-transparent cursor-pointer p-0"
                        />
                        <button
                          type="button"
                          onClick={() => setServingColor(analysis.serving?.color || [236, 232, 225])}
                          className="text-[10px] text-orange-600 dark:text-orange-400 hover:underline"
                        >
                          Reset to auto
                        </button>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(analysis.serving_palette || []).map((c) => (
                        <button
                          key={c.key}
                          type="button"
                          title={c.label}
                          onClick={() => setServingColor(c.color)}
                          className={`w-6 h-6 rounded-full border transition-all ${
                            sameColor(servingColor, c.color)
                              ? 'border-orange-500 ring-2 ring-orange-400/30'
                              : 'border-black/10 hover:ring-2 hover:ring-orange-300/30'
                          }`}
                          style={{ backgroundColor: rgbCss(c.color) }}
                        />
                      ))}
                    </div>
                    <p className="text-[10px] text-gray-500 dark:text-muted-foreground">
                      Plates, bowls and boards take this colour — cutlery always stays stainless steel.
                    </p>
                  </div>
                )}
              </section>

              {/* Additional items with +/- counts */}
              <section className="space-y-2">
                <Label className="text-xs font-semibold text-gray-900 dark:text-foreground">
                  Add tableware &amp; extras {extraTotal > 0 && <span className="text-orange-500">({extraTotal})</span>}
                </Label>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {(analysis.additional_items || []).map((it) => {
                    const count = extraCounts[it.key] || 0;
                    return (
                      <div
                        key={it.key}
                        className={`rounded-lg border p-2 transition-all ${
                          count > 0
                            ? 'border-orange-400 bg-orange-50/50 dark:bg-orange-950/20'
                            : 'border-gray-200 dark:border-border bg-white dark:bg-card'
                        }`}
                      >
                        <div className="flex items-center gap-1.5 mb-1.5">
                          <span className="text-base leading-none">{it.icon}</span>
                          <span className="text-[11px] font-medium text-gray-800 dark:text-gray-200 truncate">
                            {it.label}
                          </span>
                        </div>
                        <div className="flex items-center justify-between">
                          <button
                            type="button"
                            onClick={() => bumpExtra(it.key, -1)}
                            disabled={count <= 0}
                            className="w-6 h-6 rounded-md border border-gray-200 dark:border-border flex items-center justify-center text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                          <span className="text-xs font-bold text-gray-900 dark:text-foreground">{count}</span>
                          <button
                            type="button"
                            onClick={() => bumpExtra(it.key, 1)}
                            disabled={count >= (it.max || 6)}
                            className="w-6 h-6 rounded-md border border-orange-200 dark:border-border flex items-center justify-center text-orange-600 dark:text-orange-400 hover:bg-orange-50 dark:hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed"
                          >
                            <Plus className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              {analysis.image_url && (
                <div className="rounded-lg overflow-hidden border border-gray-100 dark:border-border bg-gray-50 dark:bg-muted/40 p-2">
                  <img
                    src={analysis.image_url.startsWith('/uploads/') ? `${BACKEND_URL}${analysis.image_url}` : analysis.image_url}
                    alt="Analysed food"
                    className="max-h-32 w-full object-contain rounded-md"
                  />
                </div>
              )}
            </div>
          )}

          <DialogFooter className="gap-2">
            <Button type="button" variant="ghost" onClick={() => setDetectOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              onClick={handleCompose}
              className="bg-gradient-to-r from-orange-500 to-amber-500 hover:from-orange-600 hover:to-amber-600 text-white"
            >
              <Wand2 className="w-4 h-4 mr-1.5" />
              Build Unified 3D Model
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
