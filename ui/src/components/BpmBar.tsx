// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React from "react";
import { Disc3, Eye, EyeOff, Flame, Guitar, Headphones, Mic, Music2, Radio, Sparkles, TrendingUp, VolumeX, Waves } from "lucide-react";
import { callApi } from "../api";
import { ToggleSwitch } from "./ToggleSwitch";
import type { Lang, LiveState } from "../types";

interface Props {
  live: LiveState | null;
  lang: Lang;
  dropSens: number; // 0..100
  onDropSensChange: (val: number) => void;
}

const SONG_STATE_META: Record<string, { it: string; en: string; cls: string; icon: React.ReactNode }> = {
  silence: {
    it: "Silenzio / Standby",
    en: "Silence / Standby",
    cls: "bg-slate-800/75 text-slate-300 ring-1 ring-white/15",
    icon: <VolumeX className="h-3.5 w-3.5" />,
  },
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

const GENRE_META: Record<string, { it: string; en: string; cls: string; icon: React.ReactNode; showBpm: boolean }> = {
  edm: {
    it: "EDM / Electronic",
    en: "EDM / Electronic",
    cls: "border-cyan-400/50 bg-cyan-500/20 text-cyan-100",
    icon: <Disc3 className="h-3.5 w-3.5" />,
    showBpm: true,
  },
  hiphop: {
    it: "Hip-Hop / Rap / Trap",
    en: "Hip-Hop / Rap / Trap",
    cls: "border-fuchsia-400/50 bg-fuchsia-500/20 text-fuchsia-100",
    icon: <Radio className="h-3.5 w-3.5" />,
    showBpm: true,
  },
  rock: {
    it: "Rock / Metal",
    en: "Rock / Metal",
    cls: "border-orange-400/55 bg-orange-500/20 text-orange-100",
    icon: <Guitar className="h-3.5 w-3.5" />,
    showBpm: true,
  },
  pop: {
    it: "Pop / Indie / Vocals",
    en: "Pop / Indie / Vocals",
    cls: "border-emerald-400/50 bg-emerald-500/20 text-emerald-100",
    icon: <Music2 className="h-3.5 w-3.5" />,
    showBpm: true,
  },
  lofi: {
    it: "Lo-Fi / Ambient",
    en: "Lo-Fi / Ambient",
    cls: "border-violet-400/50 bg-violet-500/20 text-violet-100",
    icon: <Headphones className="h-3.5 w-3.5" />,
    showBpm: false,
  },
  classical: {
    it: "Classica / Orchestrale",
    en: "Classical / Orchestral",
    cls: "border-amber-300/55 bg-amber-500/20 text-amber-100",
    icon: <Music2 className="h-3.5 w-3.5" />,
    showBpm: false,
  },
  cinema_3axis: {
    it: "Cinema 3-Axis",
    en: "Cinema 3-Axis",
    cls: "border-sky-400/50 bg-sky-500/20 text-sky-100",
    icon: <Sparkles className="h-3.5 w-3.5" />,
    showBpm: true,
  },
  dialogue: {
    it: "Dialogo (Silero VAD)",
    en: "Dialogue (Silero VAD)",
    cls: "border-amber-300/60 bg-amber-500/25 text-amber-100 shadow-[0_0_12px_rgba(251,191,36,0.22)]",
    icon: <Mic className="h-3.5 w-3.5" />,
    showBpm: false,
  },
};

export const BpmBar: React.FC<Props> = ({ live, lang, dropSens, onDropSensChange }) => {
  const isIt = lang === "it";
  const bpm = Math.round(live?.bpm ?? 120);
  const barBeat = live?.bar_beat ?? 1;
  const stKey = live?.audio_silent ? "silence" : (live?.song_state ?? "groove");
  const stMeta = SONG_STATE_META[stKey] ?? SONG_STATE_META.groove;
  const isVideoAudio = live?.mode === "video_audio";
  const dialogueProtected = Boolean(live?.dialogue_protected);
  const gKey = isVideoAudio
    ? dialogueProtected
      ? "dialogue"
      : "cinema_3axis"
    : (live?.genre_tag ?? "pop");
  const gMeta = GENRE_META[gKey] ?? GENRE_META.pop;
  const autoGenre = live?.audio_auto_genre ?? true;
  const mediaTitle = live?.media_title ?? "";
  const mediaArtist = live?.media_artist ?? "";
  const mediaStatus = live?.media_status ?? "";
  const hideTitle = live?.hide_media_title ?? false;
  const classifierSrc = live?.classifier_source ?? "fallback";
  const pannsConfPct = Math.round(Math.min(1, Math.max(0, live?.panns_confidence ?? live?.yamnet_confidence ?? 0)) * 100);
  const vadPct = Math.round(Math.min(1, Math.max(0, live?.silero_vad_prob ?? live?.speech_confidence ?? 0)) * 100);
  const showPannsPct = !isVideoAudio && classifierSrc === "panns" && pannsConfPct > 0 && !live?.audio_silent;
  const percPct = Math.round(Math.min(1, Math.max(0, live?.axis_percussive ?? 0)) * 100);
  const harmPct = Math.round(Math.min(1, Math.max(0, live?.axis_harmonic ?? 0)) * 100);
  const subPct = Math.round(Math.min(1, Math.max(0, live?.axis_subbass ?? 0)) * 100);
  const mediaLabel = [mediaArtist, mediaTitle].filter(Boolean).join(" – ");
  const hasMedia = mediaLabel.length > 0;
  const isPlaying = mediaStatus === "Playing";
  const srcLabel =
    classifierSrc === "silero_vad"
      ? "Silero VAD"
      : classifierSrc === "panns"
        ? "PANNs AI"
        : classifierSrc === "yamnet"
          ? "YAMNet"
          : "";

  const kickPct = Math.round(Math.min(1, live?.kick_energy ?? 0) * 100);
  const snarePct = Math.round(Math.min(1, live?.snare_energy ?? 0) * 100);
  const vocalPct = Math.round(Math.min(1, Math.max(live?.melody_energy ?? 0, live?.speech_confidence ?? 0)) * 100);

  return (
    <div className="glass-tile flex flex-col gap-2.5 px-3.5 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-3">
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

          {/* Live Content / Genre Pill (Silero VAD + Cinema 3-Axis in video_audio, PANNs Neural in music) */}
          <span
            title={
              isVideoAudio
                ? dialogueProtected
                  ? isIt
                    ? `Dialogo Protetto (Silero VAD): ${vadPct}% • Flash attenuati`
                    : `Protected Dialogue (Silero VAD): ${vadPct}% • Flashes dampened`
                  : isIt
                    ? `3-Axis DSP — Percussivo ${percPct}% • Armonico ${harmPct}% • Sub-Bass ${subPct}%`
                    : `3-Axis DSP — Percussive ${percPct}% • Harmonic ${harmPct}% • Sub-Bass ${subPct}%`
                : isIt
                  ? `PANNs AI: ${pannsConfPct}% • BPM lock: ${Math.round((live?.bpm_conf ?? 0) * 100)}%`
                  : `PANNs AI: ${pannsConfPct}% • BPM lock: ${Math.round((live?.bpm_conf ?? 0) * 100)}%`
            }
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-bold transition-all ${gMeta.cls}`}
          >
            {gMeta.icon}
            {isIt ? gMeta.it : gMeta.en}
            {isVideoAudio
              ? dialogueProtected
                ? ` • ${vadPct}%`
                : ` • ${bpm} BPM`
              : showPannsPct
                ? ` • ${pannsConfPct}% AI`
                : gMeta.showBpm
                  ? ` • ${bpm} BPM`
                  : ""}
          </span>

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

      {/* Now Playing (Windows Media Session) + Classifier Source + Privacy Toggle */}
      {(hasMedia || srcLabel) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.06] pt-2">
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-full border border-white/10 bg-slate-950/55 px-3 py-1">
            {hasMedia ? (
              <>
                <span
                  className={`h-2 w-2 shrink-0 rounded-full ${
                    isPlaying
                      ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.75)]"
                      : "bg-amber-400/75"
                  }`}
                />
                <span className="shrink-0 text-[10px] font-bold uppercase tracking-wide text-slate-400">
                  {isIt ? "In Riproduzione:" : "Now Playing:"}
                </span>
                <span
                  className={`min-w-0 truncate text-[11px] font-semibold ${
                    hideTitle ? "select-none text-slate-400 tracking-widest" : "text-slate-100"
                  }`}
                  title={hideTitle ? (isIt ? "Titolo nascosto" : "Title hidden") : mediaLabel}
                >
                  {hideTitle ? "•••••• – ••••••" : mediaLabel}
                </span>
              </>
            ) : (
              <span className="text-[10.5px] font-medium text-slate-400">
                {isIt ? "Riconoscimento audio locale attivo" : "Local audio recognition active"}
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {srcLabel && (
              <span
                className="rounded-full border border-indigo-400/35 bg-indigo-500/15 px-2.5 py-0.5 text-[9.5px] font-bold uppercase tracking-wider text-indigo-200"
                title={isIt ? "Sorgente riconoscimento audio offline" : "Offline audio recognition source"}
              >
                {srcLabel}
              </span>
            )}
            {hasMedia && (
              <button
                type="button"
                onClick={() => callApi("set_hide_media_title", !hideTitle)}
                className="inline-flex h-6 w-6 items-center justify-center rounded-full border border-white/10 bg-white/[0.06] text-slate-300 transition hover:border-white/25 hover:bg-white/[0.12] hover:text-white"
                title={
                  hideTitle
                    ? isIt
                      ? "Mostra titolo traccia"
                      : "Show track title"
                    : isIt
                      ? "Nascondi titolo (privacy / registrazione schermo)"
                      : "Hide title (privacy / screen recording)"
                }
                aria-label={isIt ? "Toggle privacy titolo" : "Toggle title privacy"}
              >
                {hideTitle ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              </button>
            )}
          </div>
        </div>
      )}

      {/* Live Instrument Indicators + Auto-Stile Genere Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-2">
        <div className="flex flex-wrap items-center gap-3 text-[10.5px] font-semibold text-slate-300">
          {isVideoAudio ? (
            <>
              <div className="flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full transition-all ${live?.beat || live?.snare ? "bg-rose-400 shadow-[0_0_8px_#fb7185]" : "bg-rose-400/30"}`} />
                <span>{isIt ? "Percussivo" : "Percussive"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-rose-500 to-amber-400 transition-all duration-75" style={{ width: `${percPct}%` }} />
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-cyan-300/70" />
                <span>{isIt ? "Armonico" : "Harmonic"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-indigo-400 transition-all duration-100" style={{ width: `${harmPct}%` }} />
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-fuchsia-400/70" />
                <span>{isIt ? "Sub-Bass" : "Sub-Bass"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-fuchsia-500 to-amber-400 transition-all duration-100" style={{ width: `${subPct}%` }} />
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full transition-all ${live?.beat ? "bg-rose-400 shadow-[0_0_8px_#fb7185]" : "bg-rose-400/30"}`} />
                <span>{isIt ? "Cassa" : "Kick"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-rose-500 to-amber-400 transition-all duration-75" style={{ width: `${kickPct}%` }} />
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full transition-all ${live?.snare ? "bg-cyan-300 shadow-[0_0_8px_#67e8f9]" : "bg-cyan-300/30"}`} />
                <span>{isIt ? "Rullante" : "Snare"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-sky-300 transition-all duration-75" style={{ width: `${snarePct}%` }} />
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <span className={`h-2 w-2 rounded-full transition-all ${(live?.speech_confidence ?? 0) >= 0.58 ? "bg-amber-300 shadow-[0_0_8px_#fcd34d]" : "bg-emerald-400/40"}`} />
                <span>{isIt ? "Voce / Melodia" : "Voice / Melody"}</span>
                <div className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
                  <div className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-amber-300 transition-all duration-100" style={{ width: `${vocalPct}%` }} />
                </div>
              </div>
            </>
          )}
        </div>

        <ToggleSwitch
          checked={autoGenre}
          onChange={(checked) => callApi("set_audio_options", { auto_genre: checked })}
          label={isIt ? "Auto-Stile Genere" : "Auto-Genre Style"}
        />
      </div>
    </div>
  );
};
