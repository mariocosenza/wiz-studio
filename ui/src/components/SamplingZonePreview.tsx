// SPDX-License-Identifier: GPL-2.0-only
import React from "react";
import type { Lang } from "../types";

interface Props {
  lang: Lang;
  leftRgb: [number, number, number];
  rightRgb: [number, number, number];
  bgPriority: number; // 0..1
  backlightMode: boolean;
  ignoreMask: "none" | "cinema_subs" | "gaming_hud";
  cropBox?: [number, number, number, number]; // y0, y1, x0, x1
  moodState?: "glide" | "snap";
}

/** Lightweight SVG diagram visualizing live L/R sampling zones, letterbox crops, edge priority & HUD masks. */
export const SamplingZonePreview: React.FC<Props> = ({
  lang,
  leftRgb,
  rightRgb,
  bgPriority,
  backlightMode,
  ignoreMask,
  cropBox = [0, 1, 0, 1],
  moodState = "glide",
}) => {
  const W = 320;
  const H = 180;
  const [y0, y1, x0, x1] = cropBox;
  const cx = x0 * W;
  const cy = y0 * H;
  const cw = Math.max(10, (x1 - x0) * W);
  const ch = Math.max(10, (y1 - y0) * H);

  const effBg = backlightMode ? Math.max(0.85, bgPriority) : bgPriority;
  const keepFrac = effBg > 0.05 ? Math.max(0.16, 1.0 - effBg * 0.88) : 1.0;
  const halfW = cw / 2;
  const stripW = halfW * keepFrac;
  const effMask = backlightMode && ignoreMask === "none" ? "cinema_subs" : ignoreMask;

  const lCol = `rgba(${leftRgb[0]}, ${leftRgb[1]}, ${leftRgb[2]}, 0.42)`;
  const rCol = `rgba(${rightRgb[0]}, ${rightRgb[1]}, ${rightRgb[2]}, 0.42)`;

  const maskRects: [number, number, number, number][] =
    effMask === "cinema_subs"
      ? [[0.2, 0.78, 0.6, 0.17]]
      : effMask === "gaming_hud"
        ? [
            [0.22, 0.8, 0.56, 0.18],
            [0.0, 0.0, 0.18, 0.24],
            [0.82, 0.0, 0.18, 0.24],
            [0.0, 0.78, 0.2, 0.22],
            [0.8, 0.78, 0.2, 0.22],
          ]
        : [];

  return (
    <div className="glass-tile flex w-full max-w-[340px] flex-col gap-1.5 p-2.5">
      <div className="flex items-center justify-between gap-2 text-[10.5px] font-semibold text-slate-200">
        <span className="truncate">{lang === "it" ? "Zone Campionamento Live" : "Live Sampling Zones"}</span>
        <span className="flex shrink-0 items-center gap-1.5 text-[9.5px] font-normal text-slate-400">
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-sm bg-rose-500/80" />{lang === "it" ? "Mask" : "Mask"}</span>
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-sm bg-sky-400/80" />{lang === "it" ? "ON" : "ON"}</span>
        </span>
      </div>
      <div className="aspect-video w-full overflow-hidden rounded-xl border border-white/10 bg-[#070B14]">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-full w-full">
          {/* Full frame base (black letterbox bars appear outside cropped box) */}
          <rect x={0} y={0} width={W} height={H} fill="#050811" />
          {/* Ignored center area when bgPriority is raised */}
          <rect x={cx} y={cy} width={cw} height={ch} fill="#111827" />
          {/* Active outer-left & outer-right sampling strips */}
          <rect x={cx} y={cy} width={stripW} height={ch} fill={lCol} />
          <rect x={cx + cw - stripW} y={cy} width={stripW} height={ch} fill={rCol} />
          {/* Center strict 50/50 split line */}
          <line x1={cx + halfW} y1={cy} x2={cx + halfW} y2={cy + ch} stroke="rgba(255,255,255,0.45)" strokeDasharray="4 3" strokeWidth={1.2} />
          {/* Subtitle / Gaming HUD ignore masks */}
          {maskRects.map(([mx, my, mw, mh], i) => (
            <rect
              key={i}
              x={cx + mx * cw}
              y={cy + my * ch}
              width={mw * cw}
              height={mh * ch}
              rx={3}
              fill="rgba(244,63,94,0.34)"
              stroke="rgba(251,113,133,0.78)"
              strokeWidth={1}
            />
          ))}
          {/* Minimal labels */}
          <text x={cx + 8} y={cy + 16} fontSize={12} fontWeight={700} fill="#E2E8F0">SX</text>
          <text x={cx + cw - 26} y={cy + 16} fontSize={12} fontWeight={700} fill="#E2E8F0">DX</text>
        </svg>
      </div>
      <div
        data-tip="scr_mood_badge"
        className={`flex items-center justify-center gap-1.5 rounded-full px-2.5 py-0.5 text-[10px] font-bold transition ${
          moodState === "snap"
            ? "bg-amber-500/25 text-amber-200 ring-1 ring-amber-400/50"
            : "bg-sky-500/15 text-sky-200 ring-1 ring-sky-400/30"
        }`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${moodState === "snap" ? "animate-pulse bg-amber-300" : "bg-sky-300"}`} />
        {moodState === "snap"
          ? lang === "it"
            ? "Cambio Scena (Snap)"
            : "Scene Cut (Snap)"
          : lang === "it"
            ? "Flusso Morbido (Stesso Tono)"
            : "Smooth Glide (Same Mood)"}
      </div>
    </div>
  );
};
