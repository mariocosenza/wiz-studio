// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import { TOOLTIPS, type TipEntry } from "../tooltips";
import type { Lang } from "../types";

interface Props {
  lang: Lang;
}

interface ActiveTip {
  rect: DOMRect;
  entry: TipEntry;
}

/**
 * VisionOS-style portal tooltip host.
 * Attach `data-tip="key"` (from TOOLTIPS) or `data-tip-title` / `data-tip-desc` / `data-tip-badge`
 * to ANY element — zero wrapper DOM nodes, 180ms hover delay, smart viewport edge flipping.
 */
export const GlobalTooltipHost: React.FC<Props> = ({ lang }) => {
  const [active, setActive] = useState<ActiveTip | null>(null);
  const [pos, setPos] = useState<{ top: number; left: number; placeBelow: boolean; arrowX: number }>({
    top: -9999,
    left: -9999,
    placeBelow: false,
    arrowX: 24,
  });
  const timerRef = useRef<number | null>(null);
  const tipRef = useRef<HTMLDivElement | null>(null);
  const currentTarget = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const clearTimer = () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };

    const resolveEntry = (el: HTMLElement): TipEntry | null => {
      const key = el.getAttribute("data-tip");
      if (key && TOOLTIPS[key]) {
        return TOOLTIPS[key][lang] ?? TOOLTIPS[key].it;
      }
      const title = el.getAttribute("data-tip-title");
      const desc = el.getAttribute("data-tip-desc");
      if (title || desc) {
        return {
          title: title ?? "",
          desc: desc ?? "",
          badge: el.getAttribute("data-tip-badge") ?? undefined,
          shortcut: el.getAttribute("data-tip-shortcut") ?? undefined,
        };
      }
      return null;
    };

    const onOver = (e: PointerEvent) => {
      const el = (e.target as HTMLElement | null)?.closest<HTMLElement>("[data-tip], [data-tip-title], [data-tip-desc]");
      if (!el) return;
      if (el === currentTarget.current) return;
      clearTimer();
      currentTarget.current = el;
      const entry = resolveEntry(el);
      if (!entry) {
        setActive(null);
        return;
      }
      timerRef.current = window.setTimeout(() => {
        if (!el.isConnected) return;
        setActive({ rect: el.getBoundingClientRect(), entry });
      }, 180);
    };

    const onOut = (e: PointerEvent) => {
      if (!currentTarget.current) return;
      const rel = e.relatedTarget as HTMLElement | null;
      if (rel && currentTarget.current.contains(rel)) return;
      clearTimer();
      currentTarget.current = null;
      setActive(null);
    };

    const dismiss = () => {
      clearTimer();
      currentTarget.current = null;
      setActive(null);
    };

    document.addEventListener("pointerover", onOver, true);
    document.addEventListener("pointerout", onOut, true);
    document.addEventListener("pointerdown", dismiss, true);
    window.addEventListener("scroll", dismiss, true);
    window.addEventListener("resize", dismiss);
    return () => {
      clearTimer();
      document.removeEventListener("pointerover", onOver, true);
      document.removeEventListener("pointerout", onOut, true);
      document.removeEventListener("pointerdown", dismiss, true);
      window.removeEventListener("scroll", dismiss, true);
      window.removeEventListener("resize", dismiss);
    };
  }, [lang]);

  useLayoutEffect(() => {
    if (!active || !tipRef.current) return;
    const tipRect = tipRef.current.getBoundingClientRect();
    const { rect } = active;
    const pad = 10;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    // Prefer above; auto-flip below when near top edge
    let placeBelow = rect.top < tipRect.height + pad + 18;
    let top = placeBelow ? rect.bottom + pad : rect.top - tipRect.height - pad;
    if (top + tipRect.height > vh - 8) {
      placeBelow = false;
      top = Math.max(8, rect.top - tipRect.height - pad);
    }

    const centerX = rect.left + rect.width / 2;
    const left = Math.max(12, Math.min(vw - tipRect.width - 12, centerX - tipRect.width / 2));
    const arrowX = Math.max(14, Math.min(tipRect.width - 14, centerX - left));

    setPos({ top, left, placeBelow, arrowX });
  }, [active]);

  return createPortal(
    <AnimatePresence>
      {active && (
        <motion.div
          ref={tipRef}
          initial={{ opacity: 0, scale: 0.94, y: pos.placeBelow ? -4 : 4 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95 }}
          transition={{ duration: 0.14, ease: "easeOut" }}
          style={{ top: pos.top, left: pos.left }}
          className="pointer-events-none fixed z-[9999] max-w-[270px] rounded-2xl border border-white/15 bg-slate-900/92 px-3.5 py-2.5 shadow-[0_12px_32px_rgba(0,0,0,0.65),inset_0_1px_0_rgba(255,255,255,0.15)] backdrop-blur-xl"
        >
          {/* Directional Pointer Arrow */}
          <span
            style={{ left: pos.arrowX }}
            className={`absolute h-2.5 w-2.5 -translate-x-1/2 rotate-45 bg-slate-900/92 ${
              pos.placeBelow
                ? "-top-[5px] border-l border-t border-white/15"
                : "-bottom-[5px] border-b border-r border-white/15"
            }`}
          />
          <div className="flex flex-col gap-1">
            {active.entry.title && (
              <div className="text-xs font-semibold leading-tight text-white">{active.entry.title}</div>
            )}
            {active.entry.desc && (
              <div className="text-[11px] leading-relaxed text-slate-300">{active.entry.desc}</div>
            )}
            {(active.entry.badge || active.entry.shortcut) && (
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                {active.entry.badge && (
                  <span className="rounded-full bg-sky-500/20 px-2 py-0.5 text-[10px] font-bold text-sky-200 ring-1 ring-sky-400/30">
                    {active.entry.badge}
                  </span>
                )}
                {active.entry.shortcut && (
                  <kbd className="rounded-md border border-white/20 bg-white/10 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-slate-100">
                    {active.entry.shortcut}
                  </kbd>
                )}
              </div>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body
  );
};
