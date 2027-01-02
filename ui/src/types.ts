// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

export type Lang = "it" | "en";

export interface GlassProfile {
  name: string;
  preset: string;
  enabled: boolean;
  tint_hex: string;
  tint_strength: number;
  opacity: number;
  min_dimming: number;
  gamma: number;
  chroma_boost: number;
  rgb_gain: number[];
  rgb_offset: number[];
  ceiling_hex: string;
  front_wall_hex: string;
  wall_left_hex: string;
  wall_right_hex: string;
  furniture_hex: string;
  furniture_left_hex?: string;
  furniture_right_hex?: string;
  reflection_comp: number;
  deep_blue_comp: boolean;
  cool_white_helper: boolean;
  full_satin_cover: boolean;
}

export interface WizA60Curve {
  shadow_15: number[];
  midtone_50: number[];
  bright_100: number[];
  gamma_r: number;
  gamma_g: number;
  gamma_b: number;
  magenta_green_trim: number;
  white_output_mode: "hybrid_rgbw" | "native_kelvin";
}

export interface SceneItem {
  id: string;
  category: string;
  title_it: string;
  desc_it: string;
  title_en: string;
  desc_en: string;
  grad: [string, string];
}

export interface ScheduleRule {
  rule_id: string;
  name: string;
  time_hhmm: string;
  days: number[];
  action: string;
  fade_minutes: number;
  enabled: boolean;
}

export interface BootstrapData {
  config: Record<string, any>;
  profile: GlassProfile;
  curve: WizA60Curve;
  glass_presets: Record<string, { hex: string; strength: number; opacity: number }>;
  normal_presets: { id: string; kelvin: number; brightness: number; hex: string }[];
  scenes: SceneItem[];
  monitors: { index: number; label: string; width: number; height: number }[];
  webcams?: { index: number; label: string }[];
  audio_devices: string[];
  audio_palettes: Record<string, { stops: string[]; label_it: string; label_en: string }>;
  actions: { id: string; it: string; en: string }[];
  schedule_actions: { id: string; it: string; en: string }[];
  rules: ScheduleRule[];
  spec_badge: string;
}

export interface BulbTelem {
  ip: string;
  online: boolean;
  latency_ms: number | null;
  rssi: number | null;
  state: boolean | null;
  mac: string;
  module_name: string;
  fw_version: string;
}

export interface PresenceDevice {
  ip: string;
  mac: string;
  label: string;
}

export interface RssiHistoryPoint {
  t: number;
  pc: number | null;
  left: number | null;
  right: number | null;
  energy: number;
  threshold: number;
  spike: boolean;
}

export interface PresenceState {
  enabled: boolean;
  state: "disabled" | "home_active" | "media_locked" | "home_idle" | "away" | "motion_night";
  node_mode?: "3node_wifi" | "2node_ethernet";
  pc_idle_s: number;
  pc_active: boolean;
  media_locked: boolean;
  fullscreen_active: boolean;
  audio_active: boolean;
  phone_ip: string;
  phone_mac: string;
  phone_online: boolean | null;
  phone_key_state?: "unconfigured" | "in_room" | "in_house" | "away";
  phone_rtt_ms?: number | null;
  phone_miss_count?: number;
  phone_baseline_rtt_ms?: number;
  phone_last_seen_s: number | null;
  pc_wifi_signal_pct: number | null;
  pc_wifi_rssi: number | null;
  left_bulb_rssi: number | null;
  right_bulb_rssi: number | null;
  motion_left: boolean;
  motion_right: boolean;
  motion_score_left: number;
  motion_score_right: number;
  motion_energy_db?: number;
  motion_threshold_db?: number;
  motion_last_side: string;
  motion_last_age_s: number | null;
  scan_busy: boolean;
  last_event: string;
  rssi_history?: RssiHistoryPoint[];
}

