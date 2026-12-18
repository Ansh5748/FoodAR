import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Link } from 'react-router-dom';
import useEmblaCarousel from 'embla-carousel-react';
import {
  ChevronLeft,
  ChevronRight,
  Eye,
  Minus,
  Plus,
  ShoppingBag,
  UtensilsCrossed,
  X,
} from 'lucide-react';

import { Button } from '../ui/button';
import { cn } from '../../lib/utils';

const DEFAULT_CATEGORIES = [
  { id: 'starters', label: 'Starters' },
  { id: 'main_course', label: 'Main Course' },
  { id: 'desserts', label: 'Desserts' },
  { id: 'drinks', label: 'Drinks' },
];

function formatCategoryLabel(catId = 'specials') {
  const found = DEFAULT_CATEGORIES.find((c) => c.id === catId);
  if (found) return found.label;
  return String(catId)
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

/**
 * Reusable swipeable DishLook Menu Card overlay (ONLY the cream-and-serif menu
 * card pages from RestaurantMenu.jsx — no hero banner or footer).
 * Supports left/right swipe buttons, drag/touch swipe, keyboard arrows,
 * inline Add / - / + cart controls, and AR Preview links.
 */
export default function MenuCardOverlay({
  menuItems = [],
  cart = {},
  cartTotal = 0,
  currency = '₹',
  restaurantName = '',
  mode = 'order', // 'preorder' | 'order'
  busy = false,
  onAdd,
  onRemoveOne,
  onSubmit,
  onClose,
}) {
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [emblaRef, emblaApi] = useEmblaCarousel({
    loop: false,
    align: 'start',
    skipSnaps: false,
    duration: 24,
  });

  const groupedItems = useMemo(() => {
    const cats = [...new Set(menuItems.map((i) => i.category || 'specials'))];
    return cats
      .map((catId) => ({
        id: catId,
        label: formatCategoryLabel(catId),
        items: menuItems.filter((i) => (i.category || 'specials') === catId),
      }))
      .filter((g) => g.items.length > 0);
  }, [menuItems]);

  const totalCount = useMemo(
    () => Object.values(cart).reduce((sum, line) => sum + (Number(line.quantity) || 0), 0),
    [cart],
  );

  const onSelect = useCallback(() => {
    if (!emblaApi) return;
    setSelectedIndex(emblaApi.selectedScrollSnap());
  }, [emblaApi]);

  useEffect(() => {
    if (!emblaApi) return undefined;
    onSelect();
    emblaApi.on('select', onSelect);
    emblaApi.on('reInit', onSelect);
    return () => {
      emblaApi.off('select', onSelect);
      emblaApi.off('reInit', onSelect);
    };
  }, [emblaApi, onSelect]);

  const scrollTo = useCallback((idx) => emblaApi && emblaApi.scrollTo(idx), [emblaApi]);
  const scrollPrev = useCallback(() => emblaApi && emblaApi.scrollPrev(), [emblaApi]);
  const scrollNext = useCallback(() => emblaApi && emblaApi.scrollNext(), [emblaApi]);

  // Keyboard Left / Right / Escape shortcuts
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'ArrowLeft') scrollPrev();
      else if (e.key === 'ArrowRight') scrollNext();
      else if (e.key === 'Escape' && onClose) onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [scrollPrev, scrollNext, onClose]);

  const canPrev = selectedIndex > 0;
  const canNext = selectedIndex < Math.max(0, groupedItems.length - 1);

  return (
    <div
      className="pointer-events-auto fixed inset-0 z-40 flex items-center justify-center bg-slate-950/60 p-3 backdrop-blur-sm sm:p-6"
      onClick={(e) => {
        if (e.target === e.currentTarget && onClose) onClose();
      }}
    >
      <div className="relative flex w-full max-w-2xl flex-col items-center">
        {/* Top bar: Category pills + close */}
        <div className="mb-3 flex w-full items-center justify-between gap-2">
          <div className="flex flex-1 items-center gap-1.5 overflow-x-auto pb-0.5">
            {groupedItems.map((group, idx) => (
              <button
                key={group.id}
                type="button"
                onClick={() => scrollTo(idx)}
                className={cn(
                  'whitespace-nowrap rounded-full px-3.5 py-1.5 text-xs font-medium transition',
                  selectedIndex === idx
                    ? 'bg-orange-600 text-white shadow-lg shadow-orange-900/30'
                    : 'bg-white/90 text-orange-900 hover:bg-orange-50',
                )}
              >
                {group.label}
              </button>
            ))}
          </div>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/90 text-slate-700 shadow hover:bg-white"
              title="Close menu"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        {/* Swipeable Cream Menu Book Card */}
        <div className="w-full overflow-hidden rounded-[28px] border border-orange-100 bg-[#FFFDF9] shadow-2xl">
          {groupedItems.length === 0 ? (
            <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
              <UtensilsCrossed className="mb-3 h-10 w-10 text-orange-300" />
              <p className="font-serif text-xl text-orange-900">Menu coming soon</p>
              <p className="mt-1 text-xs text-slate-500">No dishes have been published for this venue yet.</p>
            </div>
          ) : (
            <div className="overflow-hidden" ref={emblaRef}>
              <div className="flex">
                {groupedItems.map((group, groupIdx) => (
                  <div key={group.id} className="min-w-0 flex-[0_0_100%]">
                    <div className="relative m-2.5 flex max-h-[60vh] min-h-[380px] flex-col rounded-[22px] border border-orange-200/70 bg-white p-5 sm:p-7">
                      {/* Card Header */}
                      <div className="mb-4 text-center">
                        <p className="text-[10px] uppercase tracking-[0.25em] text-orange-500">
                          {restaurantName || 'Signature Menu'}
                        </p>
                        <h3 className="mt-0.5 font-serif text-2xl italic tracking-wide text-orange-950 sm:text-3xl">
                          {group.label}
                        </h3>
                        <div className="mx-auto mt-2 h-[1px] w-16 bg-orange-200" />
                      </div>

                      {/* Items List */}
                      <div className="flex-1 space-y-3 overflow-y-auto pr-1">
                        {group.items.map((item) => {
                          const qty = cart[item.id]?.quantity || 0;
                          return (
                            <div
                              key={item.id}
                              className="flex items-center gap-3 rounded-2xl border border-orange-100/80 bg-[#FFFBF5] px-3 py-2.5 transition hover:border-orange-300"
                            >
                              {item.image_url && (
                                <img
                                  src={item.image_url}
                                  alt={item.name}
                                  className="h-12 w-12 shrink-0 rounded-xl object-cover ring-1 ring-orange-100"
                                />
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="flex items-baseline gap-2">
                                  <span className="truncate font-serif text-sm font-semibold text-gray-900 sm:text-base">
                                    {item.name}
                                  </span>
                                  <span className="hidden flex-1 border-b border-dotted border-orange-200 sm:block" />
                                  <span className="shrink-0 font-serif text-sm font-bold text-orange-900">
                                    {currency}{Number(item.price || 0).toFixed(0)}
                                  </span>
                                </div>
                                {item.description && (
                                  <p className="mt-0.5 line-clamp-1 text-[11px] text-slate-500">
                                    {item.description}
                                  </p>
                                )}
                                <div className="mt-1.5 flex items-center justify-between gap-2">
                                  <Link
                                    to={`/ar/${item.id}`}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 text-[10px] font-medium text-orange-600 hover:underline"
                                  >
                                    <Eye className="h-3 w-3" /> View in AR
                                  </Link>

                                  <div className="flex items-center gap-1">
                                    {qty > 0 ? (
                                      <>
                                        <button
                                          type="button"
                                          onClick={() => onRemoveOne && onRemoveOne(item.id)}
                                          className="flex h-6 w-6 items-center justify-center rounded-full border border-orange-300 bg-white text-orange-700 hover:bg-orange-50"
                                        >
                                          <Minus className="h-3 w-3" />
                                        </button>
                                        <span className="w-5 text-center text-xs font-semibold text-orange-950">
                                          {qty}
                                        </span>
                                        <button
                                          type="button"
                                          onClick={() => onAdd && onAdd(item)}
                                          className="flex h-6 w-6 items-center justify-center rounded-full bg-orange-600 text-white hover:bg-orange-700"
                                        >
                                          <Plus className="h-3 w-3" />
                                        </button>
                                      </>
                                    ) : (
                                      <button
                                        type="button"
                                        onClick={() => onAdd && onAdd(item)}
                                        className="inline-flex items-center gap-1 rounded-full bg-orange-600 px-3 py-1 text-[11px] font-medium text-white transition hover:bg-orange-700"
                                      >
                                        <Plus className="h-3 w-3" /> Add
                                      </button>
                                    )}
                                  </div>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      {/* Footer Page Indicator */}
                      <div className="mt-3 flex items-center justify-between border-t border-orange-100 pt-2.5 font-serif text-xs italic text-orange-500">
                        <button
                          type="button"
                          onClick={scrollPrev}
                          disabled={!canPrev}
                          className="flex items-center gap-1 disabled:opacity-30"
                        >
                          <ChevronLeft className="h-3.5 w-3.5" /> Prev
                        </button>
                        <span className="text-orange-900/50">
                          Page {groupIdx + 1} of {groupedItems.length}
                        </span>
                        <button
                          type="button"
                          onClick={scrollNext}
                          disabled={!canNext}
                          className="flex items-center gap-1 disabled:opacity-30"
                        >
                          Next <ChevronRight className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Bottom Cart / Submit Bar */}
          <div className="flex items-center justify-between gap-3 border-t border-orange-100 bg-orange-50/70 px-4 py-3">
            <div className="flex items-center gap-2 text-xs text-orange-950">
              <ShoppingBag className="h-4 w-4 text-orange-600" />
              <span className="font-semibold">
                {totalCount} item{totalCount === 1 ? '' : 's'}
              </span>
              <span className="text-orange-700">· {currency}{cartTotal.toFixed(0)}</span>
            </div>
            {mode === 'order' ? (
              <Button
                size="sm"
                className="rounded-full bg-orange-600 px-5 text-xs font-semibold text-white hover:bg-orange-700"
                disabled={busy || totalCount === 0}
                onClick={onSubmit}
              >
                {busy ? 'Sending…' : `Send Order (${currency}${cartTotal.toFixed(0)})`}
              </Button>
            ) : (
              <Button
                size="sm"
                className="rounded-full bg-orange-600 px-5 text-xs font-semibold text-white hover:bg-orange-700"
                onClick={onClose}
              >
                Done ({currency}{cartTotal.toFixed(0)})
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
