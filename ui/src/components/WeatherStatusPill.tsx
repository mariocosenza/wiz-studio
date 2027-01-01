// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React from "react";
import { Cloud, CloudLightning, CloudRain, CloudSnow, Moon, Sun, Thermometer, Wind } from "lucide-react";
import type { Lang, LiveState } from "../types";

interface Props {
  live: LiveState | null;
  lang: Lang;
}

const WX_LABELS: Record<string, { it: string; en: string }> = {
  wx_clear: { it: "Soleggiato", en: "Sunny / Clear" },
  wx_partly_cloudy: { it: "Parz. Nuvoloso", en: "Partly Cloudy" },
  wx_overcast: { it: "Nuvoloso", en: "Overcast" },
  wx_fog: { it: "Nebbia", en: "Foggy" },
  wx_drizzle: { it: "Pioggerella", en: "Light Drizzle" },
  wx_rain: { it: "Pioggia", en: "Rain" },
  wx_snow: { it: "Neve", en: "Snow" },
  wx_storm: { it: "Temporale", en: "Thunderstorm" },
};

const ENV_SCENES = new Set([
  "live_weather",
  "live_radar",
  "live_temperature",
  "circadian",
  "lunar_cycle",
  "twilight_sky",
  "combined_env",
]);

export const WeatherStatusPill: React.FC<Props> = ({ live, lang }) => {
  if (!live || live.mode !== "scene" || !ENV_SCENES.has(live.active_scene)) return null;

  const w = live.weather;
  const isSim = w.sim_temp_c !== null && w.sim_temp_c !== undefined;
  const realT = isSim ? w.sim_temp_c! : w.temp;
  const appT = isSim
    ? Number((realT! >= 27 ? realT! + 1.5 : realT! <= 12 ? realT! - 1.4 : realT! - 0.5).toFixed(1))
    : (w.apparent_temp ?? w.temp);

  const condKey = w.cond_key || "wx_clear";
  const condLbl = WX_LABELS[condKey]?.[lang] ?? WX_LABELS.wx_clear[lang];
  const CondIcon =
    condKey === "wx_storm"
      ? CloudLightning
      : condKey === "wx_rain" || condKey === "wx_drizzle"
        ? CloudRain
        : condKey === "wx_snow"
          ? CloudSnow
          : condKey === "wx_overcast" || condKey === "wx_partly_cloudy" || condKey === "wx_fog"
            ? Cloud
            : live.active_scene === "lunar_cycle" || (live.astro.solar_elev < -2 && live.active_scene !== "live_temperature")
              ? Moon
              : Sun;

  const zone =
    realT === null || realT === undefined
      ? null
      : realT <= 5
        ? { lbl: lang === "it" ? "Freddo ≤5°C" : "Cold ≤5°C", cls: "bg-blue-500/30 text-blue-100" }
        : realT <= 13
          ? { lbl: lang === "it" ? "Fresco" : "Cool", cls: "bg-cyan-500/30 text-cyan-100" }
          : realT <= 21
            ? { lbl: lang === "it" ? "Mite" : "Mild", cls: "bg-emerald-500/30 text-emerald-100" }
            : realT <= 25
              ? { lbl: lang === "it" ? "Tiepido" : "Warm-Mild", cls: "bg-lime-500/30 text-lime-100" }
              : realT <= 30
                ? { lbl: lang === "it" ? "Caldo >25°C" : "Warm >25°C", cls: "bg-orange-500/35 text-orange-100" }
                : { lbl: lang === "it" ? "Intenso >30°C" : "Hot >30°C", cls: "bg-red-500/35 text-red-100" };

  return (
    <div className="pointer-events-none mb-2 flex flex-wrap items-center justify-center gap-2 self-center rounded-full bg-slate-950/60 px-4 py-1.5 text-[11px] font-semibold text-slate-100 shadow-xl ring-1 ring-white/10 backdrop-blur-2xl">
      <span className="inline-flex items-center gap-1.5 text-sky-200">
        <CondIcon className="h-3.5 w-3.5" />
        {condLbl}
      </span>
      <span className="h-3 w-px bg-white/15" />
      <span className="inline-flex items-center gap-1.5">
        <Thermometer className="h-3.5 w-3.5 text-orange-300" />
        {realT !== null && realT !== undefined
          ? lang === "it"
            ? `SX: ${realT.toFixed(1)}°C Reale | DX: ${(appT ?? realT).toFixed(1)}°C Percepita`
            : `L: ${realT.toFixed(1)}°C Real | R: ${(appT ?? realT).toFixed(1)}°C Feels`
          : "—"}
      </span>
      {zone && <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${zone.cls}`}>{zone.lbl}</span>}
      <span className="h-3 w-px bg-white/15" />
      <span className="inline-flex items-center gap-1 text-cyan-200">
        <CloudRain className="h-3 w-3" />
        {w.rain > 0.05
          ? `Radar: ${w.rain.toFixed(1)} mm/h`
          : lang === "it"
            ? "0.0 mm/h Asciutto"
            : "0.0 mm/h Dry"}
      </span>
      <span className="inline-flex items-center gap-1 text-slate-300">
        <Wind className="h-3 w-3" />
        {w.cloud}% {lang === "it" ? "Nuvole" : "Cloud"}
      </span>
    </div>
  );
};
