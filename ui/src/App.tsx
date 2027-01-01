// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import {
  Activity,
  Check,
  CloudRain,
  Copy,
  Film,
  Globe,
  HelpCircle,
  LampCeiling,
  Layers,
  Monitor,
  Music,
  Power,
  Radar,
  RefreshCw,
  Search,
  Sliders,
  Smartphone,
  Sparkles,
  Sun,
  Thermometer,
  Timer,
  Trash2,
  Wifi,
  ArrowLeftRight,
  ChevronDown,
  Eye,
  EyeOff,
  FlaskConical,
  Minus,
  PanelBottomClose,
  Square,
  X as CloseIcon,
} from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { callApi, fetchBootstrap, fetchLanInfo, subscribeLive } from "./api";
import { RoomPhotoEyedropper } from "./components/RoomPhotoEyedropper";
import { BpmBar } from "./components/BpmBar";
import { PhoneCamStreamer } from "./components/PhoneCamStreamer";
import { PresenceSenseCard } from "./components/PresenceSenseCard";
import { type CameraAngle, RoomStage3D } from "./components/RoomStage3D";
import { SamplingZonePreview } from "./components/SamplingZonePreview";
import { SpectrumVisualizer } from "./components/SpectrumVisualizer";
import { ToggleSwitch } from "./components/ToggleSwitch";
import { GlobalTooltipHost } from "./components/Tooltip";
import { WeatherStatusPill } from "./components/WeatherStatusPill";
import { DAY_LABELS, UI_TEXT } from "./i18n";
import type { BootstrapData, GlassProfile, Lang, LiveState, ScheduleRule } from "./types";

type TabId =
  | "normal"
  | "screen"
  | "audio"
  | "hybrid"
  | "scenes"
  | "weather"
  | "timers"
  | "calibration"
  | "network";

const Tip: React.FC<{ text: string; title?: string }> = ({ text, title }) => (
  <span
    data-tip-title={title}
    data-tip-desc={text}
    className="inline-flex cursor-help text-slate-400 hover:text-blue-300"
  >
    <HelpCircle className="h-3.5 w-3.5" />
  </span>
);