export interface LiveState {
  mode: string;
  active_scene: string;
  power_on: boolean;
  released: boolean;
  demo_mode?: boolean;
  minimize_to_tray?: boolean;
  preview_raw: boolean;
  backlight_immersivo?: boolean;
  left_ip: string;
  right_ip: string;
  left_rgb: [number, number, number];
  right_rgb: [number, number, number];
  left_dim: number;
  right_dim: number;
  shade_hex: string;
  shade_opacity?: number;
  ceiling_hex?: string;
  front_wall_hex?: string;
  wall_left_hex?: string;
  wall_right_hex?: string;
  furniture_hex?: string;
  furniture_left_hex?: string;
  furniture_right_hex?: string;
  left_bands: number[];
  right_bands: number[];
  beat: boolean;
  snare: boolean;
  agc_gain: number;
  bpm?: number;
  bpm_conf?: number;
  beat_phase?: number;
  bar_beat?: number;
  song_state?: "silence" | "breakdown" | "buildup" | "drop" | "rhythm_shift" | "groove";
  drop_impact?: boolean;
  audio_silent?: boolean;
  genre_tag?: "edm" | "hiphop" | "rock" | "pop" | "lofi" | "classical" | "dialogue" | "cinema_3axis";
  kick_energy?: number;
  snare_energy?: number;
  melody_energy?: number;
  speech_confidence?: number;
  hihat_density?: number;
  sub_sustain?: number;
  harmonic_ratio?: number;
  audio_auto_genre?: boolean;
  audio_dev: string;
  audio_err: string;
  media_title?: string;
  media_artist?: string;
  media_album?: string;
  media_status?: string;
  classifier_source?: "silero_vad" | "panns" | "yamnet" | "gsmtc+yamnet" | "gsmtc" | "fallback";
  yamnet_confidence?: number;
  silero_vad_prob?: number;
  dialogue_protected?: boolean;
  axis_percussive?: number;
  axis_harmonic?: number;
  axis_subbass?: number;
  panns_confidence?: number;
  hide_media_title?: boolean;
  screen_ms: number;
  screen_backend: string;
  screen_crop_box?: [number, number, number, number];
  screen_ignore_mask?: "none" | "cinema_subs" | "gaming_hud";
  screen_mood_state?: "glide" | "snap";
  screen_regia_mode?: boolean;
  screen_video_source?: "monitor" | "webcam" | "phone_cam";
  screen_cam_crop_pct?: number;
  phone_cam_active?: boolean;
  lan_remote_enabled?: boolean;
  telem: { left: BulbTelem; right: BulbTelem };
  stats: { sent: number; skipped: number; recv: number; throttled: number; interval_ms: number; pkt_rate?: number; skip_pct?: number; avg_rtt_ms?: number | null };
  weather: {
    city: string;
    temp: number | null;
    apparent_temp: number | null;
    sim_temp_c: number | null;
    sim_radar_mmh?: number | null;
    rain: number;
    cloud: number;
    wind: number;
    is_day?: number;
    weather_code?: number;
    radar_band?: "dry" | "light" | "moderate" | "heavy" | "downpour" | "storm";
    radar_source?: "rainviewer" | "open_meteo";
    radar_west_mmh?: number | null;
    radar_east_mmh?: number | null;
    cond_key: string;
    updated: boolean;
    updated_hhmm?: string;
    refresh_minutes?: number;
    next_refresh_s?: number | null;
    error: string;
  };
  astro: { sunrise: string; sunset: string; solar_elev: number; solar_az: number; lunar_pct: number; lunar_key: string; sim_running: boolean; sim_hour: number | null };
  timer: { kind: string; text: string; target_it: string; target_en: string } | null;
  diag: { busy: boolean; progress: number; logs: string[]; scan_busy: boolean; scan_status: string; discovered: any[] };
  presence?: PresenceState;
  presence_devices?: PresenceDevice[];
  latency_sync?: {
    left_rtt_ms: number | null;
    right_rtt_ms: number | null;
    left_delay_ms: number;
    right_delay_ms: number;
    left_lead_ms: number;
    right_lead_ms: number;
    manual_left_ms: number;
    manual_right_ms: number;
    cal_busy: boolean;
  };
}
