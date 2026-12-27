import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import axios from 'axios';
import { toast } from 'sonner';
import {
  Accessibility,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bell,
  CalendarClock,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  Layers,
  Loader2,
  MessageCircle,
  MessageSquare,
  PlusCircle,
  Receipt,
  Share2,
  SlidersHorizontal,
  Sparkles,
  Users,
  UtensilsCrossed,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';

import { Button } from '../ui/button';
import { Input } from '../ui/input';
import { Label } from '../ui/label';
import { Switch } from '../ui/switch';
import { Dialog, DialogContent, DialogTrigger } from '../ui/dialog';
import CustomerFeedback from '../feedback/CustomerFeedback';
import SceneRenderer from './SceneRenderer';
import {
  ACCESSIBILITY_FILTERS,
  DEFAULT_GRAPHICS_SETTINGS,
  LIGHTING_OPTIONS,
  LIGHTING_PRESETS,
  OCCASION_TAGS,
  SCENE_TABLE_STATUS,
  WAITER_REASONS,
} from './sceneUtils';
import MenuCardOverlay from './MenuCardOverlay';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const WELCOME_LINE = 'We will have your order ready on time—waiting for you.';

function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

function fmtTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch (e) {
    return '';
  }
}

function minutesUntil(iso) {
  if (!iso) return null;
  return Math.round((new Date(iso).getTime() - Date.now()) / 60000);
}

// Free native browser TTS helper for Maya at Reception (zero paid APIs).
function speakReception(text, enabled) {
  if (!enabled || !text) return;
  try {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    const synth = window.speechSynthesis;
    synth.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.rate = 0.98;
    utter.pitch = 1.05;
    utter.volume = 0.92;
    const voices = synth.getVoices() || [];
    const preferred =
      voices.find((v) => /en-IN/i.test(v.lang)) ||
      voices.find((v) => /female|samantha|zira|karen|veena|heera/i.test(v.name)) ||
      voices.find((v) => /^en/i.test(v.lang));
    if (preferred) utter.voice = preferred;
    synth.speak(utter);
  } catch (e) {
    /* silently ignore if browser blocks TTS */
  }
}

// Audible warm lounge ambient chord pad (pure WebAudio synthesis, 0 external files).
function useAmbientAudio(enabled) {
  const ctxRef = useRef(null);
  const timerRef = useRef(null);
  const masterRef = useRef(null);

  useEffect(() => {
    if (!enabled) {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      if (masterRef.current && ctxRef.current) {
        try {
          masterRef.current.gain.setTargetAtTime(0.0001, ctxRef.current.currentTime, 0.15);
        } catch (e) { /* ignore */ }
      }
      try { window.speechSynthesis?.cancel(); } catch (e) { /* ignore */ }
      return undefined;
    }

    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return undefined;
      const ctx = ctxRef.current || new Ctx();
      ctxRef.current = ctx;
      if (ctx.state === 'suspended') ctx.resume();

      const master = ctx.createGain();
      master.gain.value = 0.14;
      const filter = ctx.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.value = 980;
      master.connect(filter);
      filter.connect(ctx.destination);
      masterRef.current = master;

      // Soft jazz/lounge chord progression: Fmaj7 -> Em7 -> Dm7 -> Cmaj7
      const chords = [
        [174.61, 220.0, 261.63, 329.63],
        [164.81, 196.0, 246.94, 293.66],
        [146.83, 174.61, 220.0, 261.63],
        [130.81, 164.81, 196.0, 246.94],
      ];
      let step = 0;

      const playChord = () => {
        if (!ctxRef.current || ctxRef.current.state === 'closed') return;
        const now = ctx.currentTime;
        const notes = chords[step % chords.length];
        step += 1;
        notes.forEach((freq, i) => {
          const osc = ctx.createOscillator();
          const g = ctx.createGain();
          osc.type = i % 2 === 0 ? 'sine' : 'triangle';
          osc.frequency.value = freq;
          g.gain.setValueAtTime(0.0001, now);
          g.gain.exponentialRampToValueAtTime(0.16 / notes.length, now + 0.8);
          g.gain.exponentialRampToValueAtTime(0.0001, now + 4.4);
          osc.connect(g);
          g.connect(master);
          osc.start(now);
          osc.stop(now + 4.6);
        });
      };

      playChord();
      timerRef.current = setInterval(playChord, 4200);
    } catch (e) {
      /* ignore audio errors */
    }

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      if (masterRef.current && ctxRef.current) {
        try {
          masterRef.current.gain.setTargetAtTime(0.0001, ctxRef.current.currentTime, 0.15);
        } catch (e) { /* ignore */ }
      }
    };
  }, [enabled]);
}

