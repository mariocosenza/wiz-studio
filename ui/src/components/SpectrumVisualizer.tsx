// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useMemo } from "react";
import { motion } from "framer-motion";

interface Props {
  leftBands: number[];
  rightBands: number[];
  active: boolean;
  beat?: boolean;
  leftRgb?: [number, number, number];
  rightRgb?: [number, number, number];
}

/**
 * Compact 32-band rounded-pill stereo equalizer.
 * Shows a subtle smooth ambient wave when standby so it never looks empty.
 */
export const SpectrumVisualizer: React.FC<Props> = ({
  leftBands,
  rightBands,
  active,
  beat = false,
  leftRgb = [56, 189, 248],
  rightRgb = [236, 72, 153],
}) => {
  const barCount = 16; // 16 left + 16 right = 32 crisp rounded pill bars
  const idleSeeds = useMemo(
    () => Array.from({ length: barCount }, (_, i) => 0.16 + 0.14 * Math.sin(i * 0.65 + 0.5) + 0.08 * Math.cos(i * 1.1)),
    []
  );

  // Downsample 32 -> 16 per channel for thick, lush rounded-pill bars
  const sample16 = (arr: number[]) => {
    const out: number[] = [];
    for (let i = 0; i < barCount; i++) {
      const a = arr[i * 2] ?? 0;
      const b = arr[i * 2 + 1] ?? 0;
      out.push(Math.max(a, b));
    }
    return out;
  };

  const lSrc = sample16(leftBands);
  const rSrc = sample16(rightBands);
  const lPeak = Math.max(...lSrc, 0);
  const rPeak = Math.max(...rSrc, 0);
  const hasLiveSignal = active && (lPeak > 0.015 || rPeak > 0.015);

  const lCol = `rgb(${leftRgb[0]}, ${leftRgb[1]}, ${leftRgb[2]})`;
  const rCol = `rgb(${rightRgb[0]}, ${rightRgb[1]}, ${rightRgb[2]})`;

  return (
    <div
      className={`relative flex h-28 w-full items-center justify-center gap-2 overflow-hidden rounded-[24px] border px-4 py-3 transition-all duration-150 ${
        beat
          ? "border-white/30 shadow-[0_0_24px_rgba(96,165,250,0.28),inset_0_0_22px_rgba(255,255,255,0.08)]"
          : "border-white/[0.08]"
      }`}
      style={{
        background: `radial-gradient(60% 100% at 25% 100%, rgba(${leftRgb[0]},${leftRgb[1]},${leftRgb[2]},${hasLiveSignal ? 0.16 : 0.06}), transparent 70%),
                     radial-gradient(60% 100% at 75% 100%, rgba(${rightRgb[0]},${rightRgb[1]},${rightRgb[2]},${hasLiveSignal ? 0.16 : 0.06}), transparent 70%),
                     rgba(8, 12, 22, 0.72)`,
      }}
    >
      {/* Left 16 mirrored bars (high -> bass toward center) */}
      <div className="flex h-full flex-1 items-end justify-end gap-1.5">
        {idleSeeds
          .slice()
          .reverse()
          .map((seed, idx) => {
            const bandIdx = barCount - 1 - idx;
            const liveVal = Math.max(0.08, Math.min(1, lSrc[bandIdx] ?? 0));
            return (
              <motion.div
                key={`l-${idx}`}
                className="w-full max-w-[12px] rounded-full"
                style={{
                  background: `linear-gradient(180deg, #E0F2FE 0%, ${lCol} 42%, rgba(${leftRgb[0]},${leftRgb[1]},${leftRgb[2]},0.35) 100%)`,
                  boxShadow: hasLiveSignal && liveVal > 0.35 ? `0 0 10px rgba(${leftRgb[0]},${leftRgb[1]},${leftRgb[2]},0.55)` : "none",
                }}
                animate={
                  hasLiveSignal
                    ? { height: `${Math.max(12, liveVal * 100)}%`, opacity: 0.65 + liveVal * 0.35 }
                    : {
                        height: [`${seed * 68}%`, `${(seed + 0.16) * 100}%`, `${seed * 68}%`],
                        opacity: [0.35, 0.62, 0.35],
                      }
                }
                transition={
                  hasLiveSignal
                    ? { duration: 0.08, ease: "easeOut" }
                    : { duration: 2.6 + (idx % 5) * 0.35, repeat: Infinity, ease: "easeInOut", delay: idx * 0.08 }
                }
              />
            );
          })}
      </div>

      {/* Center subtle divider pill */}
      <div className="h-14 w-[2px] shrink-0 rounded-full bg-gradient-to-b from-transparent via-white/25 to-transparent" />

      {/* Right 16 mirrored bars (bass -> high outward) */}
      <div className="flex h-full flex-1 items-end justify-start gap-1.5">
        {idleSeeds.map((seed, idx) => {
          const liveVal = Math.max(0.08, Math.min(1, rSrc[idx] ?? 0));
          return (
            <motion.div
              key={`r-${idx}`}
              className="w-full max-w-[12px] rounded-full"
              style={{
                background: `linear-gradient(180deg, #FCE7F3 0%, ${rCol} 42%, rgba(${rightRgb[0]},${rightRgb[1]},${rightRgb[2]},0.35) 100%)`,
                boxShadow: hasLiveSignal && liveVal > 0.35 ? `0 0 10px rgba(${rightRgb[0]},${rightRgb[1]},${rightRgb[2]},0.55)` : "none",
              }}
              animate={
                hasLiveSignal
                  ? { height: `${Math.max(12, liveVal * 100)}%`, opacity: 0.65 + liveVal * 0.35 }
                  : {
                      height: [`${seed * 68}%`, `${(seed + 0.16) * 100}%`, `${seed * 68}%`],
                      opacity: [0.35, 0.62, 0.35],
                    }
              }
              transition={
                hasLiveSignal
                  ? { duration: 0.08, ease: "easeOut" }
                  : { duration: 2.6 + (idx % 5) * 0.35, repeat: Infinity, ease: "easeInOut", delay: idx * 0.08 }
              }
            />
          );
        })}
      </div>
    </div>
  );
};
