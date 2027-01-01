import React from "react";
import { motion } from "framer-motion";
import type { LiveState } from "../types";

interface Props {
  live: LiveState | null;
  leftLabel: string;
  rightLabel: string;
  calibratedLabel: string;
  rawLabel: string;
  onToggleRaw: (raw: boolean) => void;
}

export const AmbientStage: React.FC<Props> = ({
  live,
  leftLabel,
  rightLabel,
  calibratedLabel,
  rawLabel,
  onToggleRaw,
}) => {
  const on = live?.power_on ?? true;
  const lr = live?.left_rgb ?? [251, 191, 36];
  const rr = live?.right_rgb ?? [56, 189, 248];
  const ld = on ? (live?.left_dim ?? 85) : 0;
  const rd = on ? (live?.right_dim ?? 85) : 0;

  const lCss = `rgb(${lr[0]}, ${lr[1]}, ${lr[2]})`;
  const rCss = `rgb(${rr[0]}, ${rr[1]}, ${rr[2]})`;
  const lRgba = (a: number) => `rgba(${lr[0]}, ${lr[1]}, ${lr[2]}, ${a.toFixed(3)})`;
  const rRgba = (a: number) => `rgba(${rr[0]}, ${rr[1]}, ${rr[2]}, ${a.toFixed(3)})`;

  const lPower = on ? 0.22 + (ld / 100) * 0.78 : 0.04;
  const rPower = on ? 0.22 + (rd / 100) * 0.78 : 0.04;

  // Room calibration surface tints (subtle atmospheric washes, no wireframe lines)
  const shadeHex = live?.shade_hex ?? "#E0B836";
  const shadeOp = Math.min(0.62, Math.max(0.14, (live?.shade_opacity ?? 0.75) * 0.55));
  const ceilingHex = live?.ceiling_hex ?? "#1E293B";
  const frontWallHex = live?.front_wall_hex ?? "#1E2638";
  const leftWallHex = live?.wall_left_hex ?? "#253047";
  const rightWallHex = live?.wall_right_hex ?? "#253047";
  const furnitureHex = live?.furniture_hex ?? "#171C28";

  return (
    <section
      className="relative flex min-h-[245px] flex-col justify-between overflow-hidden rounded-[28px] border border-white/15 shadow-[0_24px_60px_rgba(0,0,0,0.6),inset_0_1px_0_rgba(255,255,255,0.2)]"
      style={{
        backgroundColor: "#0B0F1A",
      }}
    >
      {/* ── Architectural Room Backdrop Surfaces (soft atmospheric gradients) ── */}
      {/* Front/back ambient wall */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background: `linear-gradient(180deg, ${frontWallHex}42 0%, ${frontWallHex}28 58%, ${furnitureHex}88 100%)`,
        }}
      />
      {/* Ceiling soffit plane */}
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-16"
        style={{
          background: `linear-gradient(180deg, ${ceilingHex}52 0%, ${ceilingHex}18 65%, transparent 100%)`,
        }}
      />
      {/* Left & Right subtle wall angle tint planes */}
      <div
        className="pointer-events-none absolute inset-y-0 left-0 w-[34%]"
        style={{
          background: `linear-gradient(90deg, ${leftWallHex}44 0%, transparent 100%)`,
        }}
      />
      <div
        className="pointer-events-none absolute inset-y-0 right-0 w-[34%]"
        style={{
          background: `linear-gradient(270deg, ${rightWallHex}44 0%, transparent 100%)`,
        }}
      />
      {/* Subtle lower horizon / floor bounce surface */}
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 h-24"
        style={{
          background: `linear-gradient(0deg, rgba(6,9,16,0.92) 0%, ${furnitureHex}44 55%, transparent 100%)`,
        }}
      />

      {/* ── Full-Width Dual-Hemisphere Volumetric Light Wash ── */}
      <motion.div
        animate={{
          opacity: lPower,
          background: `radial-gradient(ellipse 68% 95% at 44% 12%, ${lRgba(0.72)} 0%, ${lRgba(0.36)} 36%, ${lRgba(0.11)} 64%, transparent 86%)`,
        }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute inset-0"
        style={{ mixBlendMode: "screen" }}
      />
      <motion.div
        animate={{
          opacity: rPower,
          background: `radial-gradient(ellipse 68% 95% at 56% 12%, ${rRgba(0.72)} 0%, ${rRgba(0.36)} 36%, ${rRgba(0.11)} 64%, transparent 86%)`,
        }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute inset-0"
        style={{ mixBlendMode: "screen" }}
      />

      {/* Wide side wall blooms casting outward left & right */}
      <motion.div
        animate={{
          opacity: on ? 0.18 + (ld / 100) * 0.52 : 0.02,
          background: `radial-gradient(circle at 12% 48%, ${lRgba(0.55)} 0%, ${lRgba(0.18)} 48%, transparent 78%)`,
        }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute inset-y-0 left-0 w-[62%]"
        style={{ mixBlendMode: "screen" }}
      />
      <motion.div
        animate={{
          opacity: on ? 0.18 + (rd / 100) * 0.52 : 0.02,
          background: `radial-gradient(circle at 88% 48%, ${rRgba(0.55)} 0%, ${rRgba(0.18)} 48%, transparent 78%)`,
        }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute inset-y-0 right-0 w-[62%]"
        style={{ mixBlendMode: "screen" }}
      />

      {/* Soft sweeping downward volumetric cones (Left & Right) */}
      <motion.div
        animate={{ opacity: on ? 0.16 + (ld / 100) * 0.42 : 0.02 }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute -top-2 left-[4%] h-[230px] w-[47%] origin-top-right blur-2xl"
        style={{
          background: `linear-gradient(180deg, ${lRgba(0.8)} 0%, ${lRgba(0.28)} 52%, transparent 98%)`,
          clipPath: "polygon(82% 0%, 100% 0%, 100% 100%, 0% 100%)",
          mixBlendMode: "screen",
        }}
      />
      <motion.div
        animate={{ opacity: on ? 0.16 + (rd / 100) * 0.42 : 0.02 }}
        transition={{ duration: 0.25 }}
        className="pointer-events-none absolute -top-2 right-[4%] h-[230px] w-[47%] origin-top-left blur-2xl"
        style={{
          background: `linear-gradient(180deg, ${rRgba(0.8)} 0%, ${rRgba(0.28)} 52%, transparent 98%)`,
          clipPath: "polygon(0% 0%, 18% 0%, 100% 100%, 0% 100%)",
          mixBlendMode: "screen",
        }}
      />

      {/* Gentle specular floor light pools beneath the fixture */}
      <div className="pointer-events-none absolute inset-x-0 bottom-[58px] h-16 overflow-hidden">
        <motion.div
          animate={{ opacity: on ? 0.15 + (ld / 100) * 0.35 : 0.02, backgroundColor: lCss }}
          transition={{ duration: 0.25 }}
          className="absolute bottom-0 left-[8%] h-14 w-[38%] rounded-full blur-2xl"
          style={{ mixBlendMode: "screen" }}
        />
        <motion.div
          animate={{ opacity: on ? 0.15 + (rd / 100) * 0.35 : 0.02, backgroundColor: rCss }}
          transition={{ duration: 0.25 }}
          className="absolute bottom-0 right-[8%] h-14 w-[38%] rounded-full blur-2xl"
          style={{ mixBlendMode: "screen" }}
        />
      </div>

      {/* Subtle architectural vignette framing */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          boxShadow: "inset 0 0 90px rgba(4, 7, 14, 0.55), inset 0 1px 0 rgba(255,255,255,0.16)",
        }}
      />

      {/* ── Photorealistic 3D-Shaded Frosted Glass Ceiling Plafoniera ── */}
      <div className="relative z-10 flex flex-1 flex-col items-center justify-start pt-0">
        {/* Soft mounting halo cast directly on ceiling */}
        <div className="relative flex flex-col items-center">
          <div className="pointer-events-none absolute -top-2 flex h-12 w-72 items-center justify-center opacity-80">
            <motion.div
              animate={{ backgroundColor: lCss, opacity: on ? 0.38 + (ld / 100) * 0.45 : 0.04 }}
              transition={{ duration: 0.2 }}
              className="h-10 w-36 rounded-full blur-xl"
            />
            <motion.div
              animate={{ backgroundColor: rCss, opacity: on ? 0.38 + (rd / 100) * 0.45 : 0.04 }}
              transition={{ duration: 0.2 }}
              className="h-10 w-36 rounded-full blur-xl"
            />
          </div>

          {/* Brushed anodized ceiling mounting plate */}
          <div
            className="relative z-20 h-3.5 w-60 rounded-b-lg border-x border-b border-white/25 shadow-[0_8px_20px_rgba(0,0,0,0.65)]"
            style={{
              background:
                "linear-gradient(90deg, #1f2937 0%, #64748b 22%, #cbd5e1 48%, #475569 52%, #94a3b8 78%, #1e293b 100%)",
            }}
          />

          {/* 3D Frosted Glass Dome Housing */}
          <div className="relative -mt-0.5 h-[88px] w-[224px] overflow-hidden rounded-b-[112px] border-x border-b border-white/35 bg-slate-950/35 shadow-[0_24px_55px_rgba(0,0,0,0.55),inset_0_-10px_22px_rgba(255,255,255,0.22)] backdrop-blur-md">
            {/* Left internal glowing core */}
            <motion.div
              animate={{
                opacity: on ? 0.35 + (ld / 100) * 0.65 : 0.08,
                background: `radial-gradient(ellipse 88% 92% at 62% 28%, #FFFFFF 0%, ${lCss} 42%, ${lRgba(0.75)} 82%, ${lRgba(0.35)} 100%)`,
              }}
              transition={{ duration: 0.18 }}
              className="absolute inset-y-0 left-0 w-1/2"
            />
            {/* Right internal glowing core */}
            <motion.div
              animate={{
                opacity: on ? 0.35 + (rd / 100) * 0.65 : 0.08,
                background: `radial-gradient(ellipse 88% 92% at 38% 28%, #FFFFFF 0%, ${rCss} 42%, ${rRgba(0.75)} 82%, ${rRgba(0.35)} 100%)`,
              }}
              transition={{ duration: 0.18 }}
              className="absolute inset-y-0 right-0 w-1/2"
            />

            {/* Frosted cover glass tint wash */}
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                backgroundColor: shadeHex,
                opacity: on ? shadeOp * 0.38 : shadeOp * 0.6,
                mixBlendMode: "soft-light",
              }}
            />

            {/* 3D frosted dome shading & bottom rim refraction */}
            <div
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "radial-gradient(ellipse 100% 70% at 50% 0%, rgba(255,255,255,0.34) 0%, transparent 55%), linear-gradient(180deg, rgba(15,23,42,0.12) 0%, transparent 45%, rgba(255,255,255,0.22) 88%, rgba(15,23,42,0.28) 100%)",
              }}
            />

            {/* Curved glass specular highlight */}
            <div className="pointer-events-none absolute bottom-3 left-6 right-6 h-5 rounded-b-full border-b-2 border-white/40 opacity-70 blur-[1px]" />

            {/* Brushed-metal central divider baffle */}
            <div
              className="absolute inset-y-0 left-1/2 z-20 w-[7px] -translate-x-1/2 border-x border-black/35 shadow-[0_0_12px_rgba(0,0,0,0.65)]"
              style={{
                background:
                  "linear-gradient(90deg, #1e293b 0%, #94a3b8 42%, #e2e8f0 52%, #475569 72%, #0f172a 100%)",
              }}
            />

            {/* Subtle metallic lower rim bead */}
            <div className="pointer-events-none absolute inset-x-0 top-0 h-1.5 bg-gradient-to-b from-black/45 to-transparent" />
          </div>

          {/* Crisp downward bloom right below the dome */}
          <div className="pointer-events-none -mt-5 flex h-12 w-64 items-center justify-center">
            <motion.div
              animate={{ backgroundColor: lCss, opacity: on ? 0.25 + (ld / 100) * 0.48 : 0.02 }}
              transition={{ duration: 0.2 }}
              className="h-10 w-32 rounded-full blur-2xl"
              style={{ mixBlendMode: "screen" }}
            />
            <motion.div
              animate={{ backgroundColor: rCss, opacity: on ? 0.25 + (rd / 100) * 0.48 : 0.02 }}
              transition={{ duration: 0.2 }}
              className="h-10 w-32 rounded-full blur-2xl"
              style={{ mixBlendMode: "screen" }}
            />
          </div>
        </div>
      </div>

      {/* ── Integrated Floating Telemetry Bar along Bottom Glass Edge ── */}
      <div className="relative z-20 flex flex-col gap-3 border-t border-white/12 bg-slate-950/50 px-5 py-3 backdrop-blur-xl md:flex-row md:items-center md:justify-between md:gap-6">
        {/* Left Bulb Telemetry */}
        <div className="flex flex-1 flex-col gap-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="flex items-center gap-2 font-semibold text-slate-100">
              <span
                className="h-3 w-3 rounded-full border border-white/75"
                style={{
                  backgroundColor: on ? lCss : "#334155",
                  boxShadow: on ? `0 0 10px ${lCss}` : "none",
                }}
              />
              {leftLabel}
              <span className="hidden text-[10px] font-normal text-slate-400 sm:inline">
                ({live?.left_ip ?? "192.168.1.101"})
              </span>
            </span>
            <span className="font-bold tabular-nums text-slate-100">{on ? `${ld}%` : "OFF"}</span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full border border-white/12 bg-slate-950/75 shadow-inner">
            <motion.div
              animate={{
                width: `${ld}%`,
                background: `linear-gradient(90deg, ${lRgba(0.75)}, ${lCss})`,
                boxShadow: on ? `0 0 14px ${lRgba(0.7)}` : "none",
              }}
              transition={{ duration: 0.14 }}
              className="h-full rounded-full"
            />
          </div>
        </div>

        {/* Center Preview Mode Toggle */}
        <div className="flex shrink-0 justify-center">
          <div className="inline-flex rounded-full border border-white/15 bg-slate-950/70 p-0.5 text-[11px] shadow-inner">
            <button
              onClick={() => onToggleRaw(false)}
              className={`rounded-full px-3.5 py-1.5 font-semibold transition ${
                !live?.preview_raw
                  ? "bg-gradient-to-b from-blue-400 to-blue-600 text-white shadow-[0_0_14px_rgba(59,130,246,0.5)]"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {calibratedLabel}
            </button>
            <button
              onClick={() => onToggleRaw(true)}
              className={`rounded-full px-3.5 py-1.5 font-semibold transition ${
                live?.preview_raw
                  ? "bg-gradient-to-b from-blue-400 to-blue-600 text-white shadow-[0_0_14px_rgba(59,130,246,0.5)]"
                  : "text-slate-300 hover:text-white"
              }`}
            >
              {rawLabel}
            </button>
          </div>
        </div>

        {/* Right Bulb Telemetry */}
        <div className="flex flex-1 flex-col gap-1.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-bold tabular-nums text-slate-100">{on ? `${rd}%` : "OFF"}</span>
            <span className="flex items-center gap-2 font-semibold text-slate-100">
              <span className="hidden text-[10px] font-normal text-slate-400 sm:inline">
                ({live?.right_ip ?? "192.168.1.102"})
              </span>
              {rightLabel}
              <span
                className="h-3 w-3 rounded-full border border-white/75"
                style={{
                  backgroundColor: on ? rCss : "#334155",
                  boxShadow: on ? `0 0 10px ${rCss}` : "none",
                }}
              />
            </span>
          </div>
          <div className="h-2.5 w-full overflow-hidden rounded-full border border-white/12 bg-slate-950/75 shadow-inner">
            <motion.div
              animate={{
                width: `${rd}%`,
                background: `linear-gradient(270deg, ${rRgba(0.75)}, ${rCss})`,
                boxShadow: on ? `0 0 14px ${rRgba(0.7)}` : "none",
              }}
              transition={{ duration: 0.14 }}
              className="ml-auto h-full rounded-full"
            />
          </div>
        </div>
      </div>
    </section>
  );
};