export default function GuestWalkthrough() {
  const { restaurantId } = useParams();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [restaurantName, setRestaurantName] = useState('');
  const [scene, setScene] = useState(null);
  const [settings, setSettings] = useState(null);
  const [menuItems, setMenuItems] = useState([]);

  // Stages: 'outside' -> 'walking_in' -> 'reception' -> 'booked'
  const [stage, setStage] = useState('outside');
  const [hudCollapsed, setHudCollapsed] = useState(false);
  const [activeFloor, setActiveFloor] = useState('all');
  const [celebrateKey, setCelebrateKey] = useState(0);

  const [form, setForm] = useState({ date: todayISO(), partySize: 2, zone: '' });
  const [availability, setAvailability] = useState(null);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [slotIndex, setSlotIndex] = useState(null);

  const [selectedTable, setSelectedTable] = useState(null);
  const [selectedSceneId, setSelectedSceneId] = useState(null);
  const [previewView, setPreviewView] = useState(null);
  const [avatar, setAvatar] = useState(null);
  const [lighting, setLighting] = useState(null);
  const [graphics, setGraphics] = useState(DEFAULT_GRAPHICS_SETTINGS);
  const [showGraphics, setShowGraphics] = useState(false);
  const [ambientOn, setAmbientOn] = useState(false);

  const [guestName, setGuestName] = useState('');
  const [guestEmail, setGuestEmail] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [occasion, setOccasion] = useState('');
  const [accessibility, setAccessibility] = useState([]);
  const [groupRequest, setGroupRequest] = useState(false);
  const [allergyNotes, setAllergyNotes] = useState('');
  const [demoPay, setDemoPay] = useState(true);
  const [cart, setCart] = useState({});
  const [showBookingExtras, setShowBookingExtras] = useState(false);

  const [booking, setBooking] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sessionToken, setSessionToken] = useState(null);
  const [cooldownUntil, setCooldownUntil] = useState(0);
  const [cooldownLeft, setCooldownLeft] = useState(0);
  const [bill, setBill] = useState(null);
  const [showMenuAdd, setShowMenuAdd] = useState(false);
  const [showWaiterChips, setShowWaiterChips] = useState(false);
  const [showFeedbackDialog, setShowFeedbackDialog] = useState(false);

  const walkRef = useRef(null);
  const keysRef = useRef({});
  const avatarRef = useRef(null);
  avatarRef.current = avatar;

  useAmbientAudio(ambientOn);

  // ---- initial load: scene + booking settings + menu ---------------------------
  useEffect(() => {
    let alive = true;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const [sceneRes, settingsRes, menuRes] = await Promise.allSettled([
          axios.get(`${API}/v2/public/restaurants/${restaurantId}/active-scene`),
          axios.get(`${API}/v2/public/restaurants/${restaurantId}/booking-settings`),
          axios.get(`${API}/public/restaurants/${restaurantId}/food-items`),
        ]);
        if (!alive) return;
        if (sceneRes.status === 'fulfilled') {
          const loaded = sceneRes.value.data.scene;
          setScene(loaded);
          setRestaurantName(sceneRes.value.data.restaurant_name || '');
          const depth = loaded?.ground?.size?.[1] || 18;
          const sp = loaded?.spawn_outside?.position || { x: 0, y: 0, z: depth / 2 + 5.6 };
          setAvatar({ x: sp.x, y: sp.y || 0, z: sp.z, ry: Math.PI });
          setPreviewView({
            position: [Math.max(7, (loaded?.ground?.size?.[0] || 18) * 0.36), 6.2, sp.z + 9.2],
            target: [0, 1.8, depth / 2 - 2.0],
          });
        } else {
          setError('no-scene');
        }
        if (settingsRes.status === 'fulfilled') {
          setSettings(settingsRes.value.data);
          if (settingsRes.value.data?.restaurant_name) setRestaurantName(settingsRes.value.data.restaurant_name);
        }
        if (menuRes.status === 'fulfilled') {
          setMenuItems(Array.isArray(menuRes.value.data) ? menuRes.value.data : []);
        }
      } catch (e) {
        if (alive) setError('load');
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [restaurantId]);

  // ---- dynamic MongoDB availability fetch --------------------------------------
  const fetchAvailability = useCallback(
    async (dateVal, partyVal, zoneVal) => {
      setLoadingSlots(true);
      try {
        const res = await axios.get(`${API}/v2/public/restaurants/${restaurantId}/availability`, {
          params: { date: dateVal, party_size: partyVal, zone: zoneVal || undefined },
        });
        setAvailability(res.data);
        const firstOpen = (res.data.slots || []).findIndex((s) => !s.is_past && s.available_count > 0);
        setSlotIndex((prev) => {
          if (prev != null && res.data.slots?.[prev] && res.data.slots[prev].available_count > 0 && !res.data.slots[prev].is_past) {
            return prev;
          }
          return firstOpen >= 0 ? firstOpen : 0;
        });
      } catch (e) {
        toast.error(e.response?.data?.detail || 'Could not load availability');
      } finally {
        setLoadingSlots(false);
      }
    },
    [restaurantId],
  );

  // Auto-load real availability immediately on mount (and when date/party/zone changes).
  useEffect(() => {
    if (!loading && !error) {
      fetchAvailability(form.date, form.partySize, form.zone);
    }
  }, [loading, error, form.date, form.partySize, form.zone, fetchAvailability]);

  // waiter-call cooldown ticker
  useEffect(() => {
    const id = setInterval(() => {
      setCooldownLeft(Math.max(0, Math.ceil((cooldownUntil - Date.now()) / 1000)));
    }, 1000);
    return () => clearInterval(id);
  }, [cooldownUntil]);

  // Smooth waypoint walker helper
  const animatePath = useCallback((waypoints, onDone, stepDuration = 1100) => {
    if (walkRef.current) cancelAnimationFrame(walkRef.current);
    const startPos = avatarRef.current || waypoints[0];
    const pts = [startPos, ...waypoints];
    let seg = 0;
    let segStart = performance.now();

    const tick = (now) => {
      if (seg >= pts.length - 1) {
        if (onDone) onDone();
        return;
      }
      const a = pts[seg];
      const b = pts[seg + 1];
      const dist = Math.hypot((b.x || 0) - (a.x || 0), (b.z || 0) - (a.z || 0));
      const dur = Math.max(450, Math.min(stepDuration, dist * 240));
      const p = Math.min(1, (now - segStart) / dur);
      const e = p < 0.5 ? 2 * p * p : 1 - ((-2 * p + 2) ** 2) / 2;
      const x = (a.x || 0) + ((b.x || 0) - (a.x || 0)) * e;
      const y = (a.y || 0) + ((b.y || 0) - (a.y || 0)) * e;
      const z = (a.z || 0) + ((b.z || 0) - (a.z || 0)) * e;
      const ry = Math.atan2((b.x || 0) - (a.x || 0), (b.z || 0) - (a.z || 0));
      setAvatar({ x, y, z, ry: Number.isFinite(ry) ? ry : Math.PI });
      if (p < 1) {
        walkRef.current = requestAnimationFrame(tick);
      } else {
        seg += 1;
        segStart = now;
        if (typeof b.onArrive === 'function') b.onArrive();
        walkRef.current = requestAnimationFrame(tick);
      }
    };
    walkRef.current = requestAnimationFrame(tick);
  }, []);

  // Cleanup animation on unmount
  useEffect(() => () => { if (walkRef.current) cancelAnimationFrame(walkRef.current); }, []);

  // WASD / Arrow keyboard movement inside the 3D world
  useEffect(() => {
    const onDown = (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
      keysRef.current[e.key.toLowerCase()] = true;
    };
    const onUp = (e) => {
      keysRef.current[e.key.toLowerCase()] = false;
    };
    window.addEventListener('keydown', onDown);
    window.addEventListener('keyup', onUp);

    let raf;
    let last = performance.now();
    const loop = (now) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      const k = keysRef.current;
      let vx = 0;
      let vz = 0;
      if (k.w || k.arrowup) vz -= 1;
      if (k.s || k.arrowdown) vz += 1;
      if (k.a || k.arrowleft) vx -= 1;
      if (k.d || k.arrowright) vx += 1;
      if ((vx !== 0 || vz !== 0) && avatarRef.current) {
        const len = Math.hypot(vx, vz);
        const speed = 5.4;
        const dx = (vx / len) * speed * dt;
        const dz = (vz / len) * speed * dt;
        setAvatar((prev) =>
          prev
            ? { ...prev, x: prev.x + dx, z: prev.z + dz, ry: Math.atan2(dx, dz) }
            : prev,
        );
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => {
      window.removeEventListener('keydown', onDown);
      window.removeEventListener('keyup', onUp);
      cancelAnimationFrame(raf);
    };
  }, []);

  const nudgeAvatar = (dx, dz) => {
    if (walkRef.current) cancelAnimationFrame(walkRef.current);
    setAvatar((prev) =>
      prev
        ? { ...prev, x: prev.x + dx, z: prev.z + dz, ry: Math.atan2(dx, dz) }
        : prev,
    );
  };

  // ---- lively entry sequence: outside -> gate (confetti!) -> left reception ----
  const enterVenue = () => {
    if (!scene) return;
    setStage('walking_in');
    const depth = scene?.ground?.size?.[1] || 18;
    const entry = scene?.entry?.position || { x: 0, y: 0, z: depth / 2 + 0.2 };
    const recStand =
      scene?.reception?.stand_spot || {
        x: (scene?.reception?.position?.x ?? -2.8) + 0.5,
        y: 0,
        z: (scene?.reception?.position?.z ?? depth / 2 - 2.3) + 1.15,
      };
    // Slight forward step inside doorway before curving left to reception (never blocks door)
    const insideAisle = { x: entry.x, y: 0, z: entry.z - 2.0 };

    setPreviewView({
      position: [entry.x + 5.5, 4.6, entry.z + 5.5],
      target: [entry.x, 1.4, entry.z - 1.5],
    });

    animatePath(
      [
        {
          x: entry.x,
          y: 0,
          z: entry.z,
          onArrive: () => {
            setCelebrateKey((k) => k + 1);
            toast.success('Welcome! Enjoy your visit ✨');
            speakReception(`Welcome to ${restaurantName || 'our venue'}! Enjoy your visit.`, ambientOn);
          },
        },
        insideAisle,
        recStand,
      ],
      () => {
        setStage('reception');
        setHudCollapsed(false);
        const recPos = scene?.reception?.position || { x: -2.8, y: 0, z: depth / 2 - 2.3 };
        setPreviewView({
          position: [recStand.x + 3.8, 3.6, recStand.z + 4.8],
          target: [recPos.x, 1.25, recPos.z],
          _k: Date.now(),
        });
        speakReception(
          `Hello, I am Maya at Reception. Please choose your date, party size, and preferred time slot, then tap any green table to preview.`,
          ambientOn,
        );
      },
      1500,
    );
  };

  const slots = availability?.slots || [];
  const currentSlot = slotIndex != null ? slots[slotIndex] : null;
  const availableDbTables = useMemo(() => currentSlot?.available_tables || [], [currentSlot]);

  const sceneTables = useMemo(
    () =>
      [...(scene?.tables || [])].sort((a, b) =>
        String(a.label).localeCompare(String(b.label), undefined, { numeric: true }),
      ),
    [scene],
  );

  // Match real MongoDB tables to 3D scene tables via scene_table_id -> label -> positional fallback
  const { dbForSceneId, sceneIdForDbTable } = useMemo(() => {
    const byScene = new Map();
    const byDb = new Map();
    const byLabel = new Map(sceneTables.map((st) => [String(st.label), st]));
    const bySid = new Map(sceneTables.map((st) => [st.id, st]));

    availableDbTables.forEach((dbT, i) => {
      const match =
        (dbT.scene_table_id && bySid.get(dbT.scene_table_id)) ||
        (dbT.label && byLabel.get(String(dbT.label))) ||
        sceneTables[i];
      if (match) {
        byScene.set(match.id, dbT);
        byDb.set(dbT.table_id, match.id);
      }
    });
    return { dbForSceneId: byScene, sceneIdForDbTable: byDb };
  }, [availableDbTables, sceneTables]);

  const statusById = useMemo(() => {
    const out = {};
    if (!currentSlot) {
      sceneTables.forEach((t) => { out[t.id] = 'free'; });
      return out;
    }
    sceneTables.forEach((t) => {
      out[t.id] = dbForSceneId.has(t.id) ? 'free' : 'occupied';
    });
    return out;
  }, [sceneTables, currentSlot, dbForSceneId]);

  const markerTableIds = useMemo(() => {
    const tag = OCCASION_TAGS.find((o) => o.id === occasion);
    if (!tag || !tag.marker || !selectedSceneId) return [];
    return [selectedSceneId];
  }, [occasion, selectedSceneId]);

  const viewScene = useMemo(() => {
    if (!scene || !lighting) return scene;
    const preset = LIGHTING_PRESETS[lighting];
    if (!preset) return { ...scene, lighting };
    return {
      ...scene,
      lighting,
      lighting_values: preset,
      background: preset.background,
    };
  }, [scene, lighting]);
  const floorLevels = useMemo(() => scene?.floors || [{ level: 0, name: 'Ground Floor', y: 0 }], [scene]);

  const cartLines = useMemo(() => Object.values(cart), [cart]);
  const cartTotal = useMemo(() => cartLines.reduce((s, l) => s + (Number(l.price) || 0) * l.quantity, 0), [cartLines]);

  const allergenWarning = useMemo(() => {
    if (!allergyNotes.trim()) return false;
    const note = allergyNotes.toLowerCase();
    return cartLines.some((l) => note.split(/[,\s]+/).some((w) => w && l.name.toLowerCase().includes(w)));
  }, [allergyNotes, cartLines]);

  const nextSlots = useMemo(
    () =>
      (availability?.slots || [])
        .map((s, i) => ({ ...s, _i: i }))
        .filter((s) => !s.is_past && s.available_count > 0)
        .slice(0, 6),
    [availability],
  );

  // ---- table selection with smooth camera glide --------------------------------
  const pickSceneTable = useCallback(
    (sceneId) => {
      const dbT = dbForSceneId.get(sceneId);
      if (!dbT) {
        toast.info('That table is booked for this slot. Pick any green table.');
        return;
      }
      setSelectedTable(dbT);
      setSelectedSceneId(sceneId);
      const st = sceneTables.find((t) => t.id === sceneId);
      if (st) {
        const y = st.position?.y || 0;
        if (st.floor_level != null && activeFloor !== 'all' && Number(activeFloor) < st.floor_level) {
          setActiveFloor(st.floor_level);
        }
        setPreviewView({
          position: [st.position.x + 2.8, y + 3.2, st.position.z + 3.6],
          target: [st.position.x, y + 0.85, st.position.z],
        });
      }
    },
    [dbForSceneId, sceneTables, activeFloor],
  );

  const handleGroundClick = useCallback(
    (x, z, level = 0) => {
      const floorY = level * (scene?.floor_height || 4.0);
      animatePath([{ x, y: floorY, z }], null, 1300);
    },
    [animatePath, scene?.floor_height],
  );

  const switchFloorView = (val) => {
    setActiveFloor(val);
    const lvl = val === 'all' ? 0 : Number(val);
    const fh = scene?.floor_height || 4.0;
    const [w, d] = scene?.ground?.size || [18, 18];
    setPreviewView({
      position: [w * 0.45, lvl * fh + (val === 'all' ? 12 + floorLevels.length * 2.2 : 11.5), d * 0.72 + 6],
      target: [0, lvl * fh + 0.8, 0],
    });
  };

  const addToCart = (item) =>
    setCart((c) => {
      const cur = c[item.id] || { food_item_id: item.id, name: item.name, price: item.price || 0, quantity: 0 };
      return { ...c, [item.id]: { ...cur, quantity: cur.quantity + 1 } };
    });

  const removeFromCart = (itemId) =>
    setCart((c) => {
      const next = { ...c };
      delete next[itemId];
      return next;
    });

  const removeOneFromCart = (itemId) =>
    setCart((c) => {
      const cur = c[itemId];
      if (!cur) return c;
      if (cur.quantity <= 1) {
        const next = { ...c };
        delete next[itemId];
        return next;
      }
      return { ...c, [itemId]: { ...cur, quantity: cur.quantity - 1 } };
    });

  const resetCamera = useCallback(() => {
    const [w, d] = scene?.ground?.size || [18, 18];
    const lvlCount = scene?.floors?.length || 1;
    setActiveFloor('all');
    setPreviewView({
      position: [w * 0.55, 11 + lvlCount * 2.4, d * 0.92 + 7],
      target: [0, 1.2, 0],
      _k: Date.now(),
    });
    toast.info('Camera reset to overview');
  }, [scene]);

  const openSession = async () => {
    const tableId = booking?.table_id;
    if (!tableId) return null;
    try {
      const res = await axios.post(`${API}/v2/public/tables/${tableId}/session`, { party_size: form.partySize });
      setSessionToken(res.data.token);
      return res.data.token;
    } catch (e) {
      toast.error('Could not open a table session');
      return null;
    }
  };

  const doConfirm = async (slot) => {
    if (!selectedTable) {
      toast.error('Please tap a green table first.');
      return;
    }
    setBusy(true);
    try {
      const hold = await axios.post(`${API}/v2/public/restaurants/${restaurantId}/bookings/hold`, {
        party_size: form.partySize,
        slot_start: slot.start,
        table_id: selectedTable.table_id,
        zone: selectedTable.zone || undefined,
        guest_name: guestName || 'Guest',
      });
      const token = hold.data.token;

      const notes = [];
      if (groupRequest) notes.push('Group / multi-table link request.');
      accessibility.forEach((a) => {
        const f = ACCESSIBILITY_FILTERS.find((x) => x.id === a);
        if (f) notes.push(f.label);
      });

      const confirmRes = await axios.post(`${API}/v2/public/bookings/confirm`, {
        token,
        guest_name: guestName || 'Guest',
        guest_email: guestEmail || 'guest@dishlook.local',
        guest_phone: guestPhone || undefined,
        occasion: occasion || undefined,
        high_chair: accessibility.includes('high_chair'),
        allergy_notes: allergyNotes || undefined,
        special_requests: notes.length ? notes.join(' ') : undefined,
        preorder_items: cartLines.map((l) => ({
          food_item_id: l.food_item_id,
          name: l.name,
          quantity: l.quantity,
          price: Number(l.price) || 0,
        })),
      });

      setBooking({ ...confirmRes.data, token });
      setStage('booked');
      setCelebrateKey((k) => k + 1);
      toast.success(WELCOME_LINE);
      speakReception(
        `Your table ${confirmRes.data.table_label || selectedTable?.label || ''} is confirmed. ${WELCOME_LINE}`,
        ambientOn,
      );

      // Walk the avatar smoothly (using staircases when going upstairs) and seat them!
      const st = sceneTables.find((t) => t.id === selectedSceneId);
      if (st) {
        const y = st.position?.y || 0;
        const targetLvl = st.floor_level ?? 0;
        const curLvl = Math.round((avatarRef.current?.y || 0) / (scene?.floor_height || 4.0));
        const route = [];
        if (targetLvl > curLvl && Array.isArray(scene?.stairs)) {
          for (let l = curLvl; l < targetLvl; l += 1) {
            const stair = scene.stairs.find((s) => s.from_level === l && s.to_level === l + 1);
            if (stair?.waypoints?.length) {
              route.push(...stair.waypoints.map((wp) => ({ x: wp.x, y: wp.y, z: wp.z })));
            }
          }
        }
        route.push({ x: st.position.x + 0.85, y, z: st.position.z + 0.85 });
        if (st.floor_level != null && st.floor_level > 0) setActiveFloor(st.floor_level);
        animatePath(
          route,
          () => {
            setPreviewView({
              position: [st.position.x + 3.2, y + 3.6, st.position.z + 4.2],
              target: [st.position.x, y + 0.85, st.position.z],
              _k: Date.now(),
            });
          },
          1500,
        );
      }
      fetchAvailability(form.date, form.partySize, form.zone);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Booking failed. Please try another slot.');
    } finally {
      setBusy(false);
    }
  };

  const confirmArrived = async () => {
    if (!booking?.token) return;
    setBusy(true);
    try {
      const res = await axios.post(`${API}/v2/public/bookings/arrive`, { token: booking.token });
      setBooking((b) => ({ ...b, status: res.data.status || 'seated' }));
      toast.success('Welcome! Your table is ready.');
      speakReception('Welcome! Your table is ready. Enjoy your dining experience.', ambientOn);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Could not confirm arrival');
    } finally {
      setBusy(false);
    }
  };

  const callWaiter = async (reason) => {
    if (cooldownLeft > 0) return;
    let token = sessionToken;
    if (!token) token = await openSession();
    if (!token) return;
    try {
      await axios.post(`${API}/v2/public/tables/session/${token}/call`, { type: 'waiter', note: reason });
      setCooldownUntil(Date.now() + 60000);
      setShowWaiterChips(false);
      toast.success(`Waiter notified — ${reason}`);
      speakReception(`A waiter has been notified for ${reason}.`, ambientOn);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Call failed');
    }
  };

  const placeOrder = async () => {
    if (cartLines.length === 0) {
      toast.error('Add a dish first.');
      return;
    }
    setBusy(true);
    let token = sessionToken;
    if (!token) token = await openSession();
    if (!token) { setBusy(false); return; }
    try {
      await axios.post(`${API}/v2/public/tables/session/${token}/orders`, {
        lines: cartLines.map((l) => ({
          food_item_id: l.food_item_id,
          name: l.name,
          quantity: l.quantity,
          price: Number(l.price) || 0,
        })),
        channel: 'table_qr',
      });
      toast.success('Order sent to the kitchen');
      speakReception('Your order has been sent to the kitchen.', ambientOn);
      setCart({});
      setShowMenuAdd(false);
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Order failed');
    } finally {
      setBusy(false);
    }
  };

  const requestBill = async () => {
    let token = sessionToken;
    if (!token) token = await openSession();
    if (!token) return;
    setBusy(true);
    try {
      await axios.post(`${API}/v2/public/tables/session/${token}/call`, { type: 'bill', note: 'Guest requested the bill' });
      const res = await axios.get(`${API}/v2/public/tables/session/${token}/bill`);
      setBill(res.data);
      toast.success('Bill requested');
    } catch (e) {
      toast.error('Could not request the bill');
    } finally {
      setBusy(false);
    }
  };

  const shareLocation = async () => {
    const url = booking?.token
      ? `${window.location.origin}/booking/manage?token=${booking.token}`
      : window.location.href;
    try {
      await navigator.clipboard.writeText(url);
      toast.success('Table link copied!');
    } catch (e) {
      toast.info(url);
    }
  };

  const toggleAccessibility = (id) =>
    setAccessibility((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]));

  const currency = settings?.currency_symbol || '₹';
  const arrivalMinutes = booking ? minutesUntil(booking.slot_start) : null;

  // ---- loading / error states --------------------------------------------------
  if (loading) {
    return (
      <div className="fixed inset-0 flex h-screen w-screen items-center justify-center bg-slate-950">
        <div className="text-center">
          <Loader2 className="mx-auto mb-4 h-10 w-10 animate-spin text-amber-400" />
          <p className="text-sm font-medium text-slate-200">Entering the 3D venue…</p>
        </div>
      </div>
    );
  }

  if (error || !scene) {
    return (
      <div className="fixed inset-0 flex h-screen w-screen items-center justify-center bg-slate-950 p-4">
        <div className="w-full max-w-md rounded-2xl border border-white/10 bg-slate-900/90 p-8 text-center backdrop-blur">
          <Layers className="mx-auto mb-4 h-10 w-10 text-slate-500" />
          <h2 className="text-xl font-semibold text-white">3D venue not available yet</h2>
          <p className="mt-2 text-sm text-slate-400">
            This restaurant has not published a 3D venue. You can still book a table the classic way.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Link to={`/menu/${restaurantId}`}>
              <Button variant="outline" className="border-white/20 text-white hover:bg-white/10">
                <ArrowLeft className="mr-2 h-4 w-4" /> Menu
              </Button>
            </Link>
            <Link to={`/book/${restaurantId}`}>
              <Button className="bg-orange-600 hover:bg-orange-700">Book a Table</Button>
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 h-screen w-screen overflow-hidden bg-slate-950 text-slate-100">
      {/* FULL-VIEWPORT 3D WORLD */}
      <SceneRenderer
        scene={viewScene}
        lightingOverride={lighting}
        graphicsSettings={graphics}
        statusById={statusById}
        highlightTableId={selectedSceneId}
        markerTableIds={markerTableIds}
        showLabels={stage !== 'outside'}
        showNpcNames
        interactive
        animateNpcs
        avatar={avatar}
        viewPreset={previewView}
        activeFloor={activeFloor}
        celebrateKey={celebrateKey}
        onTableSelect={stage === 'reception' || stage === 'booked' ? pickSceneTable : undefined}
        onGroundClick={handleGroundClick}
        className="h-full w-full"
      />

      {/* FLOATING TOP HUD */}
      <div className="pointer-events-none fixed inset-x-0 top-0 z-20 flex flex-wrap items-center justify-between gap-2 p-3 sm:p-4">
        <div className="pointer-events-auto flex items-center gap-2 rounded-2xl border border-white/15 bg-slate-950/65 px-3 py-2 shadow-xl backdrop-blur-xl">
          <Link to={`/menu/${restaurantId}`}>
            <Button variant="ghost" size="sm" className="h-7 px-2 text-slate-200 hover:bg-white/10 hover:text-white">
              <ArrowLeft className="mr-1 h-4 w-4" /> Menu
            </Button>
          </Link>
          <div className="h-4 w-px bg-white/15" />
          <div className="min-w-0">
            <h1 className="truncate text-xs font-semibold text-white sm:text-sm">
              {restaurantName || 'DishLook Venue'}
            </h1>
            <p className="text-[10px] text-amber-300/90">
              {scene.footprint?.replace(/_/g, ' ')} · {floorLevels.length} {floorLevels.length === 1 ? 'floor' : 'floors'}
            </p>
          </div>
        </div>

        {/* Floor Switcher + Lighting + Audio */}
        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 rounded-2xl border border-white/15 bg-slate-950/65 px-2.5 py-1.5 shadow-xl backdrop-blur-xl">
          {floorLevels.length > 1 && (
            <div className="flex items-center gap-1 pr-1">
              <Layers className="h-3.5 w-3.5 text-amber-300" />
              <button
                type="button"
                onClick={() => switchFloorView('all')}
                className={`rounded-lg px-2 py-1 text-[11px] font-medium transition ${
                  activeFloor === 'all' ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-white/10'
                }`}
              >
                All
              </button>
              {floorLevels.map((f) => (
                <button
                  key={f.level}
                  type="button"
                  onClick={() => switchFloorView(f.level)}
                  className={`rounded-lg px-2 py-1 text-[11px] font-medium transition ${
                    activeFloor === f.level ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:bg-white/10'
                  }`}
                >
                  {f.level === 0 ? 'G' : `F${f.level}`}
                </button>
              ))}
            </div>
          )}

          <select
            value={lighting || scene?.lighting || 'warm_evening'}
            onChange={(e) => {
              const next = e.target.value || null;
              setLighting(next);
              const opt = LIGHTING_OPTIONS.find((o) => o.id === next);
              if (opt) toast.success(`Lighting: ${opt.label}`);
            }}
            className="rounded-lg border border-white/15 bg-slate-900/90 px-2 py-1 text-[11px] text-slate-200 focus:outline-none"
            title="Lighting"
          >
            {LIGHTING_OPTIONS.map((o) => (
              <option key={o.id} value={o.id}>{o.label}</option>
            ))}
          </select>

          <button
            type="button"
            onClick={resetCamera}
            className="rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white"
            title="Reset camera to overview"
          >
            <Compass className="h-4 w-4" />
          </button>

          <div className="relative">
            <button
              type="button"
              onClick={() => setShowGraphics((v) => !v)}
              className={`rounded-lg p-1.5 transition ${
                showGraphics ? 'bg-amber-500/20 text-amber-300' : 'text-slate-300 hover:bg-white/10 hover:text-white'
              }`}
              title="3D Realism & Graphics Settings"
            >
              <SlidersHorizontal className="h-4 w-4" />
            </button>
            {showGraphics && (
              <div className="absolute right-0 top-10 z-30 w-56 rounded-2xl border border-white/15 bg-slate-950/92 p-3 text-xs text-slate-200 shadow-2xl backdrop-blur-xl">
                <p className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-amber-300">
                  Realism Engine
                </p>
                {[
                  ['pbrTextures', 'PBR Textures'],
                  ['instancing', 'Procedural Instancing'],
                  ['reflections', 'Planar Reflections'],
                  ['bloom', 'Emissive Bloom'],
                  ['volumetrics', 'Volumetric Light'],
                  ['colorGrading', 'Color Grading'],
                  ['particles', 'Atmosphere Particles'],
                ].map(([key, label]) => (
                  <label key={key} className="flex cursor-pointer items-center justify-between py-1">
                    <span className="text-[11px] text-slate-200">{label}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(graphics[key])}
                      onChange={(e) => setGraphics((g) => ({ ...g, [key]: e.target.checked }))}
                      className="accent-amber-500"
                    />
                  </label>
                ))}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => {
              const next = !ambientOn;
              setAmbientOn(next);
              if (next) {
                toast.success('Lounge music & Maya Reception Voice ON');
                if (stage === 'outside') {
                  speakReception(
                    `Welcome to ${restaurantName || 'DishLook Venue'}! Tap Enter Venue whenever you are ready, and I will guide you to Reception.`,
                    true,
                  );
                } else if (stage === 'reception') {
                  const openCount = currentSlot?.available_count ?? 0;
                  speakReception(
                    `Hi, I am Maya at Reception. For ${form.partySize} guests${currentSlot ? ` at ${currentSlot.label}` : ''}, we have ${openCount} tables open. Select your time, pick a green table, or swipe our menu to pre-order.`,
                    true,
                  );
                } else if (stage === 'booked') {
                  speakReception(WELCOME_LINE, true);
                }
              } else {
                toast.info('Audio & Voice muted');
              }
            }}
            className={`flex items-center gap-1 rounded-lg px-2 py-1.5 text-[11px] transition ${
              ambientOn ? 'bg-amber-500/20 text-amber-300' : 'text-slate-300 hover:bg-white/10 hover:text-white'
            }`}
            title="Toggle lounge music & Reception voice guide"
          >
            {ambientOn ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {/* LEGEND CHIP (top-left under header) */}
      {stage !== 'outside' && (
        <div className="pointer-events-none fixed left-3 top-20 z-10 hidden items-center gap-3 rounded-full border border-white/10 bg-slate-950/60 px-3 py-1 text-[10px] text-slate-300 backdrop-blur sm:flex">
          {['free', 'occupied', 'reserved'].map((k) => (
            <span key={k} className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full" style={{ background: SCENE_TABLE_STATUS[k].color }} />
              {SCENE_TABLE_STATUS[k].label}
            </span>
          ))}
          <span className="text-slate-500">· Click floor or use WASD to walk</span>
        </div>
      )}

      {/* STAGE 1: OUTSIDE PLAZA WELCOME OVERLAY */}
      {stage === 'outside' && (
        <div className="pointer-events-none fixed inset-x-0 bottom-8 z-20 flex justify-center px-4">
          <div className="pointer-events-auto w-full max-w-md rounded-3xl border border-amber-300/30 bg-slate-950/75 p-5 text-center shadow-2xl backdrop-blur-xl">
            <div className="mx-auto mb-2 inline-flex items-center gap-1.5 rounded-full bg-amber-500/20 px-3 py-1 text-[11px] font-medium text-amber-300">
              <Sparkles className="h-3.5 w-3.5" /> Interactive 3D Experience
            </div>
            <h2 className="text-xl font-bold text-white">{restaurantName || 'Welcome'}</h2>
            <p className="mt-1 text-xs text-slate-300">
              Step inside our {floorLevels.length}-level venue. Maya at Reception will show you live open tables and take your pre-order.
            </p>
            <Button
              onClick={enterVenue}
              className="mt-4 w-full rounded-2xl bg-gradient-to-r from-amber-500 to-orange-600 py-5 text-sm font-semibold text-white shadow-lg shadow-orange-900/40 hover:from-amber-400 hover:to-orange-500"
            >
              Enter Venue <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
          </div>
        </div>
      )}

      {/* STAGE 2: WALKING IN */}
      {stage === 'walking_in' && (
        <div className="pointer-events-none fixed inset-x-0 bottom-8 z-20 flex justify-center px-4">
          <div className="rounded-full border border-white/15 bg-slate-950/75 px-5 py-2.5 text-xs font-medium text-amber-200 shadow-xl backdrop-blur-xl">
            ✨ Walking you through the entrance to Reception…
          </div>
        </div>
      )}

      {/* STAGE 3: IN-WORLD RECEPTIONIST DIALOGUE & BOOKING HUD */}
      {stage === 'reception' && (
        <div className="pointer-events-none fixed bottom-3 left-3 right-3 z-20 flex justify-center sm:bottom-24 sm:left-auto sm:right-5 sm:w-[400px] sm:justify-end">
          <div className="pointer-events-auto max-h-[68vh] w-full overflow-y-auto rounded-3xl border border-white/15 bg-slate-950/78 p-4 shadow-2xl backdrop-blur-xl sm:max-h-[76vh]">
            {/* Dialogue Header */}
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-purple-500 to-amber-500 text-xs font-bold text-white shadow">
                  M
                </div>
                <div>
                  <p className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                    <MessageCircle className="h-3.5 w-3.5" /> Maya · Reception
                  </p>
                  <p className="text-[11px] text-slate-300">
                    {currentSlot
                      ? currentSlot.available_count > 0
                        ? `${currentSlot.available_count} table${currentSlot.available_count === 1 ? '' : 's'} free at ${currentSlot.label} for ${form.partySize}.`
                        : `${currentSlot.label} is full — try a nearby time below.`
                      : 'Welcome! Pick your date, party size & time.'}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setHudCollapsed((v) => !v)}
                className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white"
                title={hudCollapsed ? 'Expand' : 'Collapse'}
              >
                {hudCollapsed ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              </button>
            </div>

            {!hudCollapsed && (
              <div className="mt-3 space-y-3">
                {/* Date & Party Size */}
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <Label className="flex items-center gap-1 text-[10px] text-slate-400">
                      <CalendarDays className="h-3 w-3" /> Date
                    </Label>
                    <Input
                      type="date"
                      value={form.date}
                      min={todayISO()}
                      onChange={(e) => setForm({ ...form, date: e.target.value })}
                      className="mt-0.5 h-8 border-white/15 bg-slate-900/80 text-xs text-slate-100"
                    />
                  </div>
                  <div>
                    <Label className="flex items-center gap-1 text-[10px] text-slate-400">
                      <Users className="h-3 w-3" /> Party Size
                    </Label>
                    <Input
                      type="number"
                      min={1}
                      max={30}
                      value={form.partySize}
                      onChange={(e) => setForm({ ...form, partySize: Math.max(1, Number(e.target.value) || 1) })}
                      className="mt-0.5 h-8 border-white/15 bg-slate-900/80 text-xs text-slate-100"
                    />
                  </div>
                </div>

                {/* Real Dynamic Time Slots */}
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="flex items-center gap-1 text-[10px] uppercase tracking-wider text-slate-400">
                      <Clock className="h-3 w-3" /> Time Slots ({availability?.open_time || '10:00'}–{availability?.close_time || '22:00'})
                    </span>
                    {loadingSlots && <Loader2 className="h-3 w-3 animate-spin text-amber-400" />}
                  </div>
                  <div className="grid grid-cols-4 gap-1.5">
                    {slots.map((s, i) => {
                      const active = slotIndex === i;
                      const isFull = s.available_count === 0;
                      const disabled = s.is_past || isFull;
                      return (
                        <button
                          key={s.start}
                          type="button"
                          disabled={disabled}
                          onClick={() => {
                            setSlotIndex(i);
                            setSelectedTable(null);
                            setSelectedSceneId(null);
                          }}
                          className={[
                            'rounded-xl border px-1 py-1.5 text-center transition',
                            active
                              ? 'border-amber-400 bg-amber-500/25 text-white ring-1 ring-amber-400/50'
                              : disabled
                                ? 'cursor-not-allowed border-white/5 bg-slate-900/40 text-slate-600'
                                : 'border-white/10 bg-slate-900/75 text-slate-200 hover:border-amber-400/60',
                          ].join(' ')}
                        >
                          <span className="block text-[11px] font-semibold">{s.label}</span>
                          <span
                            className={`block text-[9px] ${
                              isFull ? 'text-rose-400/80' : s.available_count <= 2 ? 'text-amber-300' : 'text-emerald-400'
                            }`}
                          >
                            {s.is_past ? 'Past' : s.status_label || (isFull ? 'Full' : `${s.available_count} free`)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Available Table Picker (synced with 3D click + camera glide) */}
                {currentSlot && currentSlot.available_count > 0 ? (
                  <>
                    <div>
                      <p className="mb-1 text-[10px] uppercase tracking-wider text-slate-400">
                        Pick a Table (or tap directly in 3D)
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {currentSlot.available_tables.slice(0, 12).map((t) => {
                          const sid = sceneIdForDbTable.get(t.table_id);
                          const active = selectedTable?.table_id === t.table_id;
                          return (
                            <button
                              key={t.table_id}
                              type="button"
                              onClick={() => sid && pickSceneTable(sid)}
                              className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                                active
                                  ? 'border-orange-400 bg-orange-500 text-white'
                                  : 'border-emerald-500/30 bg-emerald-950/50 text-emerald-200 hover:border-emerald-400'
                              }`}
                            >
                              {t.label} · {t.max_seats}p
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    {/* Minimal Guest Details */}
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        value={guestName}
                        onChange={(e) => setGuestName(e.target.value)}
                        placeholder="Your name"
                        className="h-8 border-white/15 bg-slate-900/80 text-xs text-slate-100"
                      />
                      <Input
                        type="email"
                        value={guestEmail}
                        onChange={(e) => setGuestEmail(e.target.value)}
                        placeholder="Email (for confirm)"
                        className="h-8 border-white/15 bg-slate-900/80 text-xs text-slate-100"
                      />
                    </div>

                    {/* Expandable Occasion / Allergies / Pre-Order */}
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => setShowBookingExtras((v) => !v)}
                        className="text-[11px] font-medium text-amber-300 hover:underline"
                      >
                        {showBookingExtras ? 'Hide options' : '+ Occasion / Accessibility / Allergies'}
                      </button>
                      <button
                        type="button"
                        onClick={() => setShowMenuAdd((v) => !v)}
                        className="flex items-center gap-1 text-[11px] font-medium text-orange-300 hover:underline"
                      >
                        <UtensilsCrossed className="h-3 w-3" />
                        {cartLines.length > 0 ? `${currency}${cartTotal.toFixed(0)} Pre-order` : 'Pre-order'}
                      </button>
                    </div>

                    {showBookingExtras && (
                      <div className="space-y-2 rounded-2xl border border-white/10 bg-slate-900/60 p-2.5 text-xs">
                        <Input
                          value={guestPhone}
                          onChange={(e) => setGuestPhone(e.target.value)}
                          placeholder="Phone (optional)"
                          className="h-7 border-white/10 bg-slate-950/60 text-xs text-slate-100"
                        />
                        <div className="flex flex-wrap gap-1">
                          {OCCASION_TAGS.map((o) => (
                            <button
                              key={o.id}
                              type="button"
                              onClick={() => setOccasion(occasion === o.id ? '' : o.id)}
                              className={`rounded-full border px-2 py-0.5 text-[10px] ${
                                occasion === o.id ? 'border-amber-400 bg-amber-500/20 text-amber-200' : 'border-white/10 text-slate-400'
                              }`}
                            >
                              {o.label}
                            </button>
                          ))}
                        </div>
                        <div className="space-y-1">
                          {ACCESSIBILITY_FILTERS.map((f) => (
                            <label key={f.id} className="flex items-center gap-1.5 text-[10px] text-slate-300">
                              <input
                                type="checkbox"
                                checked={accessibility.includes(f.id)}
                                onChange={() => toggleAccessibility(f.id)}
                              />
                              <Accessibility className="h-3 w-3 text-slate-500" /> {f.label}
                            </label>
                          ))}
                          <label className="flex items-center gap-1.5 text-[10px] text-slate-300">
                            <input
                              type="checkbox"
                              checked={groupRequest}
                              onChange={(e) => setGroupRequest(e.target.checked)}
                            />
                            <Users className="h-3 w-3 text-slate-500" /> Combine adjacent tables
                          </label>
                        </div>
                        <Input
                          value={allergyNotes}
                          onChange={(e) => setAllergyNotes(e.target.value)}
                          placeholder="Allergies (e.g. peanuts, dairy)"
                          className="h-7 border-white/10 bg-slate-950/60 text-xs text-slate-100"
                        />
                        {allergenWarning && (
                          <p className="text-[10px] text-amber-400">Warning: check pre-order items for listed allergies.</p>
                        )}
                      </div>
                    )}

                    <label className="flex items-center justify-between gap-2 rounded-xl border border-amber-400/25 bg-amber-950/25 px-2.5 py-1.5 text-[11px] text-amber-200">
                      <span>Simulate / Bypass Advance Payment (Demo)</span>
                      <Switch checked={demoPay} onCheckedChange={setDemoPay} />
                    </label>

                    <Button
                      className="w-full rounded-2xl bg-gradient-to-r from-amber-500 to-orange-600 font-semibold text-white shadow-lg hover:from-amber-400 hover:to-orange-500"
                      disabled={busy || !selectedTable}
                      onClick={() => doConfirm(currentSlot)}
                    >
                      {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <CheckCircle2 className="mr-2 h-4 w-4" />}
                      {selectedTable ? `Book ${selectedTable.label} & Walk to Seat` : 'Select a Green Table'}
                    </Button>
                  </>
                ) : (
                  <div className="space-y-1.5 rounded-2xl border border-rose-500/20 bg-rose-950/25 p-2.5">
                    <p className="text-[11px] font-medium text-rose-200">Next available times:</p>
                    {nextSlots.length === 0 ? (
                      <p className="text-[11px] text-slate-400">No free slots left today. Try another date.</p>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {nextSlots.map((s) => (
                          <button
                            key={s.start}
                            type="button"
                            onClick={() => { setSlotIndex(s._i); setSelectedTable(null); setSelectedSceneId(null); }}
                            className="rounded-full border border-emerald-400/40 bg-emerald-950/50 px-2.5 py-1 text-[11px] text-emerald-200"
                          >
                            {s.label} ({s.available_count} free)
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* STAGE 4: COMPACT AT-VENUE ACTION DOCK */}
      {stage === 'booked' && booking && (
        <div className="pointer-events-none fixed inset-x-0 bottom-4 z-20 flex flex-col items-center gap-2 px-3">
          {showWaiterChips && (
            <div className="pointer-events-auto flex flex-wrap justify-center gap-1.5 rounded-2xl border border-white/15 bg-slate-950/85 p-2 backdrop-blur-xl">
              {WAITER_REASONS.map((r) => (
                <button
                  key={r}
                  type="button"
                  disabled={cooldownLeft > 0}
                  onClick={() => callWaiter(r)}
                  className="rounded-full border border-amber-400/40 bg-amber-950/40 px-3 py-1 text-xs text-amber-200 hover:bg-amber-500/30 disabled:opacity-40"
                >
                  {r}
                </button>
              ))}
            </div>
          )}

          {bill && (
            <div className="pointer-events-auto rounded-2xl border border-emerald-400/30 bg-slate-950/88 px-4 py-2.5 text-xs text-slate-200 shadow-xl backdrop-blur-xl">
              <span className="font-semibold text-emerald-300">Bill Total: {currency}{Number(bill.total || 0).toFixed(2)}</span>
              {bill.tax_label && <span className="ml-2 text-slate-400">({bill.tax_label} {currency}{Number(bill.tax_amount || 0).toFixed(2)})</span>}
            </div>
          )}

          <div className="pointer-events-auto flex flex-wrap items-center justify-center gap-2 rounded-3xl border border-white/15 bg-slate-950/80 px-4 py-2.5 shadow-2xl backdrop-blur-xl">
            <div className="mr-1 hidden text-left sm:block">
              <p className="text-xs font-semibold text-emerald-300">
                {booking.table_label || selectedTable?.label} · {fmtTime(booking.slot_start)}
              </p>
              <p className="text-[10px] text-slate-300">
                {arrivalMinutes != null && arrivalMinutes > 0 ? `In ~${arrivalMinutes}m · ` : ''}{WELCOME_LINE}
              </p>
            </div>
            <Button
              size="sm"
              className="rounded-full bg-emerald-600 text-xs hover:bg-emerald-500"
              disabled={busy || booking.status === 'seated'}
              onClick={confirmArrived}
            >
              <CheckCircle2 className="mr-1 h-3.5 w-3.5" /> {booking.status === 'seated' ? 'Seated' : 'Confirm Arrived'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="rounded-full border-white/20 text-xs text-white hover:bg-white/10"
              disabled={cooldownLeft > 0}
              onClick={() => setShowWaiterChips((v) => !v)}
            >
              <Bell className="mr-1 h-3.5 w-3.5 text-amber-300" />
              {cooldownLeft > 0 ? `Waiter (${cooldownLeft}s)` : 'Call Waiter'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="rounded-full border-white/20 text-xs text-white hover:bg-white/10"
              onClick={() => setShowMenuAdd((v) => !v)}
            >
              <PlusCircle className="mr-1 h-3.5 w-3.5 text-orange-300" /> Order / Add-On
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="rounded-full border-white/20 text-xs text-white hover:bg-white/10"
              onClick={requestBill}
            >
              <Receipt className="mr-1 h-3.5 w-3.5 text-sky-300" /> Request Bill
            </Button>
            <Button
              size="sm"
              variant="ghost"
              className="rounded-full px-2 text-xs text-slate-300 hover:bg-white/10"
              onClick={shareLocation}
              title="Share table link"
            >
              <Share2 className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      )}

      {/* COMPACT MOBILE D-PAD / JOYSTICK (hidden while booking form or menu overlay is open so nothing overlaps) */}
      {stage !== 'outside' && !showMenuAdd && (stage !== 'reception' || hudCollapsed) && (
        <div
          className={`pointer-events-auto fixed left-3 z-10 grid grid-cols-3 gap-1 rounded-2xl border border-white/10 bg-slate-950/60 p-1.5 backdrop-blur sm:hidden ${
            stage === 'booked' ? 'bottom-36' : 'bottom-24'
          }`}
        >
          <div />
          <button type="button" onClick={() => nudgeAvatar(0, -1.2)} className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white active:bg-amber-500">
            <ArrowUp className="h-4 w-4" />
          </button>
          <div />
          <button type="button" onClick={() => nudgeAvatar(-1.2, 0)} className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white active:bg-amber-500">
            <ArrowLeft className="h-4 w-4" />
          </button>
          <button type="button" onClick={() => nudgeAvatar(0, 1.2)} className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white active:bg-amber-500">
            <ArrowDown className="h-4 w-4" />
          </button>
          <button type="button" onClick={() => nudgeAvatar(1.2, 0)} className="flex h-8 w-8 items-center justify-center rounded-lg bg-white/10 text-white active:bg-amber-500">
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>
      )}

      {/* SWIPEABLE DISHLOOK MENU CARD OVERLAY (Pre-Order & Order / Add-On) */}
      {showMenuAdd && (
        <MenuCardOverlay
          menuItems={menuItems}
          cart={cart}
          cartTotal={cartTotal}
          currency={currency}
          restaurantName={restaurantName}
          mode={stage === 'booked' ? 'order' : 'preorder'}
          busy={busy}
          onAdd={addToCart}
          onRemoveOne={removeOneFromCart}
          onSubmit={placeOrder}
          onClose={() => setShowMenuAdd(false)}
        />
      )}

      {/* Floating Feedback Button — always visible on desktop; on mobile shown only AFTER booking (above the dock) so it never overlaps the booking ticket */}
      {!showMenuAdd && (
        <div
          className={`fixed z-30 sm:bottom-5 sm:right-5 sm:block ${
            stage === 'booked' ? 'bottom-36 right-3 block' : 'hidden'
          }`}
        >
          <Dialog open={showFeedbackDialog} onOpenChange={setShowFeedbackDialog}>
            <DialogTrigger asChild>
              <Button
                aria-label="Send feedback"
                title="Share feedback"
                className="group h-12 w-12 rounded-full bg-orange-600 p-0 text-white shadow-2xl shadow-orange-500/40 transition-all hover:scale-110 hover:bg-orange-700 sm:h-16 sm:w-16"
              >
                <MessageSquare className="h-5 w-5 transition-transform group-hover:rotate-12 sm:h-6 sm:w-6" />
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-md overflow-hidden rounded-[32px] border-none bg-white p-0">
              <CustomerFeedback
                restaurantId={restaurantId}
                source="venue"
                formOnly={true}
                onSuccess={() => setShowFeedbackDialog(false)}
              />
            </DialogContent>
          </Dialog>
        </div>
      )}
    </div>
  );
}