export default function App() {
  const [boot, setBoot] = useState<BootstrapData | null>(null);
  const [live, setLive] = useState<LiveState | null>(null);
  const [lang, setLang] = useState<Lang>("it");
  const [tab, setTab] = useState<TabId>("normal");
  const [cameraAngle, setCameraAngle] = useState<CameraAngle>("front");
  const [pureView, setPureView] = useState(false);
  const [maxCap, setMaxCap] = useState(85);
  const [minFloor, setMinFloor] = useState(32);
  const [fixtureMode, setFixtureMode] = useState("stereo");

  // Local editable states synced with backend
  const [kelvin, setKelvin] = useState(4500);
  const [normalDim, setNormalDim] = useState(90);
  const [balance, setBalance] = useState(0);
  const [scrMon, setScrMon] = useState(0);
  const [scrSource, setScrSource] = useState<"monitor" | "webcam" | "phone_cam">("monitor");
  const [scrCamIdx, setScrCamIdx] = useState(0);
  const [scrCamCrop, setScrCamCrop] = useState(0);
  const [scrInt, setScrInt] = useState<"bright" | "mid" | "dim">("mid");
  const [scrBgPrio, setScrBgPrio] = useState(85);
  const [scrSmooth, setScrSmooth] = useState(65);
  const [scrSat, setScrSat] = useState(125);
  const [scrCrop, setScrCrop] = useState(true);
  const [backlight, setBacklight] = useState(true);
  const [antiWhite, setAntiWhite] = useState(true);
  const [antiWhiteStrength, setAntiWhiteStrength] = useState(80);
  const [regiaMode, setRegiaMode] = useState(true);
  const [ignoreMask, setIgnoreMask] = useState<"none" | "cinema_subs" | "gaming_hud">("cinema_subs");
  const [lanInfo, setLanInfo] = useState<{ ip: string; port: number; url: string; enabled: boolean } | null>(null);
  const [copiedHook, setCopiedHook] = useState<string | null>(null);
  const [lanDirty, setLanDirty] = useState(false);
  const [demoMode, setDemoMode] = useState(false);
  const [minToTray, setMinToTray] = useState(true);
  const [wizStep, setWizStep] = useState<0 | 1 | 2 | 3>(0);
  const [trimYB, setTrimYB] = useState(0);
  const [trimGM, setTrimGM] = useState(0);
  const [audDev, setAudDev] = useState("");
  const [audMode, setAudMode] = useState("stereo_pan");
  const [audPal, setAudPal] = useState("cyberpunk_stereo");
  const [audPunch, setAudPunch] = useState(72);
  const [audXo, setAudXo] = useState(140);
  const [audSens, setAudSens] = useState(135);
  const [audBeatBoost, setAudBeatBoost] = useState(true);
  const [audDropSens, setAudDropSens] = useState(70);
  const [hybBal, setHybBal] = useState(45);
  const [sceneCat, setSceneCat] = useState("all");
  const [sceneSearch, setSceneSearch] = useState("");
  const [sceneSpeed, setSceneSpeed] = useState(100);
  const [scenePhase, setScenePhase] = useState(0);
  const [sceneBright, setSceneBright] = useState(90);
  const [city, setCity] = useState("Rome, IT");
  const [lat, setLat] = useState(41.9028);
  const [lon, setLon] = useState(12.4964);
  const [simTemp, setSimTemp] = useState<number>(21.5);
  const [simRadar, setSimRadar] = useState<number>(0.0);
  const [wxInterval, setWxInterval] = useState<number>(10);
  const [solidL, setSolidL] = useState<string>("#0038FF");
  const [solidR, setSolidR] = useState<string>("#00E5FF");
  const [solidDim, setSolidDim] = useState<number>(90);
  const [sleepMin, setSleepMin] = useState(15);
  const [durMin, setDurMin] = useState(30);
  const [durAct, setDurAct] = useState("relax_2200");
  const [rules, setRules] = useState<ScheduleRule[]>([]);
  const [profile, setProfile] = useState<GlassProfile | null>(null);
  const [curveShadow, setCurveShadow] = useState(100);
  const [curveMid, setCurveMid] = useState(100);
  const [curveWhite, setCurveWhite] = useState(100);
  const [puck, setPuck] = useState({ x: 0.36, y: 0.5 });
  const [ipL, setIpL] = useState("192.168.1.101");
  const [ipR, setIpR] = useState("192.168.1.102");
  const [presEnabled, setPresEnabled] = useState(false);
  const [presPhoneIp, setPresPhoneIp] = useState("");
  const [presPhoneMac, setPresPhoneMac] = useState("");
  const [presIdleMin, setPresIdleMin] = useState(20);
  const [presWifiSens, setPresWifiSens] = useState(65);
  const [presWelcomeAct, setPresWelcomeAct] = useState("normal");
  const [presAwayAct, setPresAwayAct] = useState("off");
  const [presNightMotion, setPresNightMotion] = useState(true);
  const [presRoomKey, setPresRoomKey] = useState(false);
  const [presRoomRadius, setPresRoomRadius] = useState(55);
  const [presRoomBaseMs, setPresRoomBaseMs] = useState(0);
  const [latTrimL, setLatTrimL] = useState(0);
  const [latTrimR, setLatTrimR] = useState(0);
  const padRef = useRef<HTMLDivElement | null>(null);

  const t = (k: string) => UI_TEXT[lang][k] ?? UI_TEXT.it[k] ?? k;

  // Custom frameless Tauri window controls (gracefully no-op outside Tauri)
  const handleWinControl = async (action: "tray" | "min" | "max" | "close") => {
    try {
      const { getCurrentWindow } = await import("@tauri-apps/api/window");
      const win = getCurrentWindow();
      if (action === "tray") await win.hide();
      else if (action === "min") await win.minimize();
      else if (action === "max") await win.toggleMaximize();
      else if (minToTray) await win.hide();
      else await win.close();
    } catch {
      // ignore when running inside a regular browser
    }
  };

  const applyTrim = (yb: number, gm: number) => {
    const gmF = gm / 100;
    const ybF = yb / 100;
    setPuck({ x: Math.max(0, Math.min(1, 0.5 - gmF * 0.5)), y: Math.max(0, Math.min(1, 0.5 - ybF * 0.5)) });
    callApi("update_a60_curve", {
      magenta_green_trim: Number(gmF.toFixed(3)),
      bright_100: [
        Number((0.9 - ybF * 0.25).toFixed(2)),
        Number((1.06 + gmF * 0.22).toFixed(2)),
        Number((0.94 + ybF * 0.28).toFixed(2)),
      ],
    });
  };

  useEffect(() => {
    fetchBootstrap()
      .then((b) => {
        setBoot(b);
        setLang((b.config.language === "en" ? "en" : "it") as Lang);
        setMaxCap(b.config.max_brightness_cap ?? 100);
        setMinFloor(b.config.min_visibility_floor ?? 10);
        setFixtureMode(b.config.fixture_mode ?? "stereo");
        setKelvin(b.config.normal_kelvin ?? 4500);
        setNormalDim(b.config.normal_brightness ?? 90);
        setBalance(b.config.normal_balance ?? 0);
        setScrMon(b.config.screen_monitor_index ?? 0);
        setScrSource((b.config.screen_video_source ?? "monitor") as any);
        setScrCamIdx(Number(b.config.screen_webcam_index ?? 0));
        setScrCamCrop(Number(b.config.screen_cam_crop_pct ?? 0));
        setScrInt((b.config.screen_intensity_mode ?? "bright") as any);
        setScrBgPrio(Math.round((b.config.screen_bg_priority ?? 0.85) * 100));
        setScrSmooth(Math.round((b.config.screen_smoothing ?? 0.65) * 100));
        setScrSat(Math.round((b.config.screen_saturation_bias ?? 1.25) * 100));
        setScrCrop(Boolean(b.config.screen_auto_crop ?? true));
        setBacklight(Boolean(b.config.backlight_immersivo ?? false));
        setAntiWhite(Boolean(b.config.screen_anti_white ?? true));
        setAntiWhiteStrength(Number(b.config.screen_anti_white_strength ?? 80));
        setRegiaMode(Boolean(b.config.screen_regia_mode ?? true));
        setIgnoreMask((b.config.screen_ignore_mask ?? "cinema_subs") as any);
        setDemoMode(Boolean(b.config.demo_mode ?? false));
        setMinToTray(Boolean(b.config.minimize_to_tray ?? true));
        setAudDev(b.config.audio_device_name ?? "");
        setAudMode(b.config.audio_mode ?? "stereo_pan");
        setAudPal(b.config.audio_palette ?? "neon_club");
        setAudPunch(Math.round((b.config.audio_punchiness ?? 1.35) * 100));
        setAudXo(b.config.audio_crossover_hz ?? 140);
        setAudSens(Math.round((b.config.audio_sensitivity ?? 1.35) * 100));
        setAudBeatBoost(Boolean((b.config.audio_beat_boost ?? 0.65) > 0.1));
        setAudDropSens(Number(b.config.audio_drop_sensitivity ?? 70));
        setHybBal(Math.round((b.config.video_audio_balance ?? 0.5) * 100));
        setSceneSpeed(Math.round((b.config.scene_speed ?? 1.0) * 100));
        setScenePhase(Math.round((b.config.scene_phase_lr ?? 0.0) * 100));
        setSceneBright(b.config.scene_brightness ?? 90);
        setCity(b.config.weather_city ?? "Rome, IT");
        setWxInterval(Number(b.config.weather_refresh_minutes ?? 10));
        setLat(b.config.circadian_lat ?? 41.9028);
        setLon(b.config.circadian_lon ?? 12.4964);
        setRules(b.rules ?? []);
        setProfile(b.profile);
        setCurveShadow(Math.round((b.curve.shadow_15?.[1] ?? 1.0) * 100));
        setCurveMid(Math.round((b.curve.midtone_50?.[1] ?? 1.0) * 100));
        setCurveWhite(Math.round((b.curve.bright_100?.[1] ?? 1.0) * 100));
        setPuck({ x: 0.5 - (b.curve.magenta_green_trim ?? 0) * 0.5, y: 0.5 });
        setTrimGM(Math.round((b.curve.magenta_green_trim ?? 0) * 100));
        setIpL(b.config.left_ip ?? "192.168.1.101");
        setIpR(b.config.right_ip ?? "192.168.1.102");
        setPresEnabled(Boolean(b.config.presence_enabled ?? false));
        setPresPhoneIp(String(b.config.presence_phone_ip ?? ""));
        setPresPhoneMac(String(b.config.presence_phone_mac ?? ""));
        setPresIdleMin(Number(b.config.presence_idle_minutes ?? 15));
        setPresWifiSens(Math.round(Number(b.config.presence_wifi_sensitivity ?? 0.6) * 100));
        setPresWelcomeAct(String(b.config.presence_welcome_action ?? "normal"));
        setPresAwayAct(String(b.config.presence_away_action ?? "off"));
        setPresNightMotion(Boolean(b.config.presence_night_motion_light ?? true));
        setPresRoomKey(Boolean(b.config.presence_room_key_mode ?? false));
        setPresRoomRadius(Number(b.config.presence_room_radius ?? 55));
        setPresRoomBaseMs(Number(b.config.presence_room_baseline_rtt_ms ?? 0));
        setLatTrimL(Number(b.config.manual_delay_offset_left_ms ?? 0));
        setLatTrimR(Number(b.config.manual_delay_offset_right_ms ?? 0));
      })
      .catch(() => undefined);

    fetchLanInfo().then(setLanInfo).catch(() => undefined);

    return subscribeLive(setLive);
  }, []);

  const filteredScenes = useMemo(() => {
    if (!boot) return [];
    const q = sceneSearch.trim().toLowerCase();
    return boot.scenes.filter((s) => {
      const catOk =
        sceneCat === "all" ||
        (sceneCat === "env" ? s.category === "weather" || s.category === "astro" : s.category === sceneCat);
      if (!catOk) return false;
      if (!q) return true;
      return `${s.title_it} ${s.desc_it} ${s.title_en} ${s.desc_en}`.toLowerCase().includes(q);
    });
  }, [boot, sceneCat, sceneSearch]);

  const toggleLanguage = async () => {
    const next: Lang = lang === "it" ? "en" : "it";
    setLang(next);
    await callApi("set_language", next);
  };

  const patchProfile = async (patch: Partial<GlassProfile>) => {
    if (!profile) return;
    const next = { ...profile, ...patch };
    setProfile(next);
    await callApi("update_glass_profile", patch);
  };

  const handlePadPointer = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!padRef.current) return;
    const r = padRef.current.getBoundingClientRect();
    const nx = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
    const ny = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
    setPuck({ x: nx, y: ny });
    const trim = (0.5 - nx) * 1.7;
    const by = (0.5 - ny) * 0.55;
    callApi("update_a60_curve", {
      magenta_green_trim: Number(trim.toFixed(3)),
      bright_100: [
        Number((0.88 - by * 0.4).toFixed(2)),
        Number((1.08 + trim * 0.18).toFixed(2)),
        Number((0.90 + by * 0.55).toFixed(2)),
      ],
    });
  };

  const navItems: { id: TabId; label: string; icon: React.ReactNode; liveMode?: string }[] = [
    { id: "normal", label: t("tab_normal"), icon: <Sun className="h-4 w-4" />, liveMode: "normal" },
    { id: "screen", label: t("tab_screen"), icon: <Monitor className="h-4 w-4" />, liveMode: "screen" },
    { id: "audio", label: t("tab_audio"), icon: <Music className="h-4 w-4" />, liveMode: "audio" },
    { id: "hybrid", label: t("tab_hybrid"), icon: <Film className="h-4 w-4" />, liveMode: "video_audio" },
    { id: "scenes", label: t("tab_scenes"), icon: <Sparkles className="h-4 w-4" />, liveMode: "scene" },
    { id: "weather", label: t("tab_weather"), icon: <CloudRain className="h-4 w-4" /> },
    { id: "timers", label: t("tab_timers"), icon: <Timer className="h-4 w-4" /> },
    { id: "calibration", label: t("tab_calibration"), icon: <Sliders className="h-4 w-4" />, liveMode: "calibrate" },
    { id: "network", label: t("tab_network"), icon: <Wifi className="h-4 w-4" /> },
  ];

  const on = live?.power_on ?? true;
  const released = live?.released ?? false;
  const lr = live?.left_rgb ?? [251, 191, 36];
  const rr = live?.right_rgb ?? [56, 189, 248];
  const ld = on ? (live?.left_dim ?? 85) : 0;
  const rd = on ? (live?.right_dim ?? 85) : 0;
  const lCss = `rgb(${lr[0]}, ${lr[1]}, ${lr[2]})`;
  const rCss = `rgb(${rr[0]}, ${rr[1]}, ${rr[2]})`;

  return (
    <div
      className="pointer-events-none relative min-h-screen px-4 py-3.5 md:px-6"
      style={
        {
          "--l-rgb": `${lr[0]}, ${lr[1]}, ${lr[2]}`,
          "--r-rgb": `${rr[0]}, ${rr[1]}, ${rr[2]}`,
        } as React.CSSProperties
      }
    >
      {/* Seamless 100% Full-Viewport 3D Spatial Room Canvas (interactive via drag/orbit/click) */}
      <RoomStage3D
        live={live}
        lang={lang}
        profile={profile}
        cameraAngle={cameraAngle}
        pureView={pureView}
        onPatchProfile={patchProfile}
      />

      {/* VisionOS Portal Tooltip Host (z-9999, viewport-aware collision flipping) */}
      <GlobalTooltipHost lang={lang} />

      {/* Dedicated Full-Width Flush 36px Dark OS-Style Top Window Title Bar (desktop only) */}
      <div
        data-tauri-drag-region
        className="pointer-events-auto fixed inset-x-0 top-0 z-50 hidden h-9 select-none items-center justify-between border-b border-white/10 bg-[#0B0F17] pl-3 md:flex"
      >
        <div data-tauri-drag-region className="flex items-center gap-2">
          <div className="flex h-5 w-5 items-center justify-center rounded-md bg-gradient-to-br from-amber-400 to-blue-500">
            <LampCeiling className="h-3 w-3 text-slate-950" />
          </div>
          <span data-tauri-drag-region className="text-xs font-bold tracking-wide text-slate-200">
            WiZ Studio
          </span>
        </div>

        <div className="flex h-full items-center">
          <button
            type="button"
            onClick={() => handleWinControl("tray")}
            data-tip="min_tray"
            aria-label={t("min_tray")}
            className="flex h-9 w-10 items-center justify-center text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <ChevronDown className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => handleWinControl("min")}
            data-tip="win_min"
            aria-label="Minimize"
            className="flex h-9 w-11 items-center justify-center text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => handleWinControl("max")}
            data-tip="win_max"
            aria-label="Maximize"
            className="flex h-9 w-11 items-center justify-center text-slate-300 transition hover:bg-white/10 hover:text-white"
          >
            <Square className="h-3 w-3" />
          </button>
          <button
            type="button"
            onClick={() => handleWinControl("close")}
            data-tip="win_close"
            aria-label="Close"
            className="flex h-9 w-11 items-center justify-center text-slate-300 transition hover:bg-[#E81123] hover:text-white"
          >
            <CloseIcon className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className={`relative z-10 mx-auto flex w-full max-w-[1520px] flex-col gap-3 px-1 pt-2 md:px-3 md:pt-9 ${pureView ? "min-h-[calc(100vh-28px)] justify-between" : ""}`}>
        {/* Floating WiZ Studio Status / Action Bar cleanly underneath the 36px title bar */}
        <header className="glass-bar pointer-events-auto flex flex-wrap items-center gap-2 px-4 py-2">
          <div className="flex items-center gap-2 pr-1">
            <span className="text-sm font-extrabold tracking-tight">WiZ Studio</span>
          </div>

          <button
            onClick={() => setTab("network")}
            data-tip="status_left"
            className="studio-btn !py-1.5"
          >
            <span className={`h-2 w-2 rounded-full ${released ? "bg-slate-400" : live?.telem.left.online ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-rose-500"}`} />
            {t("left_bulb")} • {released ? t("released") : live?.telem.left.online ? t("online") : t("offline")}
          </button>

          <button
            onClick={() => setTab("network")}
            data-tip="status_right"
            className="studio-btn !py-1.5"
          >
            <span className={`h-2 w-2 rounded-full ${released ? "bg-slate-400" : live?.telem.right.online ? "bg-emerald-400 shadow-[0_0_8px_#34d399]" : "bg-rose-500"}`} />
            {t("right_bulb")} • {released ? t("released") : live?.telem.right.online ? t("online") : t("offline")}
          </button>

          {live?.timer && (
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-400/60 bg-blue-500/20 px-3 py-1.5 text-xs font-bold text-blue-100">
              <Timer className="h-3.5 w-3.5" />
              {live.timer.text} → {lang === "it" ? live.timer.target_it : live.timer.target_en}
              <button data-tip="tm_cancel" onClick={() => callApi("cancel_timers")} className="ml-1 rounded-full bg-white/15 px-2 py-0.5 text-[10px] hover:bg-white/25">
                {t("cancel")}
              </button>
            </div>
          )}

          <div className="flex-1" />

          <button
            data-tip="demo_mode"
            onClick={() => {
              const next = !demoMode;
              setDemoMode(next);
              callApi("set_demo_mode", next);
            }}
            className={`studio-btn !py-1.5 ${
              demoMode ? "!bg-gradient-to-r !from-amber-500/45 !to-fuchsia-500/40 !text-white ring-1 ring-amber-300/60" : ""
            }`}
          >
            <FlaskConical className="h-3.5 w-3.5" />
            {demoMode ? t("demo_active") : t("demo_mode")}
          </button>

          <button
            type="button"
            data-tip="min_tray_close"
            onClick={() => {
              const next = !minToTray;
              setMinToTray(next);
              callApi("set_minimize_to_tray", next);
            }}
            className={`hidden items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] font-semibold transition xl:inline-flex ${
              minToTray
                ? "border-blue-400/50 bg-blue-500/15 text-blue-100"
                : "border-white/12 bg-white/[0.06] text-slate-300 hover:bg-white/[0.1]"
            }`}
          >
            <PanelBottomClose className="h-3.5 w-3.5" />
            <span>{t("min_tray_close")}</span>
            <span
              className={`relative flex h-4 w-8 items-center rounded-full border transition-all ${
                minToTray
                  ? "border-blue-300/60 bg-blue-500 shadow-[0_0_10px_rgba(59,130,246,0.65)]"
                  : "border-white/20 bg-slate-800/90"
              }`}
            >
              <span
                className={`h-3 w-3 rounded-full bg-white shadow transition-transform duration-200 ${
                  minToTray ? "translate-x-[16px]" : "translate-x-[2px]"
                }`}
              />
            </span>
          </button>

          <button data-tip="lang_toggle" onClick={toggleLanguage} className="studio-btn !py-1.5">
            <Globe className="h-3.5 w-3.5" />
            {lang === "it" ? "IT / EN" : "EN / IT"}
          </button>

          <button
            data-tip="power_toggle"
            onClick={() => callApi("set_power", !on)}
            className={`studio-btn !py-1.5 ${on ? "!border-blue-400 !bg-blue-600/30 !text-white" : ""}`}
          >
            <Power className="h-3.5 w-3.5" />
            {on ? t("power_on") : t("power_off")}
          </button>

          <button
            data-tip="release_wiz"
            onClick={() => callApi("toggle_release")}
            className={`studio-btn !py-1.5 ${
              released
                ? "!border-emerald-400 !bg-emerald-600/30 !text-emerald-100"
                : "!border-rose-400/60 !bg-rose-950/60 !text-rose-100"
            }`}
          >
            {released ? t("resume_wiz") : t("release_wiz")}
          </button>
        </header>

        {/* Auto-offer Virtual Demo Mode if both physical bulbs are offline */}
        {!demoMode && !released && live && !live.telem.left.online && !live.telem.right.online && (
          <div className="pointer-events-auto flex flex-wrap items-center justify-between gap-2 rounded-full bg-amber-500/15 px-4 py-1.5 text-xs text-amber-100 ring-1 ring-amber-400/35 backdrop-blur-xl">
            <span className="flex items-center gap-2 font-medium">
              <FlaskConical className="h-3.5 w-3.5 text-amber-300" />
              {t("demo_banner")}
            </span>
            <button
              onClick={() => {
                setDemoMode(true);
                callApi("set_demo_mode", true);
              }}
              className="rounded-full bg-amber-400 px-3 py-1 text-[11px] font-bold text-slate-950 transition hover:brightness-110"
            >
              {t("demo_mode")}
            </button>
          </div>
        )}

        {/* Lower floating control dock — strictly anchored at bottom-16 (64px above window edge)
            so individual glass cards float cleanly with generous breathing room */}
        <div
          className="pointer-events-none flex w-full flex-col gap-2 md:fixed md:inset-x-0 md:bottom-16 md:z-20 md:mx-auto md:max-w-[1520px] md:px-6"
        >
          {/* Weather pill & Camera Angle Pills float cleanly right above the bottom dock */}
          <div className="relative hidden flex-col items-center justify-end md:flex">
            <WeatherStatusPill live={live} lang={lang} />
            <div className="pointer-events-auto flex flex-wrap items-center justify-center gap-1.5 self-center rounded-full bg-slate-950/55 p-1 shadow-xl backdrop-blur-xl">
              {(
                [
                  ["front", t("cam_front")],
                  ["left", t("cam_left")],
                  ["right", t("cam_right")],
                  ["ceiling", t("cam_ceiling")],
                ] as [CameraAngle, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  data-tip={`cam_${id}`}
                  onClick={() => setCameraAngle(id)}
                  className={`rounded-full px-3.5 py-1 text-[11px] font-semibold transition ${
                    cameraAngle === id
                      ? "bg-white/20 text-white shadow"
                      : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`}
                >
                  {label}
                </button>
              ))}
              <span className="mx-0.5 h-3.5 w-px bg-white/15" />
              <button
                data-tip="pure_view"
                onClick={() => setPureView((p) => !p)}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1 text-[11px] font-semibold transition ${
                  pureView ? "bg-blue-500/80 text-white shadow" : "text-slate-200 hover:bg-white/10"
                }`}
              >
                {pureView ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}
                {pureView ? t("show_ui") : t("hide_ui")}
              </button>
            </div>
          </div>

        {/* Lower floating control dock — cleanly hidden in Vista Pura mode (no outer dark box) */}
        {!pureView && (
        <div className="pointer-events-none flex flex-col gap-2 bg-transparent md:max-h-[42vh]">

        {/* Compact Single-Row Top Control Dock (L/R Bars + Calibrated/Raw + Fixture Mode + Max Brightness) */}
        <div className="glass-bar pointer-events-auto flex flex-wrap items-center justify-between gap-2.5 px-4 py-2">
          {/* Left Bulb Mini Bar */}
          <div className="flex min-w-[140px] flex-1 items-center gap-2">
            <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: on ? lCss : "#334155", boxShadow: on ? `0 0 8px ${lCss}` : "none" }} />
            <div className="flex flex-1 flex-col gap-0.5">
              <div className="flex justify-between text-[10px] font-semibold text-slate-200">
                <span>SX</span>
                <span className="tabular-nums">{on ? `${ld}%` : "OFF"}</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                <motion.div animate={{ width: `${ld}%`, backgroundColor: lCss }} transition={{ duration: 0.14 }} className="h-full rounded-full" />
              </div>
            </div>
          </div>

          {/* Right Bulb Mini Bar */}
          <div className="flex min-w-[140px] flex-1 items-center gap-2">
            <div className="flex flex-1 flex-col gap-0.5">
              <div className="flex justify-between text-[10px] font-semibold text-slate-200">
                <span className="tabular-nums">{on ? `${rd}%` : "OFF"}</span>
                <span>DX</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                <motion.div animate={{ width: `${rd}%`, backgroundColor: rCss }} transition={{ duration: 0.14 }} className="ml-auto h-full rounded-full" />
              </div>
            </div>
            <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: on ? rCss : "#334155", boxShadow: on ? `0 0 8px ${rCss}` : "none" }} />
          </div>

          {/* Calibrated / Raw Pill Toggle */}
          <div className="inline-flex shrink-0 rounded-full bg-white/[0.06] p-0.5 text-[10.5px]">
            <button data-tip="preview_calibrated" onClick={() => callApi("set_preview_raw", false)} className={`rounded-full px-2.5 py-1 font-semibold transition ${!live?.preview_raw ? "bg-blue-500 text-white shadow" : "text-slate-300 hover:text-white"}`}>{t("calibrated")}</button>
            <button data-tip="preview_raw" onClick={() => callApi("set_preview_raw", true)} className={`rounded-full px-2.5 py-1 font-semibold transition ${live?.preview_raw ? "bg-blue-500 text-white shadow" : "text-slate-300 hover:text-white"}`}>{t("raw")}</button>
          </div>

          {/* Fixture Mode Switch */}
          <div className="inline-flex shrink-0 flex-wrap rounded-full bg-white/[0.05] p-0.5">
            {[
              ["stereo", t("fm_stereo")],
              ["unified", t("fm_unified")],
              ["pingpong", t("fm_pingpong")],
            ].map(([id, label]) => (
              <button
                key={id}
                data-tip={`fm_${id}`}
                onClick={() => { setFixtureMode(id); callApi("set_fixture_mode", id); }}
                className={`rounded-full px-2.5 py-1 text-[10.5px] font-semibold transition ${fixtureMode === id ? "bg-blue-500/90 text-white shadow" : "text-slate-300 hover:text-white"}`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Global Max Brightness Slider */}
          <div data-tip="max_brightness" className="flex min-w-[180px] items-center gap-2">
            <span className="whitespace-nowrap text-[10.5px] font-semibold text-slate-300">{t("max_brightness")}</span>
            <input
              type="range"
              min={10}
              max={100}
              value={maxCap}
              onChange={(e) => { const v = Number(e.target.value); setMaxCap(v); callApi("set_global_bounds", v, minFloor); }}
              className="w-24"
            />
            <span className="w-8 text-right text-[11px] font-bold tabular-nums text-slate-100">{maxCap}%</span>
          </div>
        </div>

        {/* 9 Pill Navigation Tabs — Clean Wrap, ZERO Horizontal Scrollbar */}
        <nav className="pointer-events-auto flex flex-wrap items-center justify-center gap-1.5 py-0.5">
          {navItems.map((item) => {
            const active = tab === item.id;
            const isRunning = item.liveMode && live?.mode === item.liveMode;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-semibold transition-all whitespace-nowrap backdrop-blur-xl ${
                  active
                    ? "bg-white/20 text-white shadow-[0_0_22px_rgba(96,165,250,0.28)]"
                    : "bg-slate-950/40 text-slate-300 hover:bg-white/[0.12] hover:text-white"
                }`}
              >
                {item.icon}
                {item.label}
                {isRunning && (
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{
                      backgroundColor: `rgb(${lr[0]}, ${lr[1]}, ${lr[2]})`,
                      boxShadow: `0 0 8px rgb(${lr[0]}, ${lr[1]}, ${lr[2]})`,
                    }}
                  />
                )}
              </button>
            );
          })}
        </nav>

        {/* Active View Content — strictly invisible scroll container with matching rounded-[28px] clip */}
        <motion.main
          key={tab}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.16 }}
          className="dock-scroll pointer-events-none flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto rounded-[28px] border-0 bg-transparent p-0 shadow-none outline-none ring-0 backdrop-blur-none [&>*]:pointer-events-auto"
        >
          {/* 1. LUCE NORMALE */}
          {tab === "normal" && (
            <div className="glass-card flex flex-col gap-3.5 p-5">
              <div>
                <h2 className="mb-2 text-xs font-bold tracking-wide text-slate-100">{t("nl_presets")}</h2>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-5">
                  {boot?.normal_presets.map((p) => {
                    const isSelected = live?.mode === "normal" && Math.abs(kelvin - p.kelvin) <= 80 && Math.abs(normalDim - p.brightness) <= 3;
                    return (
                      <button
                        key={p.id}
                        data-tip={`nl_${p.id}`}
                        onClick={() => {
                          setKelvin(p.kelvin);
                          setNormalDim(p.brightness);
                          callApi("set_normal_light", p.kelvin, p.brightness, balance);
                        }}
                        style={
                          {
                            "--preset-glow": `${p.hex}36`,
                            "--preset-border": `${p.hex}AA`,
                          } as React.CSSProperties
                        }
                        className={`preset-card flex min-h-[78px] flex-col justify-between gap-2 p-3 text-left hover:-translate-y-0.5 ${
                          isSelected ? "!border-white/55 ring-1 ring-white/20" : ""
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span
                            className="h-6 w-6 rounded-full border border-white/75"
                            style={{ backgroundColor: p.hex, boxShadow: `0 0 18px ${p.hex}99` }}
                          />
                          {isSelected && (
                            <span
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: p.hex, boxShadow: `0 0 10px ${p.hex}` }}
                            />
                          )}
                        </div>
                        <div className="flex flex-col gap-0.5">
                          <span className="text-xs font-bold leading-snug text-slate-50">{t(`nl_${p.id}`)}</span>
                          <span className="text-[11px] text-slate-300/80">{p.kelvin}K • {p.brightness}%</span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <h2 className="mb-2 text-xs font-bold tracking-wide text-slate-100">{t("nl_controls")}</h2>
                <div className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
                  <div data-tip="kelvin" className="flex flex-col gap-2">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("kelvin")}</span><strong>{kelvin}K</strong></div>
                    <input type="range" min={2200} max={6500} step={50} value={kelvin} onChange={(e) => { const v = +e.target.value; setKelvin(v); callApi("set_normal_light", v, normalDim, balance); }} />
                  </div>
                  <div data-tip="brightness" className="flex flex-col gap-2">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("brightness")}</span><strong>{normalDim}%</strong></div>
                    <input type="range" min={1} max={100} value={normalDim} onChange={(e) => { const v = +e.target.value; setNormalDim(v); callApi("set_normal_light", kelvin, v, balance); }} />
                  </div>
                  <div data-tip="balance_lr" className="flex flex-col gap-2">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("balance_lr")}</span><strong>{balance > 0 ? `+${balance}%` : `${balance}%`}</strong></div>
                    <input type="range" min={-100} max={100} value={balance} onChange={(e) => { const v = +e.target.value; setBalance(v); callApi("set_normal_light", kelvin, normalDim, v); }} />
                  </div>
                </div>
                <div className="mt-3">
                  <button
                    data-tip="activate_normal"
                    onClick={() =>
                      live?.mode === "normal"
                        ? callApi("set_mode", "idle")
                        : callApi("set_normal_light", kelvin, normalDim, balance)
                    }
                    className={
                      live?.mode === "normal"
                        ? "inline-flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-5 py-2.5 text-xs font-bold text-white shadow-[0_8px_24px_rgba(244,63,94,0.42)] transition hover:brightness-110 active:translate-y-px"
                        : "studio-btn-primary"
                    }
                  >
                    {live?.mode === "normal" && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                    {live?.mode === "normal" ? t("stop_normal") : t("activate_normal")}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* 2. SYNC SCHERMO */}
          {tab === "screen" && (
            <div className="glass-card flex flex-col gap-3.5 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h2 className="text-sm font-bold">{t("scr_title")}</h2>
                  {/* Segmented Video Source Switch: Schermo PC | Webcam PC | Fotocamera Smartphone */}
                  <div data-tip="scr_video_source" className="inline-flex rounded-full bg-white/[0.06] p-0.5 text-[10.5px]">
                    {(
                      [
                        ["monitor", t("src_monitor")],
                        ["webcam", t("src_webcam")],
                        ["phone_cam", t("src_phone")],
                      ] as const
                    ).map(([id, label]) => (
                      <button
                        key={id}
                        type="button"
                        onClick={() => {
                          setScrSource(id);
                          callApi("set_screen_options", { video_source: id });
                        }}
                        className={`rounded-full px-2.5 py-1 font-semibold transition ${
                          scrSource === id ? "bg-blue-500 text-white shadow" : "text-slate-300 hover:text-white"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
                <span className="text-[11px] text-slate-400">{live?.screen_backend} • {live?.screen_ms ?? 0} ms</span>
              </div>

              {scrSource === "phone_cam" && (
                <PhoneCamStreamer lang={lang} activeRemote={Boolean(live?.phone_cam_active)} />
              )}

              {/* Top row: Monitor / Webcam selector + TV crop (for camera) + 4 sliders */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-[200px_1fr_1fr_1fr_1fr] md:items-end">
                {scrSource === "webcam" ? (
                  <label data-tip="scr_video_source" className="flex flex-col gap-1 text-[11px] text-slate-300">
                    {t("webcam_select")}
                    <select
                      className="studio-input !py-1.5 text-xs"
                      value={scrCamIdx}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setScrCamIdx(v);
                        callApi("set_screen_options", { webcam_index: v });
                      }}
                    >
                      {(boot?.webcams && boot.webcams.length > 0 ? boot.webcams : [{ index: 0, label: "Camera 0" }, { index: 1, label: "Camera 1" }]).map((c) => (
                        <option key={c.index} value={c.index}>{c.label}</option>
                      ))}
                    </select>
                  </label>
                ) : scrSource === "phone_cam" ? (
                  <div data-tip="scr_cam_crop" className="flex flex-col gap-1">
                    <div className="flex justify-between text-[11px]"><span className="truncate text-slate-300">{t("cam_crop")}</span><strong>{scrCamCrop}%</strong></div>
                    <input type="range" min={0} max={35} value={scrCamCrop} onChange={(e) => { const v = +e.target.value; setScrCamCrop(v); callApi("set_screen_options", { cam_crop_pct: v }); }} />
                  </div>
                ) : (
                  <label data-tip="scr_monitor" className="flex flex-col gap-1 text-[11px] text-slate-300">
                    {t("monitor")}
                    <select className="studio-input !py-1.5 text-xs" value={scrMon} onChange={(e) => { const v = +e.target.value; setScrMon(v); callApi("set_screen_options", { monitor_index: v }); }}>
                      {boot?.monitors.map((m) => <option key={m.index} value={m.index}>{m.label}</option>)}
                    </select>
                  </label>
                )}
                <div data-tip="scr_bg_priority" className="flex flex-col gap-1">
                  <div className="flex items-center justify-between text-[11px]"><span className="flex items-center gap-1 truncate text-slate-300">{t("bg_priority")}<Tip title={t("bg_priority")} text={t("bg_priority_tip")} /></span><strong>{scrBgPrio}%</strong></div>
                  <input type="range" min={0} max={100} value={scrBgPrio} onChange={(e) => { const v = +e.target.value; setScrBgPrio(v); callApi("set_screen_options", { bg_priority: v / 100 }); }} />
                </div>
                <div data-tip="scr_smoothing" className="flex flex-col gap-1">
                  <div className="flex justify-between text-[11px]"><span className="truncate text-slate-300">{t("smoothing")}</span><strong>{scrSmooth}%</strong></div>
                  <input type="range" min={0} max={85} value={scrSmooth} onChange={(e) => { const v = +e.target.value; setScrSmooth(v); callApi("set_screen_options", { smoothing: v / 100 }); }} />
                </div>
                <div data-tip="scr_saturation" className="flex flex-col gap-1">
                  <div className="flex justify-between text-[11px]"><span className="truncate text-slate-300">{t("saturation")}</span><strong>{(scrSat / 100).toFixed(2)}×</strong></div>
                  <input type="range" min={50} max={220} value={scrSat} onChange={(e) => { const v = +e.target.value; setScrSat(v); callApi("set_screen_options", { saturation_bias: v / 100 }); }} />
                </div>
                <div data-tip="scr_anti_white_strength" className="flex flex-col gap-1">
                  <div className="flex justify-between text-[11px]"><span className="truncate text-slate-300">{t("anti_white_strength")}</span><strong>{antiWhiteStrength}%</strong></div>
                  <input type="range" min={0} max={100} value={antiWhiteStrength} onChange={(e) => { const v = +e.target.value; setAntiWhiteStrength(v); callApi("set_screen_options", { screen_anti_white_strength: v }); }} />
                </div>
              </div>

              {/* Balanced lower 2-column grid (col-span-5 preview / col-span-7 controls) */}
              <div className="grid grid-cols-1 items-center gap-5 md:grid-cols-12">
                <div className="flex justify-center md:col-span-5 md:justify-start">
                  <SamplingZonePreview
                    lang={lang}
                    leftRgb={lr}
                    rightRgb={rr}
                    bgPriority={scrBgPrio / 100}
                    backlightMode={backlight}
                    ignoreMask={ignoreMask}
                    cropBox={live?.screen_crop_box}
                    moodState={live?.screen_mood_state}
                  />
                </div>

                <div className="flex flex-col gap-2.5 md:col-span-7">
                  <label data-tip="scr_ignore_mask" className="flex flex-col gap-1 text-[11px] text-slate-300">
                    {t("ignore_mask")}
                    <select
                      className="studio-input !py-1.5 text-xs"
                      value={ignoreMask}
                      onChange={(e) => {
                        const v = e.target.value as "none" | "cinema_subs" | "gaming_hud";
                        setIgnoreMask(v);
                        callApi("set_screen_options", { screen_ignore_mask: v });
                      }}
                    >
                      <option value="cinema_subs">{t("mask_cinema")}</option>
                      <option value="gaming_hud">{t("mask_gaming")}</option>
                      <option value="none">{t("mask_none")}</option>
                    </select>
                  </label>

                  <div className="flex flex-col gap-1 text-[11px] text-slate-300">
                    {t("intensity_profile")}
                    <div className="flex flex-wrap gap-1.5">
                      {(["bright", "mid", "dim"] as const).map((m) => (
                        <button
                          key={m}
                          data-tip={`scr_int_${m}`}
                          onClick={() => { setScrInt(m); setBacklight(false); callApi("set_screen_options", { intensity_mode: m, backlight_immersivo: false }); }}
                          className={`studio-btn !px-3 !py-1.5 text-[11px] ${!backlight && scrInt === m ? "!border-blue-400 !bg-blue-600/35 !text-white" : ""}`}
                        >
                          {t(`int_${m}`)}
                        </button>
                      ))}
                      <button
                        data-tip="scr_backlight"
                        onClick={() => { const next = !backlight; setBacklight(next); callApi("set_screen_options", { backlight_immersivo: next }); }}
                        className={`studio-btn !px-3 !py-1.5 text-[11px] ${backlight ? "!bg-gradient-to-r !from-amber-500/40 !to-blue-500/40 !text-white ring-1 ring-amber-300/60" : ""}`}
                      >
                        <Film className="h-3.5 w-3.5" />
                        {t("backlight_cine")}
                      </button>
                      <button
                        data-tip="scr_anti_white"
                        onClick={() => { const next = !antiWhite; setAntiWhite(next); callApi("set_screen_options", { screen_anti_white: next }); }}
                        className={`studio-btn !px-3 !py-1.5 text-[11px] ${antiWhite ? "!bg-emerald-500/25 !text-emerald-100 ring-1 ring-emerald-400/60" : ""}`}
                      >
                        {t("anti_white")}
                      </button>
                      <button
                        data-tip="scr_regia_mode"
                        onClick={() => { const next = !regiaMode; setRegiaMode(next); callApi("set_screen_options", { screen_regia_mode: next }); }}
                        className={`studio-btn !px-3 !py-1.5 text-[11px] ${regiaMode ? "!bg-sky-500/25 !text-sky-100 ring-1 ring-sky-400/60" : ""}`}
                      >
                        {t("regia_mode")}
                      </button>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-0.5">
                    <div className="flex flex-wrap items-center gap-3">
                      <ToggleSwitch
                        dataTip="scr_autocrop"
                        checked={scrCrop}
                        onChange={(checked) => { setScrCrop(checked); callApi("set_screen_options", { auto_crop: checked }); }}
                        label={t("autocrop")}
                      />
                      {scrSource === "webcam" && (
                        <div data-tip="scr_cam_crop" className="flex items-center gap-2 text-[11px] text-slate-200">
                          <span>{t("cam_crop")}</span>
                          <input type="range" min={0} max={35} value={scrCamCrop} onChange={(e) => { const v = +e.target.value; setScrCamCrop(v); callApi("set_screen_options", { cam_crop_pct: v }); }} className="w-24" />
                          <strong>{scrCamCrop}%</strong>
                        </div>
                      )}
                    </div>
                    <button
                      data-tip="activate_screen"
                      onClick={() => callApi("set_mode", live?.mode === "screen" ? "idle" : "screen")}
                      className={
                        live?.mode === "screen"
                          ? "inline-flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-5 py-2 text-xs font-bold text-white shadow-[0_8px_24px_rgba(244,63,94,0.42)] transition hover:brightness-110 active:translate-y-px"
                          : "studio-btn-primary !py-2"
                      }
                    >
                      {live?.mode === "screen" && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                      {live?.mode === "screen" ? t("stop_screen") : t("activate_screen")}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 3. SYNC MUSICA */}
          {tab === "audio" && (
            <div className="glass-card flex flex-col gap-5 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-bold">{t("aud_title")}</h2>
                <span className="rounded-full border border-white/10 bg-slate-950/60 px-3 py-1 text-[11px] text-slate-300">
                  {live?.audio_err || `${live?.audio_dev ?? "Standby"} • AGC ${live?.agc_gain ?? 1}×`}
                </span>
              </div>

              <SpectrumVisualizer
                leftBands={live?.left_bands ?? []}
                rightBands={live?.right_bands ?? []}
                active={live?.mode === "audio"}
                beat={live?.beat}
                leftRgb={lr}
                rightRgb={rr}
              />

              <BpmBar live={live} lang={lang} dropSens={audDropSens} onDropSensChange={setAudDropSens} />

              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <label data-tip="aud_device" className="flex flex-col gap-2 text-xs text-slate-300">
                  {t("audio_device")}
                  <select className="studio-input" value={audDev} onChange={(e) => { setAudDev(e.target.value); callApi("set_audio_options", { device_name: e.target.value }); }}>
                    {boot?.audio_devices.map((d) => <option key={d} value={d}>{d}</option>)}
                  </select>
                </label>
                <label data-tip="aud_mode" className="flex flex-col gap-2 text-xs text-slate-300">
                  {t("reactive_mode")}
                  <select className="studio-input" value={audMode} onChange={(e) => { setAudMode(e.target.value); callApi("set_audio_options", { mode: e.target.value }); }}>
                    <option value="stereo_pan">{t("am_stereo")}</option>
                    <option value="bass_treble">{t("am_bass")}</option>
                    <option value="spectral_flow">{t("am_flow")}</option>
                  </select>
                </label>
                <label data-tip="aud_palette" className="flex flex-col gap-2 text-xs text-slate-300">
                  {t("palette")}
                  <select className="studio-input" value={audPal} onChange={(e) => { setAudPal(e.target.value); callApi("set_audio_options", { palette: e.target.value }); }}>
                    {boot && Object.entries(boot.audio_palettes).map(([k, v]) => <option key={k} value={k}>{lang === "it" ? v.label_it : v.label_en}</option>)}
                  </select>
                </label>
                <div data-tip="aud_punchiness" className="flex flex-col gap-2">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("punchiness")}</span><strong>{audPunch}%</strong></div>
                  <input type="range" min={50} max={220} value={audPunch} onChange={(e) => { const v = +e.target.value; setAudPunch(v); callApi("set_audio_options", { punchiness: v / 100 }); }} />
                </div>
                <div data-tip="aud_crossover" className="flex flex-col gap-2">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("crossover")}</span><strong>{audXo} Hz</strong></div>
                  <input type="range" min={60} max={260} value={audXo} onChange={(e) => { const v = +e.target.value; setAudXo(v); callApi("set_audio_options", { crossover_hz: v }); }} />
                </div>
                <div data-tip="aud_sensitivity" className="flex flex-col gap-2">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("sensitivity")}</span><strong>{(audSens / 100).toFixed(2)}×</strong></div>
                  <input type="range" min={40} max={300} value={audSens} onChange={(e) => { const v = +e.target.value; setAudSens(v); callApi("set_audio_options", { sensitivity: v / 100 }); }} />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <button
                  data-tip="activate_audio"
                  onClick={() => callApi("set_mode", live?.mode === "audio" ? "idle" : "audio")}
                  className={
                    live?.mode === "audio"
                      ? "inline-flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-5 py-2.5 text-xs font-bold text-white shadow-[0_8px_24px_rgba(244,63,94,0.42)] transition hover:brightness-110 active:translate-y-px"
                      : "studio-btn-primary"
                  }
                >
                  {live?.mode === "audio" && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                  {live?.mode === "audio" ? t("stop_audio") : t("activate_audio")}
                </button>
                <button
                  data-tip="scr_backlight"
                  onClick={() => { const next = !backlight; setBacklight(next); callApi("set_screen_options", { backlight_immersivo: next }); }}
                  className={`studio-btn ${backlight ? "!bg-gradient-to-r !from-amber-500/40 !to-blue-500/40 !text-white ring-1 ring-amber-300/60" : ""}`}
                >
                  <Film className="h-3.5 w-3.5" />
                  {t("backlight_cine")}
                </button>
              </div>
            </div>
          )}

          {/* 4. SYNC VIDEO + AUDIO */}
          {tab === "hybrid" && (
            <div className="glass-card flex flex-col gap-5 p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <Film className="h-5 w-5 text-blue-400" />
                  <div>
                    <h2 className="text-sm font-bold text-slate-50">{t("hyb_title")}</h2>
                    <p className="text-[11px] text-slate-300">{t("hyb_desc")}</p>
                  </div>
                </div>
                <span className="rounded-full border border-white/10 bg-slate-950/60 px-3 py-1 text-[11px] text-slate-300">
                  {live?.screen_backend ?? "standby"} • {live?.audio_dev ?? "Standby"}
                </span>
              </div>

              {/* Segmented Video Source Switch + Phone Camera Streamer inside Sync Video + Audio */}
              <div className="flex flex-wrap items-center gap-2.5">
                <div data-tip="scr_video_source" className="inline-flex rounded-full bg-white/[0.06] p-0.5 text-[10.5px]">
                  {(
                    [
                      ["monitor", t("src_monitor")],
                      ["webcam", t("src_webcam")],
                      ["phone_cam", t("src_phone")],
                    ] as const
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => {
                        setScrSource(id);
                        callApi("set_screen_options", { video_source: id });
                      }}
                      className={`rounded-full px-2.5 py-1 font-semibold transition ${
                        scrSource === id ? "bg-blue-500 text-white shadow" : "text-slate-300 hover:text-white"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                {scrSource === "webcam" && (
                  <select
                    className="studio-input !py-1 text-xs"
                    value={scrCamIdx}
                    onChange={(e) => {
                      const v = +e.target.value;
                      setScrCamIdx(v);
                      callApi("set_screen_options", { webcam_index: v });
                    }}
                  >
                    {(boot?.webcams && boot.webcams.length > 0 ? boot.webcams : [{ index: 0, label: "Camera 0" }, { index: 1, label: "Camera 1" }]).map((c) => (
                      <option key={c.index} value={c.index}>{c.label}</option>
                    ))}
                  </select>
                )}
                {scrSource !== "monitor" && (
                  <div data-tip="scr_cam_crop" className="flex items-center gap-2 text-[11px] text-slate-200">
                    <span>{t("cam_crop")}</span>
                    <input type="range" min={0} max={35} value={scrCamCrop} onChange={(e) => { const v = +e.target.value; setScrCamCrop(v); callApi("set_screen_options", { cam_crop_pct: v }); }} className="w-24" />
                    <strong>{scrCamCrop}%</strong>
                  </div>
                )}
              </div>
              {scrSource === "phone_cam" && (
                <PhoneCamStreamer lang={lang} activeRemote={Boolean(live?.phone_cam_active)} />
              )}

              <SpectrumVisualizer
                leftBands={live?.left_bands ?? []}
                rightBands={live?.right_bands ?? []}
                active={live?.mode === "video_audio"}
                beat={live?.beat}
                leftRgb={lr}
                rightRgb={rr}
              />

              <BpmBar live={live} lang={lang} dropSens={audDropSens} onDropSensChange={setAudDropSens} />

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div data-tip="hyb_balance" className="glass-tile flex flex-col gap-2 p-3">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold text-sky-300">Video ({100 - hybBal}%)</span>
                    <span className="font-bold text-slate-100">{t("hyb_balance")}</span>
                    <span className="font-semibold text-pink-300">Audio ({hybBal}%)</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={hybBal}
                    onChange={(e) => {
                      const v = +e.target.value;
                      setHybBal(v);
                      callApi("set_video_audio_balance", v / 100);
                    }}
                  />
                </div>

                <div data-tip="hyb_balance" className="glass-tile flex flex-col gap-2 p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-1.5 font-semibold text-slate-200">
                      {t("bg_priority")}
                      <Tip text={t("bg_priority_tip")} />
                    </span>
                    <strong>{scrBgPrio}%</strong>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={scrBgPrio}
                    onChange={(e) => {
                      const v = +e.target.value;
                      setScrBgPrio(v);
                      callApi("set_screen_options", { bg_priority: v / 100 });
                    }}
                  />
                </div>
              </div>

              {/* Balanced lower 2-column grid (col-span-5 preview / col-span-7 controls) */}
              <div className="grid grid-cols-1 items-center gap-5 md:grid-cols-12">
                <div className="flex justify-center md:col-span-5 md:justify-start">
                  <SamplingZonePreview
                    lang={lang}
                    leftRgb={lr}
                    rightRgb={rr}
                    bgPriority={scrBgPrio / 100}
                    backlightMode={backlight}
                    ignoreMask={ignoreMask}
                    cropBox={live?.screen_crop_box}
                    moodState={live?.screen_mood_state}
                  />
                </div>

                <div className="flex flex-col gap-2.5 md:col-span-7">
                  <select
                    data-tip="scr_ignore_mask"
                    aria-label={t("ignore_mask")}
                    className="studio-input !py-1.5 text-xs"
                    value={ignoreMask}
                    onChange={(e) => {
                      const v = e.target.value as "none" | "cinema_subs" | "gaming_hud";
                      setIgnoreMask(v);
                      callApi("set_screen_options", { screen_ignore_mask: v });
                    }}
                  >
                    <option value="cinema_subs">{t("mask_cinema")}</option>
                    <option value="gaming_hud">{t("mask_gaming")}</option>
                    <option value="none">{t("mask_none")}</option>
                  </select>

                  <div className="flex flex-wrap gap-1.5">
                    {(["bright", "mid", "dim"] as const).map((m) => (
                      <button
                        key={m}
                        onClick={() => {
                          setScrInt(m);
                          setBacklight(false);
                          callApi("set_screen_options", { intensity_mode: m, backlight_immersivo: false });
                        }}
                        className={`studio-btn !px-3 !py-1.5 text-[11px] ${!backlight && scrInt === m ? "!border-blue-400 !bg-blue-600/35 !text-white" : ""}`}
                      >
                        {t(`int_${m}`)}
                      </button>
                    ))}
                    <button
                      data-tip="scr_backlight"
                      onClick={() => {
                        const next = !backlight;
                        setBacklight(next);
                        callApi("set_screen_options", { backlight_immersivo: next });
                      }}
                      className={`studio-btn !px-3 !py-1.5 text-[11px] ${backlight ? "!bg-gradient-to-r !from-amber-500/40 !to-blue-500/40 !text-white ring-1 ring-amber-300/60" : ""}`}
                    >
                      <Film className="h-3.5 w-3.5" />
                      {t("backlight_cine")}
                    </button>
                    <button
                      data-tip="scr_anti_white"
                      onClick={() => {
                        const next = !antiWhite;
                        setAntiWhite(next);
                        callApi("set_screen_options", { screen_anti_white: next });
                      }}
                      className={`studio-btn !px-3 !py-1.5 text-[11px] ${antiWhite ? "!bg-emerald-500/25 !text-emerald-100 ring-1 ring-emerald-400/60" : ""}`}
                    >
                      {t("anti_white")}
                    </button>
                  </div>

                  <div data-tip="scr_anti_white_strength" className="flex flex-col gap-1">
                    <div className="flex justify-between text-[11px]"><span className="text-slate-300">{t("anti_white_strength")}</span><strong>{antiWhiteStrength}%</strong></div>
                    <input type="range" min={0} max={100} value={antiWhiteStrength} onChange={(e) => { const v = +e.target.value; setAntiWhiteStrength(v); callApi("set_screen_options", { screen_anti_white_strength: v }); }} />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-0.5">
                    <div className="flex flex-wrap items-center gap-4">
                      <ToggleSwitch
                        dataTip="scr_autocrop"
                        checked={scrCrop}
                        onChange={(checked) => { setScrCrop(checked); callApi("set_screen_options", { auto_crop: checked }); }}
                        label={t("autocrop")}
                      />
                      <ToggleSwitch
                        dataTip="hyb_beat_boost"
                        checked={audBeatBoost}
                        accent="emerald"
                        onChange={(checked) => { setAudBeatBoost(checked); callApi("set_audio_options", { beat_boost: checked ? 0.65 : 0.0 }); }}
                        label={t("beat_boost")}
                      />
                    </div>
                    <button
                      data-tip="activate_hybrid"
                      onClick={() => callApi("set_mode", live?.mode === "video_audio" ? "idle" : "video_audio")}
                      className={
                        live?.mode === "video_audio"
                          ? "inline-flex items-center justify-center gap-2 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-5 py-2 text-xs font-bold text-white shadow-[0_8px_24px_rgba(244,63,94,0.42)] transition hover:brightness-110 active:translate-y-px"
                          : "studio-btn-primary !py-2"
                      }
                    >
                      {live?.mode === "video_audio" && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                      {live?.mode === "video_audio" ? t("stop_hybrid") : t("activate_hybrid")}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 5. SCENE (46: 36 Dinamiche + 10 Colori Statici) */}
          {tab === "scenes" && (
            <div className="glass-card flex flex-col gap-4 p-5">
              {/* Custom Left / Right Solid Color Picker */}
              <div className="glass-tile flex flex-wrap items-center justify-between gap-3 p-3.5">
                <span className="text-xs font-bold text-slate-100">{t("static_picker_title")}</span>
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <label data-tip="static_left" className="flex items-center gap-2">
                    <input type="color" value={solidL} onChange={(e) => { setSolidL(e.target.value); callApi("set_solid", e.target.value, solidR, solidDim); }} />
                    {t("static_left")}
                  </label>
                  <button
                    type="button"
                    data-tip="static_copy_lr"
                    onClick={() => { setSolidR(solidL); callApi("set_solid", solidL, solidL, solidDim); }}
                    className="studio-btn !px-3 !py-1 text-[11px]"
                  >
                    {t("static_copy_lr")}
                  </button>
                  <label data-tip="static_right" className="flex items-center gap-2">
                    <input type="color" value={solidR} onChange={(e) => { setSolidR(e.target.value); callApi("set_solid", solidL, e.target.value, solidDim); }} />
                    {t("static_right")}
                  </label>
                  <div data-tip="static_dim" className="flex items-center gap-2">
                    <input type="range" min={10} max={100} value={solidDim} onChange={(e) => { const v = +e.target.value; setSolidDim(v); callApi("set_solid", solidL, solidR, v); }} className="w-24" />
                    <strong className="w-8 tabular-nums">{solidDim}%</strong>
                  </div>
                  <button
                    data-tip="static_apply"
                    onClick={() =>
                      live?.mode === "solid"
                        ? callApi("set_mode", "idle")
                        : callApi("set_solid", solidL, solidR, solidDim)
                    }
                    className={
                      live?.mode === "solid"
                        ? "inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-4 py-1.5 text-xs font-bold text-white"
                        : "studio-btn-primary !px-4 !py-1.5"
                    }
                  >
                    {live?.mode === "solid" && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                    {live?.mode === "solid" ? t("static_stop") : t("static_apply")}
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap gap-2">
                  {[
                    ["all", t("cat_all")],
                    ["static", t("cat_static")],
                    ["nature", t("cat_nature")],
                    ["scifi", t("cat_scifi")],
                    ["relax", t("cat_relax")],
                    ["party", t("cat_party")],
                    ["env", t("cat_env")],
                  ].map(([id, label]) => (
                    <button
                      key={id}
                      onClick={() => setSceneCat(id)}
                      className={`studio-btn !py-1.5 ${sceneCat === id ? "!border-blue-400 !bg-blue-600/30 !text-white" : ""}`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    data-tip="sc_search"
                    className="studio-input w-56 pl-8"
                    placeholder={t("sc_search")}
                    value={sceneSearch}
                    onChange={(e) => setSceneSearch(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div data-tip="sc_speed" className="flex flex-col gap-1.5">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("sc_speed")}</span><strong>{(sceneSpeed / 100).toFixed(1)}×</strong></div>
                  <input type="range" min={20} max={300} value={sceneSpeed} onChange={(e) => { const v = +e.target.value; setSceneSpeed(v); callApi("set_scene_options", v / 100, scenePhase / 100, sceneBright); }} />
                </div>
                <div data-tip="sc_phase" className="flex flex-col gap-1.5">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("sc_phase")}</span><strong>{(scenePhase / 100).toFixed(1)}s</strong></div>
                  <input type="range" min={0} max={600} value={scenePhase} onChange={(e) => { const v = +e.target.value; setScenePhase(v); callApi("set_scene_options", sceneSpeed / 100, v / 100, sceneBright); }} />
                </div>
                <div data-tip="sc_bright" className="flex flex-col gap-1.5">
                  <div className="flex justify-between text-xs"><span className="text-slate-300">{t("sc_bright")}</span><strong>{sceneBright}%</strong></div>
                  <input type="range" min={10} max={100} value={sceneBright} onChange={(e) => { const v = +e.target.value; setSceneBright(v); callApi("set_scene_options", sceneSpeed / 100, scenePhase / 100, v); }} />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {filteredScenes.map((s) => {
                  const active = live?.mode === "scene" && live.active_scene === s.id;
                  return (
                    <button
                      key={s.id}
                      data-tip-title={lang === "it" ? s.title_it : s.title_en}
                      data-tip-desc={lang === "it" ? s.desc_it : s.desc_en}
                      data-tip-badge={
                        s.category === "static"
                          ? (lang === "it" ? "Colore Statico Calibrato" : "Calibrated Solid Color")
                          : s.category === "weather"
                            ? (lang === "it" ? "Meteo Live • Open-Meteo" : "Live Weather • Open-Meteo")
                            : s.category === "astro"
                              ? (lang === "it" ? "Ciclo Astronomico" : "Astro Cycle")
                              : (lang === "it" ? "SX + DX Indipendenti" : "L + R Independent")
                      }
                      onClick={() => (active ? callApi("set_mode", "idle") : callApi("activate_scene", s.id))}
                      style={
                        {
                          "--preset-glow": `${s.grad[0]}30`,
                          boxShadow: active
                            ? `0 0 28px ${s.grad[0]}45, 0 0 28px ${s.grad[1]}30`
                            : undefined,
                        } as React.CSSProperties
                      }
                      className={`preset-card flex flex-col gap-2.5 overflow-hidden p-5 text-left hover:-translate-y-0.5 ${
                        active ? "!bg-white/[0.14] ring-1 ring-emerald-400/70" : ""
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 text-xs font-bold text-slate-50">
                          {active && <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />}
                          {lang === "it" ? s.title_it : s.title_en}
                        </span>
                        <span
                          className="h-3.5 w-9 shrink-0 rounded-full border border-white/40"
                          style={{
                            background: `linear-gradient(90deg, ${s.grad[0]}, ${s.grad[1]})`,
                            boxShadow: active ? `0 0 12px ${s.grad[0]}88` : "none",
                          }}
                        />
                      </div>
                      <span className="text-[11px] leading-relaxed text-slate-300">{lang === "it" ? s.desc_it : s.desc_en}</span>
                      <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
                        <span className="inline-flex items-center gap-1 rounded-full bg-white/[0.06] px-2 py-0.5 text-slate-200">
                          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.grad[0] }} />
                          {s.id === "live_temperature"
                            ? (lang === "it" ? "SX Reale" : "L Real")
                            : (lang === "it" ? "SX" : "L")}
                        </span>
                        <span className="inline-flex items-center gap-1 rounded-full bg-white/[0.06] px-2 py-0.5 text-slate-200">
                          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: s.grad[1] }} />
                          {s.id === "live_temperature"
                            ? (lang === "it" ? "DX Percepita" : "R Feels")
                            : (lang === "it" ? "DX" : "R")}
                        </span>
                        <span className="ml-auto rounded-full bg-white/[0.05] px-2 py-0.5 capitalize text-slate-300/90">
                          {s.category === "static"
                            ? (lang === "it" ? "Statico" : "Static")
                            : s.category === "weather"
                              ? (lang === "it" ? "Meteo Live" : "Live Weather")
                              : s.category === "astro"
                                ? (lang === "it" ? "Ciclo Astro" : "Astro Cycle")
                                : s.category === "scifi"
                                  ? "Sci-Fi"
                                  : s.category === "nature"
                                    ? (lang === "it" ? "Natura" : "Nature")
                                    : s.category === "relax"
                                      ? "Relax"
                                      : "Party"}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* 6. METEO E ASTRI */}
          {tab === "weather" && (() => {
            const isSim = live?.weather.sim_temp_c !== null && live?.weather.sim_temp_c !== undefined;
            const dispReal = isSim ? live!.weather.sim_temp_c! : live?.weather.temp;
            const dispApp = isSim
              ? Number((dispReal! >= 27 ? dispReal! + 1.5 : dispReal! <= 12 ? dispReal! - 1.4 : dispReal! - 0.5).toFixed(1))
              : live?.weather.apparent_temp ?? live?.weather.temp;
            const bandKey =
              dispReal === null || dispReal === undefined
                ? null
                : dispReal <= 5
                  ? "wx_band_ice"
                  : dispReal <= 13
                    ? "wx_band_cool"
                    : dispReal <= 21
                      ? "wx_band_mild"
                      : dispReal <= 25
                        ? "wx_band_tepid"
                        : dispReal <= 30
                          ? "wx_band_warm"
                          : "wx_band_hot";
            const bandStyle =
              bandKey === "wx_band_ice"
                ? "border-blue-400/60 bg-blue-600/25 text-blue-100"
                : bandKey === "wx_band_cool"
                  ? "border-cyan-400/60 bg-cyan-500/20 text-cyan-100"
                  : bandKey === "wx_band_mild"
                    ? "border-emerald-400/60 bg-emerald-500/20 text-emerald-100"
                    : bandKey === "wx_band_tepid"
                      ? "border-lime-400/60 bg-lime-500/20 text-lime-100"
                      : bandKey === "wx_band_warm"
                        ? "border-orange-400/60 bg-orange-500/25 text-orange-100"
                        : "border-red-500/60 bg-red-600/25 text-red-100";
            const nextSec = live?.weather.next_refresh_s;
            const nextFmt =
              nextSec !== null && nextSec !== undefined
                ? `${String(Math.floor(nextSec / 60)).padStart(2, "0")}:${String(nextSec % 60).padStart(2, "0")}`
                : null;
            const quickEnvScenes = [
              { id: "live_weather", it: "Meteo Live Locale", en: "Live Local Weather" },
              { id: "live_radar", it: "Radar Precipitazioni", en: "Live Rain Radar" },
              { id: "live_temperature", it: "Temperatura Esterna Live", en: "Live Outdoor Temp" },
              { id: "circadian", it: "Ciclo Solare Naturale", en: "Natural Sun Cycle" },
              { id: "lunar_cycle", it: "Ciclo Lunare & Fasi", en: "Moon Phase Cycle" },
              { id: "combined_env", it: "Meteo + Giorno/Notte", en: "Combined Weather & Sky" },
            ];
            return (
              <div className="flex flex-col gap-4">
                {/* 1-Click Environmental Scene Shortcuts */}
                <div className="glass-card flex flex-col gap-2.5 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-100">{t("wx_quick_title")}</span>
                    <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-300">
                      <span className="rounded-full bg-white/[0.06] px-3 py-1">
                        {live?.weather.updated_hhmm
                          ? lang === "it"
                            ? `Aggiornato alle ${live.weather.updated_hhmm}${nextFmt ? ` • Prossimo tra ${nextFmt}` : ` • ${t("wx_manual")}`}`
                            : `Updated ${live.weather.updated_hhmm}${nextFmt ? ` • Next in ${nextFmt}` : ` • ${t("wx_manual")}`}`
                          : lang === "it"
                            ? "In attesa di aggiornamento..."
                            : "Waiting for update..."}
                      </span>
                      <select
                        data-tip="wx_interval"
                        aria-label={t("wx_interval")}
                        className="studio-input !py-1 !text-[11px]"
                        value={wxInterval}
                        onChange={(e) => {
                          const v = +e.target.value;
                          setWxInterval(v);
                          callApi("set_weather_interval", v);
                        }}
                      >
                        <option value={5}>{lang === "it" ? "Ogni 5 min" : "Every 5 min"}</option>
                        <option value={10}>{lang === "it" ? "Ogni 10 min" : "Every 10 min"}</option>
                        <option value={15}>{lang === "it" ? "Ogni 15 min" : "Every 15 min"}</option>
                        <option value={30}>{lang === "it" ? "Ogni 30 min" : "Every 30 min"}</option>
                        <option value={0}>{t("wx_manual")}</option>
                      </select>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {quickEnvScenes.map((qs) => {
                      const active = live?.mode === "scene" && live.active_scene === qs.id;
                      return (
                        <button
                          key={qs.id}
                          data-tip-title={lang === "it" ? qs.it : qs.en}
                          data-tip-desc={lang === "it" ? "Avvia o ferma subito questa scena ambientale in tempo reale." : "Start or stop this live environmental scene immediately."}
                          data-tip-badge={lang === "it" ? "Avvio Rapido" : "Quick Launch"}
                          onClick={() => (active ? callApi("set_mode", "idle") : callApi("activate_scene", qs.id))}
                          className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-[11px] font-semibold transition ${
                            active
                              ? "bg-gradient-to-r from-rose-500 to-red-600 text-white shadow-[0_0_16px_rgba(244,63,94,0.4)]"
                              : "bg-white/[0.07] text-slate-200 hover:bg-white/[0.14]"
                          }`}
                        >
                          {active && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                          {lang === "it" ? qs.it : qs.en}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="glass-card flex flex-col gap-4 p-5">
                    <div className="flex items-center justify-between">
                      <h2 className="flex items-center gap-2 text-sm font-bold"><Radar className="h-4 w-4 text-sky-400" />{t("wx_title")}</h2>
                      <button data-tip="wx_refresh" onClick={() => callApi("refresh_weather")} className="studio-btn !py-1"><RefreshCw className="h-3.5 w-3.5" />{t("wx_refresh")}</button>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <input data-tip="wx_city" className="studio-input flex-1" value={city} onChange={(e) => setCity(e.target.value)} placeholder={t("wx_city")} />
                      <button data-tip="wx_find" onClick={() => callApi("geocode_city", city)} className="studio-btn-primary">{t("wx_find")}</button>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <input data-tip="wx_lat" className="studio-input" type="number" step={0.0001} value={lat} onChange={(e) => { const v = +e.target.value; setLat(v); callApi("set_coords", v, lon); }} />
                      <input data-tip="wx_lon" className="studio-input" type="number" step={0.0001} value={lon} onChange={(e) => { const v = +e.target.value; setLon(v); callApi("set_coords", lat, v); }} />
                    </div>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("wx_temp")}</div><div className="text-base font-bold">{live?.weather.temp !== null && live?.weather.temp !== undefined ? `${live.weather.temp.toFixed(1)}°C` : "—"}</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("wx_rain")}</div><div className="text-base font-bold">{live?.weather.rain.toFixed(1) ?? "0.0"} mm/h</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("wx_clouds")}</div><div className="text-base font-bold">{live?.weather.cloud ?? 0}%</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("wx_wind")}</div><div className="text-base font-bold">{live?.weather.wind.toFixed(0) ?? 0} km/h</div></div>
                    </div>
                  </div>

                  <div className="glass-card flex flex-col gap-4 p-5">
                    <div className="flex items-center justify-between">
                      <h2 className="flex items-center gap-2 text-sm font-bold"><Sun className="h-4 w-4 text-amber-400" />{t("astro_title")}</h2>
                      <button
                        data-tip="astro_sim"
                        onClick={() => callApi("set_astro_sim", !live?.astro.sim_running, null)}
                        className={`studio-btn !py-1 ${live?.astro.sim_running ? "!border-amber-400 !bg-amber-500/20" : ""}`}
                      >
                        {live?.astro.sim_running ? t("astro_stop") : t("astro_sim")}
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("astro_sr")}</div><div className="text-base font-bold">{live?.astro.sunrise ?? "—"}</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("astro_ss")}</div><div className="text-base font-bold">{live?.astro.sunset ?? "—"}</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("astro_elev")}</div><div className="text-base font-bold">{live?.astro.solar_elev.toFixed(1) ?? "—"}°</div></div>
                      <div className="glass-tile p-3"><div className="text-[10px] uppercase text-slate-400">{t("astro_moon")}</div><div className="text-base font-bold">{Math.round(live?.astro.lunar_pct ?? 0)}%</div></div>
                    </div>
                    <input data-tip="astro_scrub" type="range" min={0} max={1439} defaultValue={720} onChange={(e) => callApi("set_astro_sim", false, +e.target.value)} />
                  </div>
                </div>

                {/* Live Outdoor Temperature Card + Simulation Slider */}
                <div className="glass-card flex flex-col gap-4 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h2 className="flex items-center gap-2 text-sm font-bold">
                      <Thermometer className="h-4 w-4 text-orange-400" />
                      {t("wx_live_temp_title")}
                    </h2>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-bold ${bandKey ? bandStyle : "border-white/15 bg-slate-800/70 text-slate-200"}`}>
                        <Thermometer className="h-3.5 w-3.5" />
                        {dispReal !== null && dispReal !== undefined
                          ? `${dispReal.toFixed(1)}°C • ${t("wx_apparent")} ${dispApp !== null && dispApp !== undefined ? dispApp.toFixed(1) : dispReal.toFixed(1)}°C`
                          : "—"}
                        {bandKey && <span className="opacity-80">({t(bandKey)}{isSim ? ` • ${t("wx_sim_badge")}` : ""})</span>}
                      </span>
                      <button
                        data-tip="wx_live_temp_btn"
                        onClick={() =>
                          live?.mode === "scene" && live.active_scene === "live_temperature"
                            ? callApi("set_mode", "idle")
                            : callApi("activate_scene", "live_temperature")
                        }
                        className={`studio-btn !py-1.5 ${
                          live?.mode === "scene" && live.active_scene === "live_temperature"
                            ? "!bg-gradient-to-r !from-rose-500 !to-red-600 !text-white"
                            : ""
                        }`}
                      >
                        {live?.mode === "scene" && live.active_scene === "live_temperature" && (
                          <span className="h-2 w-2 animate-pulse rounded-full bg-white" />
                        )}
                        {live?.mode === "scene" && live.active_scene === "live_temperature"
                          ? t("wx_live_temp_stop")
                          : t("wx_live_temp_btn")}
                      </button>
                      {isSim && (
                        <button
                          onClick={() => callApi("set_temp_sim", null)}
                          className="studio-btn !py-1.5 !border-emerald-400/60 !text-emerald-100"
                        >
                          {t("wx_temp_live")}
                        </button>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-col gap-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold text-slate-300">{t("wx_temp_sim")}</span>
                      <strong className={
                        (isSim ? live!.weather.sim_temp_c! : simTemp) > 30
                          ? "text-red-400"
                          : (isSim ? live!.weather.sim_temp_c! : simTemp) > 25
                            ? "text-orange-300"
                            : (isSim ? live!.weather.sim_temp_c! : simTemp) >= 14
                              ? "text-emerald-300"
                              : "text-blue-300"
                      }>
                        {isSim ? `${live!.weather.sim_temp_c!.toFixed(1)}°C` : `${simTemp.toFixed(1)}°C`}
                      </strong>
                    </div>

                    <div className="relative pt-1">
                      <div
                        className="mb-1.5 h-3 w-full rounded-full border border-white/15 shadow-inner"
                        style={{
                          background:
                            "linear-gradient(90deg, #0C34EB 0%, #124EF8 22.2%, #0E98F5 24.4%, #14D4B2 40.0%, #16D66C 42.2%, #4EE24E 57.8%, #A8E42E 60.0%, #FFB220 66.7%, #FF6A18 68.9%, #F23A18 77.8%, #DA1822 80.0%, #B00C20 100%)",
                        }}
                      />
                      <input
                        data-tip="wx_temp_sim"
                        type="range"
                        min={-5}
                        max={40}
                        step={0.5}
                        value={isSim ? live!.weather.sim_temp_c! : simTemp}
                        onChange={(e) => {
                          const v = +e.target.value;
                          setSimTemp(v);
                          callApi("set_temp_sim", v);
                        }}
                        className="w-full"
                      />
                      <div className="relative mt-2 h-8 text-[10px] font-semibold">
                        <span className="absolute left-0 text-blue-300">-5°C</span>
                        <span className="absolute -translate-x-1/2 text-blue-200" style={{ left: "22.2%" }}>5°C • {t("wx_band_ice")}</span>
                        <span className="absolute -translate-x-1/2 text-cyan-200" style={{ left: "40.0%" }}>13°C • {t("wx_band_cool")}</span>
                        <span className="absolute -translate-x-1/2 text-emerald-200" style={{ left: "57.8%" }}>21°C • {t("wx_band_mild")}</span>
                        <span
                          className="absolute -translate-x-1/2 rounded-full border border-orange-400/75 bg-orange-500/25 px-2 py-0.5 font-bold text-orange-100"
                          style={{ left: "66.7%" }}
                        >
                          &gt;25°C • {t("wx_band_warm")}
                        </span>
                        <span className="absolute -translate-x-1/2 text-red-300" style={{ left: "80.0%" }}>&gt;30°C • {t("wx_band_hot")}</span>
                        <span className="absolute right-0 text-red-300">+40°C</span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* Live RainViewer Doppler Radar Card (Classic Windy Spectrum) */}
                {(() => {
                  const isSimR = live?.weather.sim_radar_mmh !== null && live?.weather.sim_radar_mmh !== undefined;
                  const dispRain = isSimR ? live!.weather.sim_radar_mmh! : (live?.weather.rain ?? 0);
                  const sliderRain = isSimR ? live!.weather.sim_radar_mmh! : simRadar;
                  const srcLabel =
                    live?.weather.radar_source === "rainviewer" ? t("wx_radar_src_rv") : t("wx_radar_src_om");
                  const rBand =
                    dispRain <= 0.05
                      ? { key: "wx_radar_band_dry", cls: "border-slate-400/50 bg-slate-500/20 text-slate-200" }
                      : dispRain < 1.0
                        ? { key: "wx_radar_band_light", cls: "border-emerald-400/60 bg-emerald-500/20 text-emerald-100" }
                        : dispRain < 3.5
                          ? { key: "wx_radar_band_moderate", cls: "border-yellow-400/60 bg-yellow-500/20 text-yellow-100" }
                          : dispRain < 8.0
                            ? { key: "wx_radar_band_heavy", cls: "border-orange-400/60 bg-orange-500/20 text-orange-100" }
                            : dispRain <= 15.0
                              ? { key: "wx_radar_band_downpour", cls: "border-red-400/65 bg-red-500/25 text-red-100" }
                              : { key: "wx_radar_band_storm", cls: "border-fuchsia-400/70 bg-fuchsia-600/25 text-fuchsia-100" };
                  const radarActive = live?.mode === "scene" && live.active_scene === "live_radar";
                  return (
                    <div className="glass-card flex flex-col gap-4 p-5">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <h2 className="flex items-center gap-2 text-sm font-bold">
                          <CloudRain className="h-4 w-4 text-emerald-400" />
                          {t("wx_radar_title")}
                        </h2>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-bold ${rBand.cls}`}>
                            <CloudRain className="h-3.5 w-3.5" />
                            {!isSimR ? `${srcLabel} • ` : ""}
                            {dispRain.toFixed(1)} mm/h {t(rBand.key)}
                            {isSimR && <span className="opacity-80">({t("wx_sim_badge")})</span>}
                          </span>
                          <button
                            onClick={() =>
                              radarActive ? callApi("set_mode", "idle") : callApi("activate_scene", "live_radar")
                            }
                            className={`studio-btn !py-1.5 ${
                              radarActive ? "!bg-gradient-to-r !from-rose-500 !to-red-600 !text-white" : ""
                            }`}
                          >
                            {radarActive && <span className="h-2 w-2 animate-pulse rounded-full bg-white" />}
                            {radarActive ? t("wx_radar_stop") : t("wx_radar_btn")}
                          </button>
                          {isSimR && (
                            <button
                              onClick={() => callApi("set_radar_sim", null)}
                              className="studio-btn !py-1.5 !border-emerald-400/60 !text-emerald-100"
                            >
                              {t("wx_temp_live")}
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-col gap-2">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-slate-300">{t("wx_radar_sim")}</span>
                          <strong className={
                            sliderRain > 15.0
                              ? "text-fuchsia-300"
                              : sliderRain >= 8.0
                                ? "text-red-300"
                                : sliderRain >= 3.5
                                  ? "text-orange-300"
                                  : sliderRain >= 1.0
                                    ? "text-yellow-300"
                                    : sliderRain > 0.05
                                      ? "text-emerald-300"
                                      : "text-slate-300"
                          }>
                            {sliderRain.toFixed(1)} mm/h
                          </strong>
                        </div>
                        <div
                          className="mb-1 h-3 w-full rounded-full border border-white/15 shadow-inner"
                          style={{
                            background:
                              "linear-gradient(90deg, #486298 0%, #486298 2%, #0D9488 5%, #10B981 10%, #84CC16 18%, #EAB308 28%, #D97706 38%, #F97316 50%, #B91C1C 62%, #EF4444 74%, #86198F 82%, #D946EF 100%)",
                          }}
                        />
                        <input
                          type="range"
                          min={0}
                          max={20}
                          step={0.1}
                          value={sliderRain}
                          onChange={(e) => {
                            const v = +e.target.value;
                            setSimRadar(v);
                            callApi("set_radar_sim", v);
                          }}
                          className="w-full"
                        />
                        <div className="flex flex-wrap gap-2 pt-1 text-[10px] font-semibold">
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-400/40 bg-slate-500/20 px-2.5 py-0.5 text-slate-200">
                            <span className="h-2 w-2 rounded-full bg-[#486298]" />0.0 • {t("wx_radar_band_dry")}
                          </span>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-400/40 bg-emerald-500/15 px-2.5 py-0.5 text-emerald-100">
                            <span className="h-2 w-2 rounded-full bg-[#10B981]" />0.1–1.0 • {t("wx_radar_band_light")}
                          </span>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-yellow-400/40 bg-yellow-500/15 px-2.5 py-0.5 text-yellow-100">
                            <span className="h-2 w-2 rounded-full bg-[#EAB308]" />1.0–3.5 • {t("wx_radar_band_moderate")}
                          </span>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-orange-400/40 bg-orange-500/15 px-2.5 py-0.5 text-orange-100">
                            <span className="h-2 w-2 rounded-full bg-[#F97316]" />3.5–8.0 • {t("wx_radar_band_heavy")}
                          </span>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-red-400/45 bg-red-500/20 px-2.5 py-0.5 text-red-100">
                            <span className="h-2 w-2 rounded-full bg-[#EF4444]" />8.0–15.0 • {t("wx_radar_band_downpour")}
                          </span>
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-fuchsia-400/50 bg-fuchsia-600/20 px-2.5 py-0.5 text-fuchsia-100">
                            <span className="h-2 w-2 rounded-full bg-[#D946EF]" />&gt;15.0 • {t("wx_radar_band_storm")}
                          </span>
                        </div>
                      </div>
                    </div>
                  );
                })()}
              </div>
            );
          })()}

          {/* 7. TIMER E AUTOMAZIONI */}
          {tab === "timers" && (
            <div className="flex flex-col gap-2.5">
              <PresenceSenseCard
                live={live}
                lang={lang}
                enabled={presEnabled}
                phoneIp={presPhoneIp}
                phoneMac={presPhoneMac}
                idleMin={presIdleMin}
                wifiSens={presWifiSens}
                welcomeAct={presWelcomeAct}
                awayAct={presAwayAct}
                nightMotion={presNightMotion}
                roomKeyMode={presRoomKey}
                roomRadius={presRoomRadius}
                roomBaselineMs={presRoomBaseMs}
                onChange={(patch) => {
                  if (patch.enabled !== undefined) setPresEnabled(patch.enabled);
                  if (patch.phoneIp !== undefined) setPresPhoneIp(patch.phoneIp);
                  if (patch.phoneMac !== undefined) setPresPhoneMac(patch.phoneMac);
                  if (patch.idleMin !== undefined) setPresIdleMin(patch.idleMin);
                  if (patch.wifiSens !== undefined) setPresWifiSens(patch.wifiSens);
                  if (patch.welcomeAct !== undefined) setPresWelcomeAct(patch.welcomeAct);
                  if (patch.awayAct !== undefined) setPresAwayAct(patch.awayAct);
                  if (patch.nightMotion !== undefined) setPresNightMotion(patch.nightMotion);
                  if (patch.roomKeyMode !== undefined) setPresRoomKey(patch.roomKeyMode);
                  if (patch.roomRadius !== undefined) setPresRoomRadius(patch.roomRadius);
                  if (patch.roomBaselineMs !== undefined) setPresRoomBaseMs(patch.roomBaselineMs);
                }}
              />
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                <div data-tip="tm_sleep" className="glass-card flex flex-col gap-2.5 p-3.5">
                  <h2 className="text-sm font-bold">{t("tm_sleep")}</h2>
                  <p className="text-xs text-slate-300">{t("tm_sleep_desc")}</p>
                  <div className="flex flex-wrap gap-2">
                    {[15, 30, 45, 60].map((m) => (
                      <button key={m} onClick={() => callApi("start_sleep_timer", m)} className="studio-btn">{m} min</button>
                    ))}
                  </div>
                  <div className="flex gap-2">
                    <input className="studio-input w-24" type="number" min={1} max={180} value={sleepMin} onChange={(e) => setSleepMin(+e.target.value)} />
                    <button onClick={() => callApi("start_sleep_timer", sleepMin)} className="studio-btn-primary">{t("start")}</button>
                    <button onClick={() => callApi("cancel_timers")} className="studio-btn">{t("cancel")}</button>
                  </div>
                </div>

                <div data-tip="tm_dur" className="glass-card flex flex-col gap-3 p-5">
                  <h2 className="text-sm font-bold">{t("tm_dur")}</h2>
                  <label className="flex flex-col gap-1 text-xs text-slate-300">{t("tm_minutes")}<input className="studio-input" type="number" min={1} max={240} value={durMin} onChange={(e) => setDurMin(+e.target.value)} /></label>
                  <label className="flex flex-col gap-1 text-xs text-slate-300">{t("tm_action")}
                    <select className="studio-input" value={durAct} onChange={(e) => setDurAct(e.target.value)}>
                      {boot?.actions.map((a) => <option key={a.id} value={a.id}>{lang === "it" ? a.it : a.en}</option>)}
                    </select>
                  </label>
                  <div className="flex gap-2">
                    <button onClick={() => callApi("start_scene_timer", durMin, durAct)} className="studio-btn-primary">{t("start")}</button>
                    <button onClick={() => callApi("cancel_timers")} className="studio-btn">{t("cancel")}</button>
                  </div>
                </div>
              </div>

              <div className="glass-card flex flex-col gap-3 p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold">{t("sched_title")}</h2>
                  <button
                    data-tip="sched_add"
                    onClick={async () => {
                      const next = [...rules, { rule_id: Math.random().toString(16).slice(2, 10), name: "Nuova Regola", time_hhmm: "20:00", days: [0, 1, 2, 3, 4, 5, 6], action: "relax_2200", fade_minutes: 10, enabled: false }];
                      setRules(next);
                      await callApi("save_schedule_rules", next);
                    }}
                    className="studio-btn-primary !py-1.5"
                  >
                    {t("add_rule")}
                  </button>
                </div>
                <div className="flex flex-col gap-2.5">
                  {rules.map((r, i) => (
                    <div key={r.rule_id} className="glass-tile flex flex-col gap-2 p-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <ToggleSwitch
                          checked={r.enabled}
                          onChange={(checked) => { const next = [...rules]; next[i] = { ...r, enabled: checked }; setRules(next); callApi("save_schedule_rules", next); }}
                        />
                        <input className="studio-input flex-1 min-w-[140px]" value={r.name} onChange={(e) => { const next = [...rules]; next[i] = { ...r, name: e.target.value }; setRules(next); callApi("save_schedule_rules", next); }} />
                        <input className="studio-input" type="time" value={r.time_hhmm} onChange={(e) => { const next = [...rules]; next[i] = { ...r, time_hhmm: e.target.value }; setRules(next); callApi("save_schedule_rules", next); }} />
                        <select className="studio-input flex-1 min-w-[180px]" value={r.action} onChange={(e) => { const next = [...rules]; next[i] = { ...r, action: e.target.value }; setRules(next); callApi("save_schedule_rules", next); }}>
                          {boot?.schedule_actions.map((a) => <option key={a.id} value={a.id}>{lang === "it" ? a.it : a.en}</option>)}
                        </select>
                        <button onClick={() => { const next = rules.filter((_, idx) => idx !== i); setRules(next); callApi("save_schedule_rules", next); }} className="studio-btn !border-rose-400/50 !px-3 !py-1.5 text-rose-200"><Trash2 className="h-3.5 w-3.5" /></button>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {DAY_LABELS[lang].map((dl, di) => {
                          const has = r.days.includes(di);
                          return (
                            <button
                              key={dl}
                              onClick={() => {
                                const days = has ? r.days.filter((x) => x !== di) : [...r.days, di].sort();
                                const next = [...rules]; next[i] = { ...r, days }; setRules(next); callApi("save_schedule_rules", next);
                              }}
                              className={`rounded-lg border px-2.5 py-0.5 text-[11px] font-semibold ${has ? "border-blue-400 bg-blue-600/30 text-white" : "border-white/10 bg-slate-900/60 text-slate-400"}`}
                            >
                              {dl}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* 8. CALIBRAZIONE AMBIENTE */}
          {tab === "calibration" && profile && (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {/* Left Column: Fixture Cover, Room Surfaces & Photo Eyedropper */}
              <div className="flex flex-col gap-4">
                <div className="glass-card flex flex-col gap-4 p-5">
                  <h2 className="flex items-center gap-2 text-sm font-bold"><Layers className="h-4 w-4 text-amber-300" />{t("cal_cover_title")}</h2>
                  <div className="flex gap-2">
                    <select data-tip="cal_preset" className="studio-input flex-1" value={profile.preset} onChange={(e) => { const p = boot?.glass_presets[e.target.value]; patchProfile(p ? { preset: e.target.value, tint_hex: p.hex, opacity: p.opacity } : { preset: e.target.value }); }}>
                      {boot && Object.keys(boot.glass_presets).map((k) => <option key={k} value={k}>{k}</option>)}
                    </select>
                    <input data-tip="cal_tint" type="color" value={profile.tint_hex} onChange={(e) => patchProfile({ tint_hex: e.target.value, preset: "Custom" })} />
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div data-tip="cal_opacity" className="flex flex-col gap-1.5">
                      <div className="flex justify-between text-xs"><span className="text-slate-300">{t("opacity")}</span><strong>{Math.round(profile.opacity * 100)}%</strong></div>
                      <input type="range" min={0} max={100} value={Math.round(profile.opacity * 100)} onChange={(e) => patchProfile({ opacity: +e.target.value / 100 })} />
                    </div>
                    <div data-tip="cal_min_floor" className="flex flex-col gap-1.5">
                      <div className="flex justify-between text-xs"><span className="text-slate-300">{t("min_floor")}</span><strong>{minFloor}%</strong></div>
                      <input type="range" min={10} max={60} value={minFloor} onChange={(e) => { const v = +e.target.value; setMinFloor(v); callApi("set_global_bounds", maxCap, v); }} />
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-4 text-xs">
                    <ToggleSwitch
                      dataTip="cal_deep_blue"
                      checked={profile.deep_blue_comp}
                      onChange={(checked) => patchProfile({ deep_blue_comp: checked })}
                      label={t("deep_blue")}
                    />
                    <ToggleSwitch
                      dataTip="cal_cw_helper"
                      checked={profile.cool_white_helper}
                      accent="emerald"
                      onChange={(checked) => patchProfile({ cool_white_helper: checked })}
                      label={t("cw_helper")}
                    />
                  </div>

                  <h3 className="mt-1 text-xs font-bold uppercase tracking-wider text-slate-400">{t("cal_room_title")}</h3>
                  <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
                    <label data-tip="cal_ceiling" className="flex items-center gap-2"><input type="color" value={profile.ceiling_hex} onChange={(e) => patchProfile({ ceiling_hex: e.target.value })} />{t("ceiling_color")}</label>
                    <label data-tip="cal_front_wall" className="flex items-center gap-2"><input type="color" value={profile.front_wall_hex} onChange={(e) => patchProfile({ front_wall_hex: e.target.value })} />{t("front_wall")}</label>
                    <label data-tip="cal_left_wall" className="flex items-center gap-2"><input type="color" value={profile.wall_left_hex} onChange={(e) => patchProfile({ wall_left_hex: e.target.value })} />{t("left_wall")}</label>
                    <label data-tip="cal_right_wall" className="flex items-center gap-2"><input type="color" value={profile.wall_right_hex} onChange={(e) => patchProfile({ wall_right_hex: e.target.value })} />{t("right_wall")}</label>
                    <label data-tip="cal_furn_left" className="flex items-center gap-2"><input type="color" value={profile.furniture_left_hex ?? profile.furniture_hex} onChange={(e) => patchProfile({ furniture_left_hex: e.target.value })} />{t("furniture_left")}</label>
                    <label data-tip="cal_furn_right" className="flex items-center gap-2"><input type="color" value={profile.furniture_right_hex ?? profile.furniture_hex} onChange={(e) => patchProfile({ furniture_right_hex: e.target.value })} />{t("furniture_right")}</label>
                  </div>
                  <div data-tip="cal_refl_comp" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("reflection_comp")}</span><strong>{Math.round(profile.reflection_comp * 100)}%</strong></div>
                    <input type="range" min={0} max={100} value={Math.round(profile.reflection_comp * 100)} onChange={(e) => patchProfile({ reflection_comp: +e.target.value / 100 })} />
                  </div>
                </div>

                <details className="glass-card p-5">
                  <summary data-tip="cal_photo" className="cursor-pointer select-none text-xs font-bold text-slate-100">
                    {lang === "it" ? "Carica Foto Stanza Multi-Angolo (4 Slot + Lente)" : "Multi-Angle Room Photo Calibration (4 Slots + Loupe)"}
                  </summary>
                  <div className="mt-4">
                    <RoomPhotoEyedropper lang={lang} profile={profile} onApplyColor={patchProfile} />
                  </div>
                </details>
              </div>

              {/* Right Column: Compact 2D Pad, 3-Step Wizard & Collapsible Curve */}
              <div className="flex flex-col gap-4">
                <div className="glass-card flex flex-col gap-3 p-5">
                  <div className="flex items-center justify-between">
                    <h2 className="flex items-center gap-1.5 text-sm font-bold">{t("pad_title")}<Tip text={t("pad_tip")} /></h2>
                    <button
                      data-tip="cal_test_white"
                      onClick={() => callApi("set_calibration_swatch", "#FFFFFF")}
                      className="studio-btn-primary !py-1.5"
                    >
                      {t("test_white")}
                    </button>
                  </div>
                  <div
                    ref={padRef}
                    data-tip="cal_pad"
                    onPointerDown={handlePadPointer}
                    onPointerMove={(e) => e.buttons === 1 && handlePadPointer(e)}
                    className="relative h-36 w-full cursor-crosshair overflow-hidden rounded-[22px] border border-white/20 shadow-inner"
                    style={{
                      background: "linear-gradient(to bottom, rgba(59,130,246,0.55), transparent 50%, rgba(245,158,11,0.58)), linear-gradient(to right, #10B981, #F8FAFC 50%, #EC4899)",
                    }}
                  >
                    <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[10px] font-bold text-white drop-shadow">← Verde</span>
                    <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[10px] font-bold text-white drop-shadow">Magenta →</span>
                    <span className="pointer-events-none absolute left-1/2 top-2.5 -translate-x-1/2 text-[10px] font-bold text-white drop-shadow">↑ Blu</span>
                    <span className="pointer-events-none absolute bottom-2.5 left-1/2 -translate-x-1/2 text-[10px] font-bold text-white drop-shadow">↓ Giallo</span>
                    <div
                      className="pointer-events-none absolute h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-white/30 shadow-[0_0_14px_rgba(255,255,255,0.9)]"
                      style={{ left: `${puck.x * 100}%`, top: `${puck.y * 100}%` }}
                    />
                  </div>
                  <div className="flex justify-between">
                    <button data-tip="cal_exit_test" onClick={() => callApi("set_mode", "normal")} className="studio-btn">Esci Test</button>
                    <button
                      data-tip="cal_reset_curve"
                      onClick={async () => {
                        const c = await callApi("reset_a60_curve");
                        if (c) {
                          setPuck({ x: 0.5 - c.magenta_green_trim * 0.5, y: 0.5 });
                          setCurveShadow(Math.round((c.shadow_15?.[1] ?? 1.0) * 100));
                          setCurveMid(Math.round((c.midtone_50?.[1] ?? 1.0) * 100));
                          setCurveWhite(Math.round((c.bright_100?.[1] ?? 1.0) * 100));
                        }
                      }}
                      className="studio-btn"
                    >
                      {t("reset_curve")}
                    </button>
                  </div>
                </div>

                {/* 1-Click Guided 3-Step Optical Calibration Wizard */}
                <div className="glass-card flex flex-col gap-3.5 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-bold text-slate-100">{t("wizard_title")}</h2>
                    {wizStep === 0 ? (
                      <button
                        data-tip="cal_wizard"
                        onClick={() => {
                          setWizStep(1);
                          callApi("set_normal_light", 4500, 95, 0);
                        }}
                        className="studio-btn-primary !py-1.5"
                      >
                        {t("wizard_start")}
                      </button>
                    ) : (
                      <button
                        onClick={() => {
                          if (wizStep === 1) {
                            setWizStep(2);
                            callApi("set_calibration_swatch", "#0038FF");
                          } else if (wizStep === 2) {
                            setWizStep(3);
                            callApi("set_calibration_swatch", "#00D858");
                          } else {
                            setWizStep(0);
                            callApi("set_mode", "normal");
                          }
                        }}
                        className="studio-btn-primary !py-1.5"
                      >
                        {wizStep < 3 ? t("wizard_next") : t("wizard_done")}
                      </button>
                    )}
                  </div>

                  {wizStep > 0 && (
                    <div className="flex flex-col gap-3 rounded-2xl bg-white/[0.05] p-3.5">
                      <span className="text-xs font-bold text-sky-200">
                        {wizStep === 1 ? t("wizard_step1") : wizStep === 2 ? t("wizard_step2") : t("wizard_step3")}
                      </span>
                      <div className="flex flex-col gap-1.5">
                        <div className="flex justify-between text-[11px]"><span className="text-slate-300">{t("trim_yb")}</span><strong>{trimYB}%</strong></div>
                        <input
                          type="range"
                          min={-80}
                          max={80}
                          value={trimYB}
                          onChange={(e) => { const v = +e.target.value; setTrimYB(v); applyTrim(v, trimGM); }}
                        />
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <div className="flex justify-between text-[11px]"><span className="text-slate-300">{t("trim_gm")}</span><strong>{trimGM}%</strong></div>
                        <input
                          type="range"
                          min={-80}
                          max={80}
                          value={trimGM}
                          onChange={(e) => { const v = +e.target.value; setTrimGM(v); applyTrim(trimYB, v); }}
                        />
                      </div>
                    </div>
                  )}
                </div>

                {/* Collapsible WiZ A60 Spectral Curve & Gamma Sliders */}
                <details className="glass-card p-5">
                  <summary data-tip="cal_curve_section" className="cursor-pointer select-none text-xs font-bold text-slate-100">{t("curve_title")}</summary>
                  <div className="mt-3.5 flex flex-col gap-3">
                  <div data-tip="cal_curve_shadow" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("curve_shadow")}</span><strong>{curveShadow}%</strong></div>
                    <input
                      type="range"
                      min={60}
                      max={140}
                      value={curveShadow}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setCurveShadow(v);
                        const g = Number((v / 100).toFixed(2));
                        callApi("update_a60_curve", { shadow_15: [Number((g * 0.94).toFixed(2)), g, Number((g * 1.04).toFixed(2))] });
                      }}
                    />
                  </div>
                  <div data-tip="cal_curve_mid" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("curve_mid")}</span><strong>{curveMid}%</strong></div>
                    <input
                      type="range"
                      min={60}
                      max={140}
                      value={curveMid}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setCurveMid(v);
                        const g = Number((v / 100).toFixed(2));
                        callApi("update_a60_curve", { midtone_50: [Number((g * 0.95).toFixed(2)), g, Number((g * 1.02).toFixed(2))] });
                      }}
                    />
                  </div>
                  <div data-tip="cal_curve_white" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs"><span className="text-slate-300">{t("curve_white")}</span><strong>{curveWhite}%</strong></div>
                    <input
                      type="range"
                      min={60}
                      max={140}
                      value={curveWhite}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setCurveWhite(v);
                        const g = Number((v / 100).toFixed(2));
                        callApi("update_a60_curve", { bright_100: [Number((g * 0.92).toFixed(2)), g, Number((g * 0.96).toFixed(2))] });
                      }}
                    />
                  </div>
                  </div>
                </details>
              </div>
            </div>
          )}

          {/* 9. DIAGNOSTICA RETE */}
          {tab === "network" && (
            <div className="flex flex-col gap-4">
              {/* Live Network Telemetry Strip */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="glass-card p-4">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{t("tel_rate")}</div>
                  <div className="mt-1 text-lg font-extrabold tabular-nums text-sky-300">{(live?.stats.pkt_rate ?? 0).toFixed(1)} <span className="text-xs font-medium text-slate-400">pkt/s</span></div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{t("tel_skip")}</div>
                  <div className="mt-1 text-lg font-extrabold tabular-nums text-emerald-300">{(live?.stats.skip_pct ?? 0).toFixed(1)}%</div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{t("tel_rtt")}</div>
                  <div className="mt-1 text-lg font-extrabold tabular-nums text-amber-300">{live?.stats.avg_rtt_ms !== null && live?.stats.avg_rtt_ms !== undefined ? `${live.stats.avg_rtt_ms.toFixed(1)} ms` : "—"}</div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{t("tel_rssi")}</div>
                  <div className="mt-1 text-lg font-extrabold tabular-nums text-indigo-300">
                    {live?.telem.left.rssi !== null && live?.telem.left.rssi !== undefined
                      ? `${live.telem.left.rssi} / ${live?.telem.right.rssi ?? "—"} dBm`
                      : "—"}
                  </div>
                </div>
              </div>

              <div className="glass-card flex flex-col gap-4 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-bold">{t("net_ips")}</h2>
                  <span className="rounded-full border border-blue-400/40 bg-blue-500/15 px-3 py-1 text-[11px] font-semibold text-blue-100">{boot?.spec_badge}</span>
                </div>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="flex flex-col gap-1.5">
                    <span className="text-xs text-slate-300">{t("left_bulb")}</span>
                    <input data-tip="net_ip_l" className="studio-input" value={ipL} onChange={(e) => setIpL(e.target.value)} />
                    <span className="text-[11px] text-slate-400">{live?.telem.left.online ? `Online • ${live.telem.left.latency_ms}ms • ${live.telem.left.rssi}dBm • ${live.telem.left.module_name}` : "Offline"}</span>
                  </div>
                  <div className="flex flex-col gap-1.5">
                    <span className="text-xs text-slate-300">{t("right_bulb")}</span>
                    <input data-tip="net_ip_r" className="studio-input" value={ipR} onChange={(e) => setIpR(e.target.value)} />
                    <span className="text-[11px] text-slate-400">{live?.telem.right.online ? `Online • ${live.telem.right.latency_ms}ms • ${live.telem.right.rssi}dBm • ${live.telem.right.module_name}` : "Offline"}</span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button data-tip="net_save_ping" onClick={() => callApi("save_ips", ipL, ipR)} className="studio-btn-primary">{t("save_ping")}</button>
                  <button data-tip="net_swap_lr" onClick={async () => { const r = await callApi("swap_ips"); if (r) { setIpL(r.left_ip); setIpR(r.right_ip); } }} className="studio-btn"><ArrowLeftRight className="h-3.5 w-3.5" />{t("swap_lr")}</button>
                  <button data-tip="net_ping" onClick={() => callApi("ping_now")} className="studio-btn">{t("ping_now")}</button>
                </div>
              </div>

              {/* Per-Bulb Latency Sync Alignment Card */}
              <div className="glass-card flex flex-col gap-3.5 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
                    <Timer className="h-4 w-4 text-emerald-400" />
                    {lang === "it" ? "Allineamento Latenza Multi-Luce" : "Multi-Bulb Latency Sync Alignment"}
                  </h2>
                  <button
                    type="button"
                    data-tip="lat_calibrate"
                    onClick={() => callApi("calibrate_latency_now")}
                    className="studio-btn-primary !py-1.5"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${live?.latency_sync?.cal_busy ? "animate-spin" : ""}`} />
                    {live?.latency_sync?.cal_busy
                      ? lang === "it"
                        ? "Calibrazione..."
                        : "Calibrating..."
                      : lang === "it"
                        ? "Calibra Latenza Ora"
                        : "Calibrate Latency Now"}
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="glass-tile flex items-center justify-between px-3.5 py-2.5 text-xs">
                    <span className="text-slate-300">{lang === "it" ? "Ping Mediano (15 camp.)" : "Median Ping (15 samp.)"}</span>
                    <strong className="font-mono text-sky-200">
                      SX: {live?.latency_sync?.left_rtt_ms !== null && live?.latency_sync?.left_rtt_ms !== undefined ? `${live.latency_sync.left_rtt_ms.toFixed(1)}ms` : "—"} | DX: {live?.latency_sync?.right_rtt_ms !== null && live?.latency_sync?.right_rtt_ms !== undefined ? `${live.latency_sync.right_rtt_ms.toFixed(1)}ms` : "—"}
                    </strong>
                  </div>
                  <div className="glass-tile flex items-center justify-between px-3.5 py-2.5 text-xs">
                    <span className="text-slate-300">{lang === "it" ? "Anticipo Applicato" : "Active Lead Offset"}</span>
                    <strong className="font-mono text-emerald-300">
                      {(live?.latency_sync?.left_lead_ms ?? 0) > 0.4
                        ? `SX +${live!.latency_sync!.left_lead_ms.toFixed(1)}ms`
                        : (live?.latency_sync?.right_lead_ms ?? 0) > 0.4
                          ? `DX +${live!.latency_sync!.right_lead_ms.toFixed(1)}ms`
                          : lang === "it"
                            ? "Allineate (0ms)"
                            : "Aligned (0ms)"}
                    </strong>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div data-tip="lat_trim_l" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-300">{lang === "it" ? "Trim Manuale SX" : "Manual Trim L"}</span>
                      <strong className="font-mono">{latTrimL > 0 ? `+${latTrimL}ms` : `${latTrimL}ms`}</strong>
                    </div>
                    <input
                      type="range"
                      min={-50}
                      max={50}
                      step={1}
                      value={latTrimL}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setLatTrimL(v);
                        callApi("set_latency_trim", v, latTrimR);
                      }}
                    />
                  </div>
                  <div data-tip="lat_trim_r" className="flex flex-col gap-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="text-slate-300">{lang === "it" ? "Trim Manuale DX" : "Manual Trim R"}</span>
                      <strong className="font-mono">{latTrimR > 0 ? `+${latTrimR}ms` : `${latTrimR}ms`}</strong>
                    </div>
                    <input
                      type="range"
                      min={-50}
                      max={50}
                      step={1}
                      value={latTrimR}
                      onChange={(e) => {
                        const v = +e.target.value;
                        setLatTrimR(v);
                        callApi("set_latency_trim", latTrimL, v);
                      }}
                    />
                  </div>
                </div>
              </div>

              <div className="glass-card flex flex-col gap-3 p-5">
                <div className="flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-sm font-bold"><Activity className="h-4 w-4 text-blue-400" />{t("diag_title")}</h2>
                  <button data-tip="net_diag" onClick={() => callApi("run_diagnostic")} className="studio-btn-primary !py-1.5">{t("run_diag")}</button>
                </div>
                <div className="h-2.5 overflow-hidden rounded-full bg-slate-950/70 border border-white/10">
                  <div className="h-full bg-gradient-to-r from-blue-500 to-indigo-500 transition-all" style={{ width: `${live?.diag.progress ?? 0}%` }} />
                </div>
                <pre className="max-h-44 overflow-y-auto rounded-2xl border border-white/10 bg-slate-950/80 p-3 font-mono text-[11px] text-blue-100">
                  {live?.diag.logs.join("\n") || "—"}
                </pre>
              </div>

              {/* Mobile Web Remote (QR Code) & Local Webhook Automation Endpoints */}
              <div className="glass-card flex flex-col gap-4 p-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
                    <Smartphone className="h-4 w-4 text-sky-400" />
                    {t("mobile_title")}
                  </h2>
                  <button
                    type="button"
                    data-tip="lan_toggle"
                    onClick={async () => {
                      const next = !(lanInfo?.enabled ?? false);
                      await callApi("set_lan_remote", next);
                      setLanInfo((prev) => (prev ? { ...prev, enabled: next } : prev));
                      setLanDirty(true);
                    }}
                    className={`studio-btn !py-1.5 ${
                      lanInfo?.enabled ? "!bg-emerald-500/25 !text-emerald-100 ring-1 ring-emerald-400/60" : ""
                    }`}
                  >
                    {t("lan_toggle")} — {lanInfo?.enabled ? "ON" : "OFF"}
                  </button>
                </div>
                {lanDirty && (
                  <div className="rounded-xl bg-amber-500/15 px-3 py-1.5 text-[11px] font-medium text-amber-100 ring-1 ring-amber-400/35">
                    {t("lan_restart_hint")}
                  </div>
                )}

                <div className="grid grid-cols-1 gap-4 md:grid-cols-[auto_1fr] md:items-center">
                  <div className="flex flex-col items-center gap-2 rounded-2xl bg-white p-3 shadow-lg">
                    <QRCodeSVG value={lanInfo?.url ?? "http://127.0.0.1:8765"} size={116} />
                    <a
                      href={lanInfo?.url ?? "http://127.0.0.1:8765"}
                      target="_blank"
                      rel="noreferrer"
                      className="font-mono text-[11px] font-bold text-slate-900 underline"
                    >
                      {lanInfo?.url ?? "http://127.0.0.1:8765"}
                    </a>
                  </div>

                  <div className="flex flex-col gap-2">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{t("webhook_title")}</div>
                    <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                      {[
                        "/api/trigger/power/toggle",
                        "/api/trigger/mode/normal",
                        "/api/trigger/mode/screen",
                        "/api/trigger/mode/music",
                        "/api/trigger/backlight/on",
                        "/api/trigger/release",
                      ].map((ep) => {
                        const fullUrl = `${lanInfo?.url ?? "http://127.0.0.1:8765"}${ep}`;
                        return (
                          <button
                            key={ep}
                            type="button"
                            onClick={() => {
                              navigator.clipboard?.writeText(fullUrl).catch(() => undefined);
                              setCopiedHook(ep);
                              window.setTimeout(() => setCopiedHook(null), 1500);
                            }}
                            className="flex items-center justify-between gap-2 rounded-xl bg-white/[0.05] px-3 py-1.5 text-left font-mono text-[10.5px] text-slate-200 transition hover:bg-white/[0.1]"
                          >
                            <span className="truncate">{ep}</span>
                            {copiedHook === ep ? (
                              <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                            ) : (
                              <Copy className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            )}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>
              </div>

              <PresenceSenseCard
                live={live}
                lang={lang}
                enabled={presEnabled}
                phoneIp={presPhoneIp}
                phoneMac={presPhoneMac}
                idleMin={presIdleMin}
                wifiSens={presWifiSens}
                welcomeAct={presWelcomeAct}
                awayAct={presAwayAct}
                nightMotion={presNightMotion}
                roomKeyMode={presRoomKey}
                roomRadius={presRoomRadius}
                roomBaselineMs={presRoomBaseMs}
                onChange={(patch) => {
                  if (patch.enabled !== undefined) setPresEnabled(patch.enabled);
                  if (patch.phoneIp !== undefined) setPresPhoneIp(patch.phoneIp);
                  if (patch.phoneMac !== undefined) setPresPhoneMac(patch.phoneMac);
                  if (patch.idleMin !== undefined) setPresIdleMin(patch.idleMin);
                  if (patch.wifiSens !== undefined) setPresWifiSens(patch.wifiSens);
                  if (patch.welcomeAct !== undefined) setPresWelcomeAct(patch.welcomeAct);
                  if (patch.awayAct !== undefined) setPresAwayAct(patch.awayAct);
                  if (patch.nightMotion !== undefined) setPresNightMotion(patch.nightMotion);
                  if (patch.roomKeyMode !== undefined) setPresRoomKey(patch.roomKeyMode);
                  if (patch.roomRadius !== undefined) setPresRoomRadius(patch.roomRadius);
                  if (patch.roomBaselineMs !== undefined) setPresRoomBaseMs(patch.roomBaselineMs);
                }}
              />

              <div className="glass-card flex flex-col gap-3 p-3.5">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-bold">{t("disc_title")}</h2>
                  <button data-tip="net_scan" onClick={() => callApi("scan_network")} className="studio-btn-primary !py-1.5">{t("scan_net")}</button>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-white/10 text-slate-400">
                      <tr><th className="py-2">IP</th><th>MAC</th><th>Modello</th><th>FW</th><th>RSSI</th><th>Stato</th><th>Assegna</th></tr>
                    </thead>
                    <tbody>
                      {(live?.diag.discovered ?? []).map((b: any) => (
                        <tr key={b.ip} className="border-b border-white/5">
                          <td className="py-2 font-mono">{b.ip}</td>
                          <td className="font-mono">{b.mac}</td>
                          <td>{b.module_name}</td>
                          <td>{b.fw_version}</td>
                          <td>{b.rssi ?? "—"}</td>
                          <td>{b.state}</td>
                          <td className="flex gap-1.5 py-2">
                            <button data-tip="net_assign_l" onClick={() => { setIpL(b.ip); callApi("save_ips", b.ip, ipR); }} className="studio-btn !px-2.5 !py-1 text-[10px]">{t("assign_l")}</button>
                            <button data-tip="net_assign_r" onClick={() => { setIpR(b.ip); callApi("save_ips", ipL, b.ip); }} className="studio-btn !px-2.5 !py-1 text-[10px]">{t("assign_r")}</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </motion.main>
        </div>
        )}
        </div>
      </div>
    </div>
  );
}
