// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React from "react";
import { Flame, Music2, Sparkles, TrendingUp, Waves } from "lucide-react";
import { callApi } from "../api";
import type { Lang, LiveState } from "../types";

interface Props {
  live: LiveState | null;
  lang: Lang;
  dropSens: number; // 0..100
  onDropSensChange: (val: number) => void;
}

const SONG_STATE_META: Record<string, { it: string; en: string; cls: string; icon: React.ReactNode }> = {
  groove: {
    it: "Groove",
    en: "Groove",
    cls: "bg-sky-500/20 text-sky-200 ring-1 ring-sky-400/35",
    icon: <Music2 className="h-3.5 w-3.5" />,
  },
  breakdown: {
    it: "Breakdown",
    en: "Breakdown",
    cls: "bg-indigo-500/25 text-indigo-200 ring-1 ring-indigo-400/40",
    icon: <Waves className="h-3.5 w-3.5" />,
  },
  buildup: {
    it: "Build-Up",
    en: "Build-Up",
    cls: "bg-amber-500/30 text-amber-100 ring-1 ring-amber-400/70 shadow-[0_0_16px_rgba(251,191,36,0.38)]",
    icon: <TrendingUp className="h-3.5 w-3.5" />,
  },
  drop: {
    it: "DROP!",
    en: "DROP!",
    cls: "bg-gradient-to-r from-fuchsia-500/60 to-amber-500/60 text-white ring-1 ring-amber-200 shadow-[0_0_22px_rgba(244,63,94,0.6)] animate-pulse",
    icon: <Flame className="h-3.5 w-3.5" />,
  },
  rhythm_shift: {
    it: "Cambio Ritmo",
    en: "Rhythm Shift",
    cls: "bg-emerald-500/25 text-emerald-100 ring-1 ring-emerald-400/60",
    icon: <Sparkles className="h-3.5 w-3.5" />,
  },
};

export const BpmBar: React.FC<Props> = ({ live, lang, dropSens, onDropSensChange }) => {
  const isIt = lang === "it";
  const bpm = Math.round(live?.bpm ?? 120);
  const barBeat = live?.bar_beat ?? 1;
  const stKey = live?.song_state ?? "groove";
  const stMeta = SONG_STATE_META[stKey] ?? SONG_STATE_META.groove;

  return (
    <div className="glass-tile flex flex-wrap items-center justify-between gap-3 px-3.5 py-2">
      {/* Live BPM Pill + 4-Dot Visual Metronome */}
      <div className="flex flex-wrap items-center gap-2.5">
        <div
          data-tip="bpm_pill"
          className="inline-flex items-center gap-2 rounded-full bg-slate-950/75 px-3 py-1 text-xs font-extrabold tabular-nums text-white ring-1 ring-white/15"
        >
          <span>{bpm} BPM</span>
          <span className="text-[10px] font-semibold text-slate-400">• 4/4</span>
          <span className="ml-1 inline-flex items-center gap-1">
            {[1, 2, 3, 4].map((b) => {
              const active = barBeat === b;
              const downbeat = b === 1;
              return (
                <span
                  key={b}
                  className={`rounded-full transition-all duration-100 ${
                    active
                      ? downbeat
                        ? "h-2.5 w-2.5 bg-amber-300 shadow-[0_0_10px_#fcd34d]"
                        : "h-2 w-2 bg-cyan-300 shadow-[0_0_8px_#67e8f9]"
                      : "h-1.5 w-1.5 bg-white/20"
                  }`}
                />
              );
            })}
          </span>
        </div>

        {/* Tap Tempo + Octave Buttons */}
        <div className="flex items-center gap-1">
          <button
            type="button"
            data-tip="bpm_tap"
            onClick={() => callApi("tap_tempo")}
            className="studio-btn !px-3 !py-1 !text-[10.5px]"
          >
            Tap Tempo
          </button>
          <button
            type="button"
            data-tip="bpm_half"
            onClick={() => callApi("scale_bpm", 0.5)}
            className="studio-btn !px-2 !py-1 !text-[10.5px]"
          >
            ×½
          </button>
          <button
            type="button"
            data-tip="bpm_double"
            onClick={() => callApi("scale_bpm", 2.0)}
            className="studio-btn !px-2 !py-1 !text-[10.5px]"
          >
            ×2
          </button>
        </div>

        {/* Dynamic Song-State Badge */}
        <span
          data-tip="song_state_badge"
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-bold transition-all ${stMeta.cls}`}
        >
          {stMeta.icon}
          {isIt ? stMeta.it : stMeta.en}
        </span>
      </div>

      {/* Drop Sensitivity Slider */}
      <div data-tip="drop_sensitivity" className="flex min-w-[190px] flex-1 items-center gap-2 sm:max-w-[240px]">
        <span className="whitespace-nowrap text-[10.5px] font-semibold text-slate-300">
          {isIt ? "Sensibilità Drop" : "Drop Sensitivity"}
        </span>
        <input
          type="range"
          min={0}
          max={100}
          value={dropSens}
          onChange={(e) => {
            const v = +e.target.value;
            onDropSensChange(v);
            callApi("set_audio_options", { drop_sensitivity: v });
          }}
          className="flex-1"
        />
        <span className="w-8 text-right text-[11px] font-bold tabular-nums text-slate-100">{dropSens}%</span>
      </div>
    </div>
  );
};
