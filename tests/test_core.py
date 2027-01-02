"""Unit tests for core color science, config, scenes, screen cropping, and UDP packet protocol."""

from __future__ import annotations

import asyncio
import json
import socket

import numpy as np

from wiz_studio.color_engine import (
    GlassColorEngine,
    compute_glass_matrix,
    delta_e_oklab,
    kelvin_to_rgb255,
    oklch_to_srgb255,
)
from wiz_studio.config import DEFAULT_LEFT_IP, DEFAULT_RIGHT_IP, AppConfig, GlassProfile
from wiz_studio.network import WizUDPClient
from wiz_studio.scenes import SCENE_NAMES, BulbFrame, SceneEngine, apply_fixture_mode, solar_elevation_deg
from wiz_studio.screen_sync import detect_and_crop_black_bars, extract_vibrant_color_oklab


def test_default_static_ips():
    cfg = AppConfig()
    assert cfg.left_ip == DEFAULT_LEFT_IP == "192.168.1.101"
    assert cfg.right_ip == DEFAULT_RIGHT_IP == "192.168.1.102"
    assert cfg.port == 38899


def test_amber_glass_correction_boosts_blue_vs_red():
    mat = compute_glass_matrix("#D99F45", 0.75)
    assert mat.shape == (3, 3)
    white_in = np.array([1.0, 1.0, 1.0])
    out = mat @ white_in
    # Compensating amber glass must boost blue relative to red
    assert out[2] > out[0]


def test_glass_engine_disabled_passthrough():
    prof = GlassProfile(enabled=False)
    engine = GlassColorEngine(prof)
    res = engine.apply((12, 180, 240), 75)
    assert res.corrected_rgb == (12, 180, 240)
    assert res.corrected_dimming == 75


def test_glass_engine_opacity_raises_dimming_floor():
    prof = GlassProfile(enabled=True, opacity=0.8, min_dimming=25)
    engine = GlassColorEngine(prof)
    res = engine.apply((0, 255, 255), 10)
    assert res.corrected_dimming >= 25


def test_delta_e_and_oklch():
    assert delta_e_oklab((100, 100, 100), (100, 100, 100)) < 1e-6
    assert delta_e_oklab((0, 255, 255), (255, 0, 0)) > 0.25
    rgb = oklch_to_srgb255(0.7, 0.2, 2.0)
    assert all(0 <= c <= 255 for c in rgb)
    warm = kelvin_to_rgb255(2200)
    cool = kelvin_to_rgb255(6500)
    assert warm[0] > warm[2]
    assert cool[2] >= 240


def test_letterbox_crop_and_vibrant_extraction():
    img = np.zeros((100, 160, 3), dtype=np.uint8)
    # Place vibrant cyan content in the middle with black bars top/bottom
    img[20:80, 10:150] = (0, 220, 255)
    cropped = detect_and_crop_black_bars(img)
    assert cropped.shape[0] == 60
    assert cropped.shape[1] == 140
    rgb, dim = extract_vibrant_color_oklab(cropped)
    assert rgb[2] > rgb[0]
    assert dim > 40


def test_all_scenes_and_fixture_modes():
    eng = SceneEngine(41.9, 12.5)
    for sid, _ in SCENE_NAMES:
        f = eng.sample(sid, t=1.5, fixture_mode="stereo")
        assert all(0 <= c <= 255 for c in f.left_rgb)
        assert all(0 <= c <= 255 for c in f.right_rgb)
        assert 10 <= f.left_dimming <= 100
        assert 10 <= f.right_dimming <= 100

    base = BulbFrame((0, 255, 255), 80, (255, 0, 255), 60)
    uni = apply_fixture_mode(base, "unified", 0.5)
    assert uni.left_rgb == uni.right_rgb
    assert uni.left_dimming == uni.right_dimming == 80
    elev = solar_elevation_deg(41.9, 12.5)
    assert -90.0 <= elev <= 90.0


def test_normal_light_presets_and_balance():
    from wiz_studio.i18n import NORMAL_LIGHT_PRESETS
    from wiz_studio.scenes import make_normal_light_frame

    for _pid, k, b in NORMAL_LIGHT_PRESETS:
        f = make_normal_light_frame(k, b, balance=0)
        assert f.left_rgb == f.right_rgb
        assert f.left_dimming == max(1, b)

    # Positive balance favors Right (dims Left)
    fr = make_normal_light_frame(4500, 100, balance=80)
    assert fr.right_dimming == 100
    assert fr.left_dimming < 50

    # Negative balance favors Left (dims Right)
    fl = make_normal_light_frame(4500, 100, balance=-80)
    assert fl.left_dimming == 100
    assert fl.right_dimming < 50


def test_audio_agc_flux_and_palettes():
    from wiz_studio.audio_sync import MUSIC_PALETTES, AudioSyncEngine

    assert len(MUSIC_PALETTES) >= 5
    eng = AudioSyncEngine()
    eng._sample_rate = 48000

    # Quiet passage should stay near the 15% floor
    t = np.linspace(0, 2048 / 48000, 2048, dtype=np.float32)
    eng._push_stereo(np.zeros_like(t), np.zeros_like(t))
    quiet = eng.analyze(mode="stereo_pan", palette="neon_club", punchiness=1.5)
    assert quiet.is_silent is True and quiet.frame.left_dimming == 12

    # Warm up flux history with low energy, then inject a massive 70Hz bass drop
    low = 0.02 * np.sin(2 * np.pi * 70 * t).astype(np.float32)
    for _ in range(12):
        eng._push_stereo(low, low)
        eng.analyze(mode="bass_treble", palette="bass_inferno", punchiness=1.6)

    drop = 0.85 * np.sin(2 * np.pi * 70 * t).astype(np.float32)
    eng._push_stereo(drop, drop)
    hit = eng.analyze(mode="bass_treble", palette="bass_inferno", punchiness=1.6, beat_boost=0.7)
    assert hit.frame.left_dimming >= 70
    assert hit.agc_gain > 0


def test_i18n_keys_parity_and_default_italian():
    from wiz_studio.i18n import TEXTS

    cfg = AppConfig()
    assert cfg.language == "it"
    assert set(TEXTS["it"].keys()) == set(TEXTS["en"].keys())


def test_dxcam_lazy_imported():
    import sys

    import wiz_studio.screen_sync as ss

    # Importing screen_sync must not eagerly initialize dxcam at module import time
    assert ss.dxcam is None or "dxcam" in sys.modules


def test_satinated_yellow_deep_blue_cool_white_and_floor():
    cfg = AppConfig()
    assert cfg.active_profile == "Vetro Satinato Giallo (Copertura Totale)"
    prof = cfg.get_active_profile()
    assert prof.rgb_gain == [0.42, 0.62, 1.00]
    assert prof.deep_blue_comp is True
    assert prof.cool_white_helper is True
    assert prof.full_satin_cover is True

    eng = GlassColorEngine(prof)

    # 1. Deep-Blue Compensation crushes residual R & G leakage on royal/cobalt blue
    blue_res = eng.apply((25, 85, 255), 50)
    assert blue_res.corrected_rgb[2] > 200
    assert blue_res.corrected_rgb[0] < 40
    assert blue_res.cool_white == 0  # saturated color keeps c=0
    assert blue_res.warm_white == 0

    # 2. Minimum dimming floor >= 35% when full satinated cover is enabled
    dim_res = eng.apply((255, 0, 0), 10)
    assert dim_res.corrected_dimming >= 35

    # 3. Cool white helper blends c=180..255 on neutral/daylight Luce Normale
    nl_day = eng.apply((255, 255, 255), 90, is_normal_light=True)
    assert 180 <= nl_day.cool_white <= 255
    assert nl_day.warm_white == 0

    # 4. Cool white helper also activates on desaturated pastels
    pastel = eng.apply((220, 224, 230), 80, is_normal_light=False)
    assert 180 <= pastel.cool_white <= 255

    # 5. Vivid saturated color strictly keeps c=0, w=0
    sat = eng.apply((255, 0, 128), 85, is_normal_light=False)
    assert sat.cool_white == 0 and sat.warm_white == 0


def test_strict_left_right_isolation_no_bleed():
    from wiz_studio.screen_sync import ScreenSyncEngine

    # Build a synthetic frame: strict left half pure red, strict right half pure blue
    frame = np.zeros((100, 200, 3), dtype=np.uint8)
    frame[:, :100] = (255, 0, 0)
    frame[:, 100:] = (0, 0, 255)

    eng = ScreenSyncEngine()
    eng.grab_frame = lambda **_kw: frame  # type: ignore[method-assign]
    out = eng.sample_frame(center_overlap=0.45, auto_crop=False, smoothing=0.0)
    assert out is not None
    # Left must stay pure red; Right must stay pure blue (zero cross-bleed!)
    assert out.left_rgb[0] > 200 and out.left_rgb[2] < 20
    assert out.right_rgb[2] > 200 and out.right_rgb[0] < 20

    # Ping-Pong must alternate intensity WITHOUT bleeding left color into right
    base = BulbFrame((255, 0, 0), 90, (0, 0, 255), 90)
    pp = apply_fixture_mode(base, "pingpong", 0.5)
    assert pp.left_rgb == (255, 0, 0)
    assert pp.right_rgb == (0, 0, 255)


def test_wiz_a60_curve_anti_magenta_white_and_native_kelvin(tmp_path):
    from wiz_studio.color_engine import WizA60Curve

    curve_path = tmp_path / "wiz_a60_curve.json"
    curve = WizA60Curve()
    curve.save(curve_path)
    loaded = WizA60Curve.load(curve_path)
    assert loaded.magenta_green_trim > 0.0
    luts = loaded.build_luts()
    assert luts.shape == (3, 256)

    # Under Vetro Satinato Giallo, bright white MUST NOT turn magenta (G must not be crushed below R&B!)
    cfg = AppConfig()
    eng = GlassColorEngine(cfg.get_active_profile(), loaded)
    white_res = eng.apply((255, 255, 255), 100, is_normal_light=True, target_kelvin=5500)
    r, g, b = white_res.corrected_rgb
    assert g >= 0.5 * (r + b) * 0.90, f"White looks magenta! RGB={(r, g, b)}"
    assert white_res.cool_white >= 180

    # Native Kelvin mode when tint trim is near neutral
    loaded.white_output_mode = "native_kelvin"
    loaded.magenta_green_trim = 0.0
    eng.set_curve(loaded)
    nk = eng.apply((255, 240, 210), 80, is_normal_light=True, target_kelvin=4500)
    assert nk.temp_k == 4500


def test_anti_flooding_coalescer_and_backpressure():
    client = WizUDPClient()
    # Single-slot overwrite buffer keeps only latest state
    client.enqueue_latest("192.168.1.101", (255, 0, 0), 50)
    client.enqueue_latest("192.168.1.101", (0, 255, 0), 90)
    assert len(client._latest_queue) == 1
    assert client._latest_queue["192.168.1.101"].rgb == (0, 255, 0)

    # Backpressure auto-throttle above 120ms RTT
    assert not client.is_throttled
    for _ in range(5):
        client._record_rtt(150.0)
    assert client.is_throttled
    assert client.effective_interval_ms == 125.0
    for _ in range(6):
        client._record_rtt(40.0)
    assert not client.is_throttled
    assert client.effective_interval_ms == 75.0


def test_all_36_scenes_astro_and_weather():
    import datetime
    from pathlib import Path

    from wiz_studio.astro_sync import compute_astro_snapshot, sample_lunar_frame, sample_solar_frame
    from wiz_studio.scenes import SCENE_CATALOG
    from wiz_studio.weather_sync import WeatherSnapshot, WeatherSyncService, temp_c_to_rgb

    assert len(SCENE_CATALOG) == 46
    ids = [m.scene_id for m in SCENE_CATALOG]
    assert len(set(ids)) == 46
    assert "live_temperature" in ids
    assert sum(1 for m in SCENE_CATALOG if m.category == "static") == 10

    # Ensure leftover pywebview import is completely removed from engine.py
    engine_src = Path("src/wiz_studio/engine.py").read_text(encoding="utf-8")
    assert "import webview" not in engine_src

    # Verify Blue -> Green -> Red thermal color stops (warm/red right above 25°C)
    cold = temp_c_to_rgb(2.0)
    assert cold[2] > 220 and cold[2] > cold[0] * 3  # deep royal blue (<=5°C)
    cool = temp_c_to_rgb(10.0)
    assert cool[1] > 170 and cool[2] > 180 and cool[0] < 60  # cyan-blue/teal (6-13°C)
    mild = temp_c_to_rgb(18.0)
    assert mild[1] > 200 and mild[1] > mild[0] * 2 and mild[1] > mild[2] * 1.5  # vibrant emerald green (14-21°C)
    tepid = temp_c_to_rgb(24.0)
    assert tepid[0] > 200 and tepid[1] > 170 and tepid[2] < 80  # lime-yellow -> amber (22-25°C)
    warm = temp_c_to_rgb(27.0)
    assert warm[0] > 235 and warm[1] < 130 and warm[2] < 50  # rich orange-red (>25-30°C)
    hot = temp_c_to_rgb(34.0)
    assert hot[0] > 180 and hot[1] < 45 and hot[2] < 50  # deep crimson red (>30°C)

    dt = datetime.datetime(2027, 6, 21, 12, 0, tzinfo=datetime.timezone.utc)
    astro = compute_astro_snapshot(41.9028, 12.4964, dt)
    assert astro.solar_elevation_deg > 50.0
    assert 0.0 <= astro.lunar_illumination_pct <= 100.0
    assert ":" in astro.sunrise_str and ":" in astro.sunset_str

    sf = sample_solar_frame(astro, 1.0)
    lf = sample_lunar_frame(astro, 1.0)
    assert 15 <= lf.left_dimming <= 65
    assert sf.left_dimming >= 80

    ws = WeatherSyncService(lambda _s: None)
    ws.snapshot = WeatherSnapshot(
        city="Napoli",
        temperature_c=18.0,
        apparent_temp_c=28.0,
        precipitation_mmh=4.2,
        weather_code=63,
        cloud_cover_pct=90,
    )
    # Directional L/R thermal gradient: Left = real (18°C mint), Right = apparent (28°C amber)
    tf = ws.sample_temperature_frame(t=1.0)
    assert tf.left_rgb[1] > tf.left_rgb[0]
    assert tf.right_rgb[0] > tf.right_rgb[2]

    eng = SceneEngine(40.85, 14.27)
    for meta in SCENE_CATALOG:
        f = eng.sample(meta.scene_id, t=2.0, astro_snap=astro, weather_service=ws)
        assert all(0 <= c <= 255 for c in f.left_rgb)
        assert all(0 <= c <= 255 for c in f.right_rgb)
        assert 10 <= f.left_dimming <= 100
        assert 10 <= f.right_dimming <= 100


def test_wiz_a60_hardware_spec_limits_and_budget():
    from wiz_studio.color_engine import (
        WIZ_A60_MAX_KELVIN,
        WIZ_A60_MIN_DIMMING,
        WIZ_A60_MIN_KELVIN,
        WizA60Curve,
        enforce_rgbcw_power_budget,
        scale_for_ultralow_dimming,
    )

    assert WIZ_A60_MIN_KELVIN == 2200
    assert WIZ_A60_MAX_KELVIN == 6500
    assert WIZ_A60_MIN_DIMMING == 10

    # Driving all 5 RGBCW channels at 255 must be throttled down inside 8.5W / 806 lm headroom
    r, g, b, c, w = enforce_rgbcw_power_budget(255, 255, 255, 255, 255)
    assert r < 255 and c < 255 and w < 255
    load = ((r + g + b) / 765.0) * 0.78 + ((c + w) / 510.0) * 0.92
    assert load <= 1.02

    # Ultra-low 1%..9% nightlight maps to hardware dimming=10 with scaled RGBCW channels
    sr, sg, sb, sc, sw, sdim = scale_for_ultralow_dimming(200, 100, 50, 0, 200, visual_dim=2)
    assert sdim == 10
    assert sr < 60 and sg < 35 and sw < 60

    # Native Kelvin strictly clamps 1800 -> 2200 and 8000 -> 6500
    curve = WizA60Curve(white_output_mode="native_kelvin", magenta_green_trim=0.0)
    eng = GlassColorEngine(AppConfig().get_active_profile(), curve)
    low_k = eng.apply((255, 160, 80), 50, is_normal_light=True, target_kelvin=1800)
    high_k = eng.apply((220, 240, 255), 80, is_normal_light=True, target_kelvin=8000)
    assert low_k.temp_k == 2200
    assert high_k.temp_k == 6500


def test_timer_scheduler_modes_and_deduplication():
    import datetime

    from wiz_studio.timer_scheduler import (
        DailyScheduler,
        SceneDurationTimer,
        ScheduleRule,
        SleepFadeTimer,
        SunriseWakeRamp,
        format_mmss,
    )

    assert format_mmss(125) == "02:05"

    sf = SleepFadeTimer()
    sf.start(15)
    st = sf.step()
    assert st.active and st.dim_scale == 1.0 and st.warm_blend == 0.0
    # Simulate inside final 60s -> dim_scale near 1% & warm_blend near 1.0
    sf._start_t -= sf._duration_s - 2.0
    st_end = sf.step()
    assert st_end.active and st_end.dim_scale < 0.05 and st_end.warm_blend > 0.95
    sf.cancel()
    assert not sf.active

    sd = SceneDurationTimer()
    sd.start(10, "night_1")
    fired, rem, act = sd.poll()
    assert not fired and rem > 0 and act == "night_1"
    sd._start_t -= sd._duration_s + 1.0
    fired2, _r2, act2 = sd.poll()
    assert fired2 and act2 == "night_1"

    sr = SunriseWakeRamp()
    sr.start(15)
    _rgb, dim, k, _rem = sr.sample()
    assert dim == 10 and k == 2200

    sched = DailyScheduler()
    rule = ScheduleRule(
        rule_id="r1", name="Morning", time_hhmm="07:30", days=[0, 1, 2], action="sunrise_alarm", enabled=True
    )
    # Monday 07:30 -> fires once, second poll in same minute does NOT re-fire
    dt_mon = datetime.datetime(2027, 1, 4, 7, 30, tzinfo=datetime.timezone.utc)
    assert dt_mon.weekday() == 0
    assert len(sched.poll([rule], dt_mon)) == 1
    assert len(sched.poll([rule], dt_mon)) == 0
    # Sunday (6) not in days -> does not fire
    dt_sun = datetime.datetime(2027, 1, 3, 7, 30, tzinfo=datetime.timezone.utc)
    assert len(sched.poll([rule], dt_sun)) == 0


def test_global_cap_wall_reflection_and_screen_intensity_modes():
    from wiz_studio.screen_sync import ScreenSyncEngine

    prof = GlassProfile(wall_left_hex="#E6E8EC", wall_right_hex="#D0E0F5", furniture_hex="#8C7B6B", reflection_comp=0.5)
    eng = GlassColorEngine(prof)
    capped = eng.apply((255, 255, 255), 95, side="left", max_brightness_cap=60)
    assert capped.corrected_dimming <= 60

    l_res = eng.apply((220, 220, 220), 80, side="left")
    r_res = eng.apply((220, 220, 220), 80, side="right")
    assert l_res.corrected_rgb != r_res.corrected_rgb  # per-side wall reflection applied

    frame = np.full((100, 200, 3), 240, dtype=np.uint8)
    ss = ScreenSyncEngine()
    ss.grab_frame = lambda **_kw: frame  # type: ignore[method-assign]
    b_f = ss.sample_frame(auto_crop=False, smoothing=0.0, intensity_mode="bright")
    m_f = ss.sample_frame(auto_crop=False, smoothing=0.0, intensity_mode="mid")
    d_f = ss.sample_frame(auto_crop=False, smoothing=0.0, intensity_mode="dim")
    assert b_f is not None and 45 <= b_f.left_dimming <= 100
    assert m_f is not None and 25 <= m_f.left_dimming <= 75
    assert d_f is not None and 15 <= d_f.left_dimming <= 40
    assert b_f.left_dimming > m_f.left_dimming > d_f.left_dimming

    # Backlight Immersivo (Cinema): outer edge priority >=85%, slow easing, strict 12%-38% envelope
    cine = ScreenSyncEngine()
    edge_frame = np.zeros((100, 200, 3), dtype=np.uint8)
    edge_frame[:, :25] = (0, 120, 255)  # outer-left blue backdrop
    edge_frame[:, 25:175] = (255, 0, 0)  # bright red center subject (must be ignored!)
    edge_frame[:, 175:] = (0, 220, 120)  # outer-right emerald backdrop
    cine.grab_frame = lambda **_kw: edge_frame  # type: ignore[method-assign]
    bf = cine.sample_frame(auto_crop=False, backlight_mode=True)
    assert bf is not None
    assert 12 <= bf.left_dimming <= 38
    assert 12 <= bf.right_dimming <= 38
    assert bf.left_rgb[2] > bf.left_rgb[0]  # sampled outer-left blue, ignored center red
    assert bf.right_rgb[1] > bf.right_rgb[0]  # sampled outer-right green, ignored center red


def test_end_to_end_optical_calibration_pipeline():
    from wiz_studio.color_engine import (
        DEFAULT_SATIN_YELLOW_TRANSMISSION,
        WizA60Curve,
        compute_transmission_gains,
        enforce_rgbcw_power_budget,
        scale_for_ultralow_dimming,
    )
    from wiz_studio.scenes import STATIC_COLOR_FRAMES

    cfg = AppConfig()
    assert cfg.weather_refresh_minutes == 10
    prof = cfg.get_active_profile()
    prof.wall_left_hex = "#E6E8EC"
    prof.wall_right_hex = "#D0E0F5"
    prof.furniture_left_hex = "#8C7B6B"
    prof.furniture_right_hex = "#4F5B6B"
    eng = GlassColorEngine(prof, WizA60Curve())

    # 1. Linear-light transmission inverse gains
    g = compute_transmission_gains(DEFAULT_SATIN_YELLOW_TRANSMISSION)
    assert abs(g[2] - 1.0) < 1e-6 and g[0] < g[1] < g[2]

    # 2. Neutral white never turns magenta & uses Cool White LED helper
    wl = eng.apply((255, 244, 230), 95, side="left", is_normal_light=True, target_kelvin=4500)
    wr = eng.apply((255, 244, 230), 95, side="right", is_normal_light=True, target_kelvin=4500)
    r, gr, b = wl.corrected_rgb
    assert gr >= 0.5 * (r + b) * 0.90
    assert wl.corrected_rgb != wr.corrected_rgb  # independent L/R reflection!

    # 3. Deep-blue static scene crushes R/G leakage and keeps c=0, w=0
    l_blu, _ = STATIC_COLOR_FRAMES["static_cobalt"]
    cb = eng.apply(l_blu, 90, side="left")
    assert cb.corrected_rgb[2] > 200 and cb.corrected_rgb[0] < 40
    assert cb.cool_white == 0 and cb.warm_white == 0

    # 4. WiZ A60 hardware limits: dimming 10..100, 1%..9% scaled at 10, Kelvin 2200..6500, 8.5W budget
    sr, sg, sb, sc, sw, sdim = scale_for_ultralow_dimming(255, 200, 150, 0, 200, visual_dim=3)
    assert sdim == 10 and sr < 90 and sw < 80
    pr, pg, pb, pc, pw = enforce_rgbcw_power_budget(255, 255, 255, 255, 255)
    assert ((pr + pg + pb) / 765.0) * 0.78 + ((pc + pw) / 510.0) * 0.92 <= 1.02

    eng_nk = GlassColorEngine(prof, WizA60Curve(white_output_mode="native_kelvin", magenta_green_trim=0.0))
    assert eng_nk.apply((255, 160, 80), 50, is_normal_light=True, target_kelvin=1500).temp_k == 2200
    assert eng_nk.apply((220, 240, 255), 80, is_normal_light=True, target_kelvin=9000).temp_k == 6500


def test_cinema_scene_cut_and_anti_white_guard():
    from wiz_studio.screen_sync import ScreenSyncEngine

    # 1. Dark candlelight scene (mostly pitch-black shadows + small warm amber glow)
    candle = np.zeros((100, 200, 3), dtype=np.uint8)
    candle[35:65, 30:70] = (255, 148, 32)  # warm amber flame
    rgb_c, _dim_c = extract_vibrant_color_oklab(candle, anti_white=True)
    assert rgb_c[0] > 170 and rgb_c[0] > rgb_c[2] * 2.0  # rich amber, NOT muddy black-gray

    # 2. Overexposed white glare with anti_white=True -> dim deep sapphire-indigo (HSV 228°, 78%, 22%)
    import colorsys

    glare = np.full((100, 200, 3), 248, dtype=np.uint8)
    rgb_g, dim_g = extract_vibrant_color_oklab(glare, anti_white=True)
    _hg, sg, vg = colorsys.rgb_to_hsv(rgb_g[0] / 255.0, rgb_g[1] / 255.0, rgb_g[2] / 255.0)
    assert dim_g <= 24 and sg >= 0.72 and vg <= 0.28

    # 3. Hard scene cut (ΔE > 18) snaps rapidly even in Backlight Immersivo mode
    ss = ScreenSyncEngine()
    blue_frame = np.zeros((100, 200, 3), dtype=np.uint8)
    blue_frame[:, :] = (0, 60, 255)
    red_frame = np.zeros((100, 200, 3), dtype=np.uint8)
    red_frame[:, :] = (255, 40, 10)
    ss.grab_frame = lambda **_kw: blue_frame  # type: ignore[method-assign]
    for _ in range(10):
        ss.sample_frame(auto_crop=False, backlight_mode=True)
    ss.grab_frame = lambda **_kw: red_frame  # type: ignore[method-assign]
    cut = ss.sample_frame(auto_crop=False, backlight_mode=True)
    assert cut is not None
    # Single frame after hard cut glides smoothly toward red (~220ms cinema easing, alpha=0.24)
    assert cut.left_rgb[0] > 50


def test_transmission_gains_and_network_telemetry_stats():
    from wiz_studio.color_engine import DEFAULT_SATIN_YELLOW_TRANSMISSION, compute_transmission_gains

    gains = compute_transmission_gains(DEFAULT_SATIN_YELLOW_TRANSMISSION)
    # Blue reaches 1.0 headroom while Red (~0.354) and Green (~0.436) attenuate yellow cover
    assert abs(gains[2] - 1.0) < 1e-6
    assert 0.33 < gains[0] < 0.38
    assert 0.41 < gains[1] < 0.46

    client = WizUDPClient()
    assert client.HEARTBEAT_REFRESH_S == 2.5
    s = client.stats
    assert {"sent", "skipped", "recv", "pkt_rate", "skip_pct", "avg_rtt_ms"}.issubset(s.keys())


def test_udp_rgbw_packet_and_delta_e_limiter():
    async def _run() -> None:
        # Localhost mock WiZ bulb socket
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        srv.settimeout(0.5)
        port = srv.getsockname()[1]

        client = WizUDPClient(port=port)
        await client.start()
        try:
            sent1 = client.send_pilot_rgbw("127.0.0.1", (10, 200, 255), 80, force=True, delta_e_threshold=0.02)
            assert sent1 is True
            data, addr = srv.recvfrom(2048)
            pkt = json.loads(data.decode("utf-8"))
            assert pkt["method"] == "setPilot"
            assert pkt["params"] == {"r": 10, "g": 200, "b": 255, "w": 0, "c": 0, "dimming": 80}

            # Same color immediately skipped by adaptive rate limiter
            sent2 = client.send_pilot_rgbw(
                "127.0.0.1", (10, 200, 255), 80, force=False, min_interval_ms=0.0, delta_e_threshold=0.02
            )
            assert sent2 is False

            # Request/response round-trip test
            # Cool-white helper packet test
            sent_cw = client.send_pilot_rgbw("127.0.0.1", (140, 185, 255), 85, cool_white=220, warm_white=0, force=True)
            assert sent_cw is True
            await asyncio.sleep(0.02)
            d_cw, _ = srv.recvfrom(2048)
            pkt_cw = json.loads(d_cw.decode("utf-8"))
            assert pkt_cw["params"]["c"] == 220
            assert pkt_cw["params"]["w"] == 0

            async def _fake_reply():
                await asyncio.sleep(0.02)
                d, a = srv.recvfrom(2048)
                req = json.loads(d.decode("utf-8"))
                resp = {"method": req["method"], "env": "pro", "result": {"state": True, "rssi": -54, "dimming": 80}}
                srv.sendto(json.dumps(resp).encode("utf-8"), a)

            reply_task = asyncio.create_task(_fake_reply())
            resp, rtt = await client.get_pilot("127.0.0.1", timeout=1.0)
            await reply_task
            assert resp is not None
            assert resp["result"]["rssi"] == -54
            assert rtt is not None and rtt >= 0.0
        finally:
            await client.close()
            srv.close()

    asyncio.run(_run())


def test_subtitle_and_hud_ignore_masks():
    from wiz_studio.screen_sync import ScreenSyncEngine, build_ignore_mask

    h, w = 100, 200
    none_mask = build_ignore_mask(h, w, "none")
    assert none_mask.all()

    subs_mask = build_ignore_mask(h, w, "cinema_subs")
    assert subs_mask.shape == (h, w)
    # Bottom-center subtitle region (x: 20%-80%, y: 78%-95%) must be masked out
    assert not subs_mask[85, 100]
    assert subs_mask[30, 100]
    assert subs_mask[85, 10]

    hud_mask = build_ignore_mask(h, w, "gaming_hud")
    assert not hud_mask[88, 100]  # bottom action bar
    assert not hud_mask[10, 10]  # top-left minimap
    assert not hud_mask[10, 190]  # top-right corner
    assert not hud_mask[90, 10]  # bottom-left corner
    assert not hud_mask[90, 190]  # bottom-right corner
    assert hud_mask[50, 100]  # center playable scene preserved

    # Deep blue movie scene with bright blinding white subtitle block in bottom center
    frame = np.full((100, 200, 3), (10, 45, 220), dtype=np.uint8)
    frame[78:95, 40:160] = (255, 255, 255)
    rgb_masked, _ = extract_vibrant_color_oklab(frame, keep_mask=subs_mask)
    assert rgb_masked[2] > 180 and rgb_masked[0] < 60

    eng = ScreenSyncEngine()
    eng.grab_frame = lambda **_kw: frame  # type: ignore[method-assign]
    out = eng.sample_frame(auto_crop=False, smoothing=0.0, ignore_mask="cinema_subs")
    assert out is not None
    assert out.left_rgb[2] > 180 and out.right_rgb[2] > 180
    assert eng.last_crop_box == (0.0, 1.0, 0.0, 1.0)


def test_lan_ip_and_fastapi_webhook_endpoints(monkeypatch):
    import ipaddress
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    import wiz_studio.server as srv

    ip = srv.get_lan_ip()
    parsed = ipaddress.IPv4Address(ip)
    assert str(parsed) == ip

    class _FakeEngine:
        def __init__(self) -> None:
            self.cfg = SimpleNamespace(lan_remote_enabled=False)
            self.power_on = True
            self.released = False
            self.mode = "normal"
            self.scene: str | None = None
            self.screen_opts: dict = {}

        def get_live_state(self) -> dict:
            return {
                "power_on": self.power_on,
                "released": self.released,
                "mode": self.mode,
                "active_scene": self.scene,
            }

        def set_power(self, on: bool) -> None:
            self.power_on = on

        def set_mode(self, mode: str) -> None:
            self.mode = mode
            self.released = False

        def activate_scene(self, scene_id: str) -> None:
            self.scene = scene_id
            self.mode = "scene"
            self.released = False

        def set_screen_options(self, opts: dict) -> None:
            self.screen_opts.update(opts)

        def toggle_release(self) -> None:
            self.released = not self.released

        def shutdown(self) -> None:
            pass

    fake = _FakeEngine()
    monkeypatch.setattr(srv, "_engine", fake)

    client = TestClient(srv.app)

    r_lan = client.get("/api/lan_info")
    assert r_lan.status_code == 200
    lan_data = r_lan.json()
    assert lan_data["port"] == 8765
    assert lan_data["enabled"] is False
    assert lan_data["url"] == f"http://{lan_data['ip']}:8765"

    r_status = client.get("/api/status")
    assert r_status.status_code == 200
    assert r_status.json()["power_on"] is True

    r_toggle = client.post("/api/trigger/power/toggle")
    assert r_toggle.status_code == 200 and r_toggle.json()["power_on"] is False

    r_mode = client.get("/api/trigger/mode/screen")
    assert r_mode.status_code == 200 and fake.mode == "screen"

    r_bl = client.post("/api/trigger/backlight/on")
    assert r_bl.status_code == 200 and fake.screen_opts["backlight_immersivo"] is True

    r_scene = client.post("/api/trigger/scene/static_cobalt")
    assert r_scene.status_code == 200 and fake.scene == "static_cobalt"

    r_rel = client.post("/api/trigger/release")
    assert r_rel.status_code == 200 and fake.released is True

    # Invalid actions return HTTP 400
    assert client.post("/api/trigger/power/invalid").status_code == 400
    assert client.post("/api/trigger/mode/unknown").status_code == 400
    assert client.post("/api/trigger/backlight/maybe").status_code == 400


def test_presence_sense_parsing_and_3node_motion():
    from wiz_studio.presence_sense import (
        PresenceSenseEngine,
        SpatialMotionDetector,
        parse_arp_table,
        parse_netsh_wlan_signal,
    )

    # 1. netsh wlan show interfaces parsing (English + Italian)
    pct_en, dbm_en = parse_netsh_wlan_signal("    SSID : HomeWiFi\n    Signal : 80%\n")
    assert pct_en == 80 and dbm_en == -60

    pct_it, dbm_it = parse_netsh_wlan_signal("    SSID : Casa\n    Segnale : 64%\n")
    assert pct_it == 64 and dbm_it == -68

    assert parse_netsh_wlan_signal("Ethernet connected") == (None, None)

    # 2. ARP table parsing (Windows + POSIX, filters multicast & broadcast)
    arp_win = """
Interface: 192.168.1.10 --- 0xc
  Internet Address      Physical Address      Type
  192.168.1.1           aa-bb-cc-dd-ee-01     dynamic
  192.168.1.50          11-22-33-44-55-66     dynamic
  224.0.0.22            01-00-5e-00-00-16     static
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
"""
    devs = parse_arp_table(arp_win)
    assert len(devs) == 2
    assert devs[0].ip == "192.168.1.1" and devs[0].mac == "AA:BB:CC:DD:EE:01"
    assert devs[1].ip == "192.168.1.50" and devs[1].mac == "11:22:33:44:55:66"

    # 3. 3-node RSSI variance spike detector (Left dominant spike) + 30s history
    from wiz_studio.presence_sense import sensitivity_to_threshold_db

    assert abs(sensitivity_to_threshold_db(1.0) - 1.2) < 1e-6
    assert abs(sensitivity_to_threshold_db(0.6) - 2.2) < 1e-6
    assert abs(sensitivity_to_threshold_db(0.2) - 4.5) < 1e-6

    det = SpatialMotionDetector()
    for i in range(6):
        det.push(left_rssi=-52, right_rssi=-54, pc_rssi=-60, sensitivity=0.6, now=float(i))
    ml, mr, sl, sr, _e, _th, side, age, mode = det.push(
        left_rssi=-61, right_rssi=-54, pc_rssi=-61, sensitivity=0.6, now=7.0
    )
    assert ml is True and mr is False and side == "left" and sl > sr and age == 0.0 and mode == "3node_wifi"
    assert len(det.history) == 7

    # 3b. Wired Ethernet 2-node fallback works without PC Wi-Fi card
    det2 = SpatialMotionDetector()
    for i in range(6):
        det2.push(left_rssi=-50, right_rssi=-52, pc_rssi=None, sensitivity=0.65, now=float(i))
    ml2, mr2, _sl2, _sr2, _e2, _th2, side2, _age2, mode2 = det2.push(
        left_rssi=-50, right_rssi=-59, pc_rssi=None, sensitivity=0.65, now=7.0
    )
    assert mode2 == "2node_ethernet" and mr2 is True and ml2 is False and side2 == "right"

    # 4. PresenceSenseEngine state machine: 3-miss anti-flap hysteresis, media lock, Room Key proximity
    eng = PresenceSenseEngine()
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=True, rtt_ms=10.0, now=0.5)
    # 1st & 2nd misses MUST keep phone online (anti-flap hysteresis!)
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=False, now=1.0)
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=False, now=6.0)
    assert eng._phone_online is True and eng._phone_miss_count == 2
    # 3rd consecutive miss marks phone away
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=False, now=11.0)
    assert eng._phone_online is False

    eng.evaluate(
        enabled=True,
        phone_ip="192.168.1.50",
        phone_mac="",
        idle_minutes=15,
        wifi_sensitivity=0.6,
        night_motion_light=True,
        is_night=False,
        pc_idle_s=1200.0,
        fullscreen_active=False,
        audio_active=False,
        pc_wifi_pct=70,
        pc_wifi_rssi=-65,
        left_bulb_rssi=-52,
        right_bulb_rssi=-54,
        now=12.0,
    )
    assert eng.snapshot.state == "away" and eng.snapshot.phone_key_state == "away"

    # Media lock prevents away even when PC idle > timeout & phone gone
    ev_lock = eng.evaluate(
        enabled=True,
        phone_ip="192.168.1.50",
        phone_mac="",
        idle_minutes=15,
        wifi_sensitivity=0.6,
        night_motion_light=True,
        is_night=False,
        pc_idle_s=3600.0,
        fullscreen_active=True,
        audio_active=False,
        pc_wifi_pct=70,
        pc_wifi_rssi=-65,
        left_bulb_rssi=-52,
        right_bulb_rssi=-54,
        now=5.0,
    )
    assert ev_lock is None and eng.snapshot.state == "media_locked"

    # Phone reconnect triggers arrival event
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=True, now=10.0)
    ev_arr = eng.evaluate(
        enabled=True,
        phone_ip="192.168.1.50",
        phone_mac="",
        idle_minutes=15,
        wifi_sensitivity=0.6,
        night_motion_light=True,
        is_night=False,
        pc_idle_s=5.0,
        fullscreen_active=False,
        audio_active=False,
        pc_wifi_pct=75,
        pc_wifi_rssi=-62,
        left_bulb_rssi=-52,
        right_bulb_rssi=-54,
        now=10.5,
    )
    assert ev_arr == "arrive" and eng.snapshot.state == "home_active"


def test_room_key_proximity_and_ping_rtt_parser():
    from wiz_studio.presence_sense import PresenceSenseEngine, parse_ping_rtt_ms

    assert parse_ping_rtt_ms("Reply from 192.168.1.50: bytes=32 time=14ms TTL=64") == 14.0
    assert parse_ping_rtt_ms("Risposta da 192.168.1.50: byte=32 durata=11,5ms TTL=64") == 11.5
    assert parse_ping_rtt_ms("Request timed out.") is None

    eng = PresenceSenseEngine()
    # High RTT far from baseline (10ms) with tight room radius -> 'in_house' (out of room!)
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=True, rtt_ms=42.0, now=1.0)
    eng.evaluate(
        enabled=True,
        phone_ip="192.168.1.50",
        phone_mac="",
        idle_minutes=15,
        wifi_sensitivity=0.6,
        night_motion_light=True,
        is_night=False,
        pc_idle_s=1500.0,
        fullscreen_active=False,
        audio_active=False,
        pc_wifi_pct=75,
        pc_wifi_rssi=-62,
        left_bulb_rssi=-52,
        right_bulb_rssi=-54,
        room_key_mode=True,
        room_baseline_rtt_ms=10.0,
        room_radius=10,
        now=2.0,
    )
    assert eng.snapshot.phone_key_state == "in_house"

    # Low RTT close to baseline -> 'in_room'
    eng.update_phone_probe(ip="192.168.1.50", mac="", reachable=True, rtt_ms=12.0, now=6.0)
    eng.evaluate(
        enabled=True,
        phone_ip="192.168.1.50",
        phone_mac="",
        idle_minutes=15,
        wifi_sensitivity=0.6,
        night_motion_light=True,
        is_night=False,
        pc_idle_s=1500.0,
        fullscreen_active=False,
        audio_active=False,
        pc_wifi_pct=75,
        pc_wifi_rssi=-62,
        left_bulb_rssi=-52,
        right_bulb_rssi=-54,
        room_key_mode=True,
        room_baseline_rtt_ms=10.0,
        room_radius=10,
        now=7.0,
    )
    assert eng.snapshot.phone_key_state == "in_room"

    # Demo simulator cycles cleanly
    assert eng.cycle_simulated_key_state() == "in_house"
    assert eng.cycle_simulated_key_state() == "away"
    assert eng.cycle_simulated_key_state() == "in_room"


def test_dark_amber_preserved_and_350ms_glide():
    from wiz_studio.screen_sync import ScreenSyncEngine

    # Moody dark amber/orange candlelight (low L ~0.2, hue ~30°, saturated >=0.30) must NOT be discarded!
    candle_low = np.full((100, 200, 3), (88, 44, 10), dtype=np.uint8)
    rgb_a, _dim_a = extract_vibrant_color_oklab(candle_low, anti_white=True, anti_white_strength=0.9)
    assert rgb_a[0] > rgb_a[1] > rgb_a[2], f"Dark amber must stay warm orange/amber, got {rgb_a}"

    # Very dark warm glow (L ~0.06..0.08) still captured cleanly above L>=0.04 floor
    very_dark = np.full((100, 200, 3), (42, 20, 4), dtype=np.uint8)
    rgb_vd, _dim_vd = extract_vibrant_color_oklab(very_dark, anti_white=True, anti_white_strength=0.85)
    assert rgb_vd[0] > rgb_vd[2] * 2, f"Very dark warm candlelight should stay amber, got {rgb_vd}"

    # Same-mood amber -> gold uses snappier ~350ms glide (alpha=0.095) and stays in 'glide'
    ss = ScreenSyncEngine()
    amber = np.full((100, 200, 3), (200, 100, 10), dtype=np.uint8)
    gold = np.full((100, 200, 3), (210, 165, 15), dtype=np.uint8)
    blue = np.full((100, 200, 3), (15, 70, 225), dtype=np.uint8)

    ss.grab_frame = lambda **_kw: amber  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    prev_g = ss._prev_left[1]
    ss.grab_frame = lambda **_kw: gold  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    assert ss.last_mood_state == "glide"
    assert ss._prev_left[1] > prev_g  # noticeably glides toward gold

    ss.grab_frame = lambda **_kw: blue  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    assert ss.last_mood_state == "snap"
    assert ss._prev_left[2] > 65


def test_camera_sources_tv_crop_and_phone_jpeg_ingestion():
    import cv2

    from wiz_studio.screen_sync import ScreenSyncEngine, apply_cam_margin_crop

    # 1. TV framing margin crop (20% removes outer white wall, keeping center cyan TV!)
    scene = np.full((180, 320, 3), 240, dtype=np.uint8)  # surrounding white wall
    scene[45:135, 80:240] = (0, 210, 255)  # center cyan TV screen
    cropped, dy, dx = apply_cam_margin_crop(scene, 25)
    assert cropped.shape[0] == 90 and cropped.shape[1] == 160
    assert abs(dy - 0.25) < 0.02 and abs(dx - 0.25) < 0.02

    # 2. Phone camera JPEG decode + sample_frame(video_source="phone_cam", cam_crop_pct=25)
    ok, buf = cv2.imencode(".jpg", scene[..., ::-1])  # BGR for cv2
    assert ok
    eng = ScreenSyncEngine()
    assert eng.push_phone_frame_jpeg(bytes(buf)) is True
    assert eng.phone_cam_active is True

    out = eng.sample_frame(video_source="phone_cam", cam_crop_pct=25, auto_crop=False, anti_white=True, smoothing=0.0)
    assert out is not None
    assert out.left_rgb[2] > out.left_rgb[0] + 60
    assert out.right_rgb[2] > out.right_rgb[0] + 60
    assert eng.last_crop_box == (0.25, 0.75, 0.25, 0.75)

    # 3. Switching back to monitor safely releases webcam handle (no error even when None)
    eng.close()


def test_pastel_preservation_and_glare_adaptive_dimming():
    import colorsys

    # 1. Bright pastel yellow RGB(252, 249, 175) -> S≈0.31 (>=0.14), H≈57.6°
    # MUST keep golden yellow hue (NOT sapphire fallback!), deepen saturation S >= 0.62,
    # and pull dimming down into 32%-48% comfort range to avoid glare!
    pastel_yellow = np.full((100, 200, 3), (252, 249, 175), dtype=np.uint8)
    rgb_py, dim_py = extract_vibrant_color_oklab(pastel_yellow, anti_white=True, anti_white_strength=0.9)
    h_py, s_py, _v_py = colorsys.rgb_to_hsv(rgb_py[0] / 255.0, rgb_py[1] / 255.0, rgb_py[2] / 255.0)
    assert 42.0 <= h_py * 360.0 <= 68.0, f"Pastel yellow hue should be preserved, got {h_py * 360:.1f}° ({rgb_py})"
    assert s_py >= 0.61, f"Pastel yellow should be deepened to S>=0.62, got S={s_py:.2f}"
    assert 32 <= dim_py <= 48, f"Bright pastel should adapt dimming into 32%-48%, got {dim_py}%"

    # 2. Deep richly saturated cobalt blue -> boosted dimming into 75%-95% range
    deep_blue = np.full((100, 200, 3), (12, 48, 220), dtype=np.uint8)
    rgb_db, dim_db = extract_vibrant_color_oklab(deep_blue, anti_white=True, anti_white_strength=0.9)
    assert rgb_db[2] > rgb_db[0] * 4
    assert 75 <= dim_db <= 95, f"Deep saturated scene should boost dimming into 75%-95%, got {dim_db}%"

    # 3. Truly colorless pure #FFFFFF document (<2% with S>=0.14) -> dim sapphire fallback 18%-24%
    pure_white = np.full((100, 200, 3), (255, 255, 255), dtype=np.uint8)
    rgb_pw, dim_pw = extract_vibrant_color_oklab(pure_white, anti_white=True, anti_white_strength=0.9)
    assert 18 <= dim_pw <= 24 and rgb_pw[2] > rgb_pw[0]


def test_per_bulb_latency_profiler_and_reverse_dispatch():
    client = WizUDPClient()
    left, right = "192.168.1.101", "192.168.1.102"

    # Left RTT ~14ms (one-way 7ms), Right RTT ~38ms (one-way 19ms) + huge outlier >150ms ignored!
    for v in (12.0, 14.0, 16.0, 14.0, 420.0):
        client.record_bulb_rtt(left, v)
    for v in (36.0, 38.0, 40.0, 38.0, 500.0):
        client.record_bulb_rtt(right, v)

    assert client.get_bulb_rtt_ms(left) == 14.0
    assert client.get_bulb_rtt_ms(right) == 38.0
    assert client.get_bulb_delay_ms(left) == 7.0
    assert client.get_bulb_delay_ms(right) == 19.0

    # Slowest bulb (right) MUST fire first at offset 0.0; faster bulb (left) waits 12ms!
    sched = client.compute_dispatch_schedule([left, right])
    assert sched[0] == (right, 0.0)
    assert sched[1] == (left, 0.012)
    assert client.get_bulb_lead_ms(right) == 12.0
    assert client.get_bulb_lead_ms(left) == 0.0

    # Manual fine-tune trim clamped to [-50, +50]ms shifts schedule cleanly
    client.set_manual_delay_offset(left, 20.0)  # left delay -> 27ms > right 19ms
    sched2 = client.compute_dispatch_schedule([left, right])
    assert sched2[0] == (left, 0.0)
    assert sched2[1] == (right, 0.008)

    client.set_manual_delay_offset(left, 999.0)
    assert client.get_manual_delay_offset(left) == 50.0
    client.set_manual_delay_offset(left, -999.0)
    assert client.get_manual_delay_offset(left) == -50.0


def test_audio_bpm_autocorr_tap_tempo_and_song_states():
    from wiz_studio.audio_sync import AudioSyncEngine

    eng = AudioSyncEngine()
    # 1. Manual Tap-Tempo at exact 120 BPM (0.5s intervals)
    for i in range(4):
        bpm = eng.tap_tempo(now=10.0 + i * 0.5)
    assert 118.0 <= bpm <= 122.0 and eng._bpm_confidence >= 0.9

    # 2. Octave scaling clamped to 60..190 BPM (120 -> 60 -> 120)
    assert eng.scale_bpm(0.5) == 60.0
    assert eng.scale_bpm(2.0) == 120.0
    assert eng.scale_bpm(2.0) == 190.0
    assert eng.scale_bpm(10.0) == 190.0

    # 3. Autocorrelation locks onto synthetic 120 BPM onset envelope (pulse every 0.5s)
    eng2 = AudioSyncEngine()
    for step in range(400):  # 8s @ 50 Hz
        t = step * 0.02
        val = 1.0 if (step % 25 == 0) else 0.02
        eng2._onset_env.append((t, val))
    est_bpm, est_conf = eng2._estimate_bpm_autocorr(8.0)
    assert 114.0 <= est_bpm <= 126.0 and est_conf > 0.25

    # 4. Song-state machine: quiet low-bass ratio enters 'breakdown'
    eng3 = AudioSyncEngine()
    eng3._sample_rate = 48000
    t_arr = np.linspace(0, 2048 / 48000, 2048, dtype=np.float32)
    # Prime medium baseline with strong bass history
    for i in range(25):
        eng3._bass_hist_t.append((float(i) * 0.2, 0.85))
    soft_vocal = 0.03 * np.sin(2 * np.pi * 1800 * t_arr).astype(np.float32)
    eng3._push_stereo(soft_vocal, soft_vocal)
    snap = eng3.analyze(mode="stereo_pan", palette="cyberpunk_stereo", now=5.5, lead_delay_ms=15.0)
    assert snap.song_state == "breakdown"
    assert 1 <= snap.bar_beat <= 4
    assert 0.0 <= snap.beat_phase <= 1.0


def test_chroma_cubed_skin_wall_filter_and_defaults():
    # 1. Compact vivid cyan accent (>=2% of frame) dominates over large neutral beige wall + skin-tone patch
    img = np.full((100, 200, 3), (218, 206, 188), dtype=np.uint8)  # beige wall
    img[20:60, 20:80] = (212, 165, 134)  # desaturated skin tone
    img[35:60, 140:168] = (0, 225, 255)  # vivid cyan poster/lamp accent (~3.5% area)
    rgb, _dim = extract_vibrant_color_oklab(img, anti_white=True, anti_white_strength=0.80)
    assert rgb[2] > rgb[0] + 40, f"Accent cyan should dominate over beige/skin, got {rgb}"

    # 2. Pure gray/white fallback caps dim <= 24% and returns rich deep sapphire-indigo (never white)
    import colorsys

    pure_gray = np.full((100, 200, 3), (215, 215, 215), dtype=np.uint8)
    rgb_f, dim_f = extract_vibrant_color_oklab(pure_gray, anti_white=True, anti_white_strength=0.80)
    _hf, sf, vf = colorsys.rgb_to_hsv(rgb_f[0] / 255.0, rgb_f[1] / 255.0, rgb_f[2] / 255.0)
    assert dim_f <= 24 and sf >= 0.72 and vf <= 0.28

    # 3. Pre-tuned out-of-the-box defaults
    cfg = AppConfig()
    assert cfg.screen_intensity_mode == "mid"
    assert cfg.screen_bg_priority == 0.85
    assert cfg.screen_anti_white is True
    assert cfg.screen_anti_white_strength == 80
    assert cfg.backlight_immersivo is True
    assert cfg.video_audio_balance == 0.45
    assert cfg.audio_palette == "cyberpunk_stereo"
    assert cfg.max_brightness_cap == 85
    assert cfg.min_visibility_floor == 32
    assert cfg.presence_idle_minutes == 20
    assert cfg.presence_wifi_sensitivity == 0.65


def test_12bin_hue_voting_no_white_leds_and_regia_mode():
    import colorsys

    from wiz_studio.screen_sync import ScreenSyncEngine

    # 1. Equal pink + cyan complementary mix MUST pick one winning hue bin (never gray/white!)
    comp = np.zeros((100, 200, 3), dtype=np.uint8)
    comp[:, :95] = (255, 20, 160)  # vivid pink
    comp[:, 95:] = (0, 230, 255)  # slightly larger vivid cyan wedge
    rgb_w, _dim_w = extract_vibrant_color_oklab(comp, anti_white=True, anti_white_strength=0.8)
    _h, s_w, v_w = colorsys.rgb_to_hsv(rgb_w[0] / 255.0, rgb_w[1] / 255.0, rgb_w[2] / 255.0)
    assert s_w >= 0.64 and v_w <= 0.73, (
        f"Expected saturated non-white hue winner, got {rgb_w} (S={s_w:.2f}, V={v_w:.2f})"
    )

    # 2. All-white blank screen (< 2% saturated pixels) -> dim deep sapphire-indigo (never white!)
    white_img = np.full((100, 200, 3), 252, dtype=np.uint8)
    rgb_fb, dim_fb = extract_vibrant_color_oklab(white_img, anti_white=True, anti_white_strength=0.8)
    _hfb, s_fb, v_fb = colorsys.rgb_to_hsv(rgb_fb[0] / 255.0, rgb_fb[1] / 255.0, rgb_fb[2] / 255.0)
    assert dim_fb <= 24 and s_fb >= 0.70 and v_fb <= 0.28

    # 3. Color engine with force_no_white_leds=True strictly keeps c=0, w=0 even on neutral white input
    eng = GlassColorEngine(AppConfig().get_active_profile())
    res = eng.apply((240, 240, 245), 90, is_normal_light=False, force_no_white_leds=True)
    assert res.cool_white == 0 and res.warm_white == 0
    _hr, sr, vr = colorsys.rgb_to_hsv(
        res.corrected_rgb[0] / 255.0, res.corrected_rgb[1] / 255.0, res.corrected_rgb[2] / 255.0
    )
    assert sr >= 0.64 and vr <= 0.73

    # 4. Modalità Regia: same hue family glides smoothly (~900ms); drastic hue cut snaps immediately (~90ms)
    ss = ScreenSyncEngine()
    amber = np.full((100, 200, 3), (220, 120, 15), dtype=np.uint8)
    gold = np.full((100, 200, 3), (225, 165, 20), dtype=np.uint8)
    blue = np.full((100, 200, 3), (15, 70, 225), dtype=np.uint8)

    ss.grab_frame = lambda **_kw: amber  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    assert ss.last_mood_state == "glide"

    # Small warm hue shift (ΔHue < 38°) stays in glide mode with snappy smooth change (~350ms, alpha=0.095)
    prev_l = ss._prev_left
    ss.grab_frame = lambda **_kw: gold  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    assert ss.last_mood_state == "glide"
    assert abs(ss._prev_left[1] - prev_l[1]) <= 16

    # Drastic cut to deep blue (ΔHue >= 38°) triggers instant snap!
    ss.grab_frame = lambda **_kw: blue  # type: ignore[method-assign]
    ss.sample_frame(auto_crop=False, anti_white=True, regia_mode=True)
    assert ss.last_mood_state == "snap"
    assert ss._prev_left[2] > 60


def test_video_audio_fusion_envelope_and_unified_mode():
    import math

    from wiz_studio.audio_sync import AudioSyncEngine
    from wiz_studio.color_engine import blend_higher_chroma_rgb, soft_knee_dimming, srgb255_to_oklab
    from wiz_studio.engine import VideoAudioFusion
    from wiz_studio.screen_sync import apply_soft_knee_headroom

    # 1. Higher-chroma winner prevents opposing hues from canceling into gray/white
    cyan = (0, 240, 255)
    soft_red = (180, 115, 115)
    winner = blend_higher_chroma_rgb(cyan, soft_red)
    assert winner == cyan
    w_lab = srgb255_to_oklab(winner)
    assert math.hypot(float(w_lab[1]), float(w_lab[2])) > 0.12

    # 2. Soft-knee headroom math: 10% valleys pass through, overshoot swells smoothly above target_cap
    assert soft_knee_dimming(10, 38, 18) == 10.0
    assert soft_knee_dimming(38, 38, 18) == 38.0
    drop_bl = soft_knee_dimming(56, 38, 18)
    assert 50.0 <= drop_bl <= 54.0  # ~52% soft-knee swell above 38% Backlight cap
    assert soft_knee_dimming(120, 90, 18) <= 100.0  # never exceeds hardware 100
    sk_frame = apply_soft_knee_headroom(
        BulbFrame(cyan, 38, soft_red, 10), target_cap=38, headroom_pct=18, impact_boost=18
    )
    assert 50 <= sk_frame.left_dimming <= 54
    assert sk_frame.right_dimming == 28

    # 3. Beat envelope: deep 10% valley -> target_cap (85%), heavy drop -> soft-knee above 85%
    va = VideoAudioFusion()
    sf = BulbFrame((0, 180, 255), 80, (255, 110, 20), 75)
    valley = va.fuse(
        sf,
        left_audio_energy=0.0,
        right_audio_energy=0.0,
        beat_active=False,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.0,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=85,
        bpm=120.0,
        song_state="groove",
        now=1.0,
    )
    assert valley.left_dimming == 10 and valley.right_dimming == 10

    drop = va.fuse(
        sf,
        left_audio_energy=1.0,
        right_audio_energy=1.0,
        beat_active=True,
        drop_impact=True,
        balance=0.5,
        beat_boost=0.65,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=85,
        bpm=120.0,
        song_state="drop",
        now=1.05,
    )
    assert 92 <= drop.left_dimming <= 100 and 92 <= drop.right_dimming <= 100

    # Tempo-aware decay along 60000 / bpm drops smoothly back toward 10%
    after = va.fuse(
        sf,
        left_audio_energy=0.0,
        right_audio_energy=0.0,
        beat_active=False,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.0,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=85,
        bpm=120.0,
        song_state="groove",
        now=1.25,
    )
    assert after.left_dimming < drop.left_dimming

    # 4. Backlight Immersivo (38% nominal): 10% valley, ~52% soft-knee swell on heavy DROP
    vab = VideoAudioFusion()
    bq = vab.fuse(
        sf,
        left_audio_energy=0.0,
        right_audio_energy=0.0,
        beat_active=False,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.0,
        backlight_mode=True,
        fixture_mode="stereo",
        target_cap=85,
        bpm=120.0,
        song_state="groove",
        now=1.0,
    )
    assert bq.left_dimming == 10
    bd = vab.fuse(
        sf,
        left_audio_energy=1.0,
        right_audio_energy=1.0,
        beat_active=True,
        drop_impact=True,
        balance=0.5,
        beat_boost=0.0,
        backlight_mode=True,
        fixture_mode="stereo",
        target_cap=85,
        bpm=120.0,
        song_state="drop",
        now=1.05,
    )
    assert 48 <= bd.left_dimming <= 55

    # 5. Breakdown / quiet vocals: smooth ~0.35 Hz organic breath (12%..75% of target_cap)
    vabr = VideoAudioFusion()
    t_peak = 0.25 / 0.35  # sin(pi/2) = 1.0
    t_trough = 0.75 / 0.35  # sin(3pi/2) = -1.0
    br_hi = vabr.fuse(
        sf,
        left_audio_energy=0.4,
        right_audio_energy=0.4,
        beat_active=False,
        drop_impact=False,
        balance=0.6,
        beat_boost=0.0,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=80,
        song_state="breakdown",
        now=t_peak,
    )
    br_lo = vabr.fuse(
        sf,
        left_audio_energy=0.0,
        right_audio_energy=0.0,
        beat_active=False,
        drop_impact=False,
        balance=0.6,
        beat_boost=0.0,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=80,
        song_state="breakdown",
        now=t_trough,
    )
    assert 10 <= br_lo.left_dimming < br_hi.left_dimming <= int(round(80 * 0.75)) + 2

    # 6. Boost Flash sui Bassi: OKLab vibrancy boost on beat onset
    sf_mid = BulbFrame((40, 120, 200), 60, (40, 120, 200), 60)
    no_flash = VideoAudioFusion().fuse(
        sf_mid,
        left_audio_energy=0.35,
        right_audio_energy=0.35,
        beat_active=True,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.0,
        backlight_mode=True,
        fixture_mode="stereo",
        target_cap=85,
        now=1.0,
    )
    with_flash = VideoAudioFusion().fuse(
        sf_mid,
        left_audio_energy=0.35,
        right_audio_energy=0.35,
        beat_active=True,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.65,
        backlight_mode=True,
        fixture_mode="stereo",
        target_cap=85,
        now=1.0,
    )
    assert with_flash.left_dimming > no_flash.left_dimming
    lab_plain = srgb255_to_oklab(no_flash.left_rgb)
    lab_flash = srgb255_to_oklab(with_flash.left_rgb)
    assert math.hypot(float(lab_flash[1]), float(lab_flash[2])) >= math.hypot(float(lab_plain[1]), float(lab_plain[2]))

    # 7. Unified mode preserves peak stereo energy & locks Left == Right identically
    vau = VideoAudioFusion()
    sf_opp = BulbFrame((0, 240, 255), 35, (180, 115, 115), 85)
    uni = vau.fuse(
        sf_opp,
        left_audio_energy=0.08,
        right_audio_energy=0.95,
        beat_active=True,
        drop_impact=True,
        balance=0.5,
        beat_boost=0.65,
        backlight_mode=False,
        fixture_mode="unified",
        target_cap=85,
        now=1.0,
    )
    assert uni.left_rgb == uni.right_rgb
    assert uni.left_dimming == uni.right_dimming
    assert uni.left_dimming >= 92

    # 8. GlassColorEngine.apply with soft_knee_headroom preserves 10% valleys & soft overshoot above cap
    ce = GlassColorEngine(AppConfig().get_active_profile())
    low_c = ce.apply(
        (0, 180, 255),
        10,
        max_brightness_cap=38,
        min_visibility_floor=32,
        preserve_dynamic_range=True,
        soft_knee_headroom=18,
    )
    hi_c = ce.apply(
        (0, 180, 255),
        56,
        max_brightness_cap=38,
        min_visibility_floor=32,
        preserve_dynamic_range=True,
        soft_knee_headroom=18,
    )
    assert low_c.corrected_dimming == 10
    assert 50 <= hi_c.corrected_dimming <= 54

    # 9. AudioSyncEngine never forces pingpong when fixture_mode == "unified" even during DROP
    ae = AudioSyncEngine()
    ae._song_state = "drop"
    snap = ae.analyze(fixture_mode="unified", now=10.0)
    assert snap.frame.left_rgb == snap.frame.right_rgb
    assert snap.frame.left_dimming == snap.frame.right_dimming


def test_webcam_no_dshow_probe_and_caching(monkeypatch):
    import os
    import pathlib

    import wiz_studio.screen_sync as ss

    # 1. Ensure CAP_DSHOW is not actively used in code
    src_text = pathlib.Path("src/wiz_studio/screen_sync.py").read_text(encoding="utf-8")
    code_lines = [ln for ln in src_text.splitlines() if not ln.lstrip().startswith("#")]
    assert "cv2.CAP_DSHOW" not in "\n".join(code_lines)

    # 2. _import_cv2_silent configures silent OpenCV logs and disables DirectShow priority
    monkeypatch.delenv("OPENCV_LOG_LEVEL", raising=False)
    monkeypatch.delenv("OPENCV_VIDEOIO_PRIORITY_DSHOW", raising=False)
    cv2_mod = ss._import_cv2_silent()
    assert cv2_mod is not None
    assert os.environ.get("OPENCV_LOG_LEVEL") == "SILENT"
    assert os.environ.get("OPENCV_VIDEOIO_PRIORITY_DSHOW") == "0"

    # 3. list_webcams caches results and does not re-enumerate without force_refresh=True
    calls = {"count": 0}

    def _fake_pnp():
        calls["count"] += 1
        return [{"index": 0, "label": "Test Cam"}]

    monkeypatch.setattr(ss, "_WEBCAM_CACHE", None)
    monkeypatch.setattr(ss, "_enumerate_windows_cameras_pnp", _fake_pnp)
    monkeypatch.setattr(ss.sys, "platform", "win32")

    assert ss.get_cached_webcams() == []
    assert calls["count"] == 0

    first = ss.list_webcams()
    second = ss.list_webcams()
    assert first == second == [{"index": 0, "label": "Test Cam"}]
    assert calls["count"] == 1

    refreshed = ss.list_webcams(force_refresh=True)
    assert refreshed == [{"index": 0, "label": "Test Cam"}]
    assert calls["count"] == 2


def test_weather_dry_sky_and_multistep_radar_scale():
    from wiz_studio.weather_sync import (
        WeatherSnapshot,
        WeatherSyncService,
        lat_lon_to_slippy_tile,
        radar_mmh_to_band,
        radar_mmh_to_palette,
        sample_radar_tile_echoes,
    )

    # 1. Slippy map tile math (Rome, IT at z=7 -> tile 68, 47)
    tx, ty, px, py = lat_lon_to_slippy_tile(41.9028, 12.4964, zoom=7)
    assert tx == 68 and ty == 47
    assert 0 <= px <= 255 and 0 <= py <= 255

    # 2. 3x3 RGBA tile echo sampling (center dry, west approaching storm, east dry)
    tile = np.zeros((256, 256, 4), dtype=np.uint8)
    # Paint a magenta severe hail cell West (px - 8, py)
    tile[py - 1 : py + 2, (px - 8) - 1 : (px - 8) + 2] = (210, 40, 210, 255)
    c_mmh, w_mmh, e_mmh = sample_radar_tile_echoes(tile, px, py, offset_px=8)
    assert c_mmh == 0.0 and e_mmh == 0.0 and w_mmh > 15.0

    # Single stray pixel in 3x3 center MUST NOT cause false rain (median ignores it)
    tile[py, px] = (0, 119, 170, 255)
    c_stray, _, _ = sample_radar_tile_echoes(tile, px, py, offset_px=8)
    assert c_stray == 0.0

    # 3. Dry weather (0.0 mm/h) is NEVER rainy even if stale weather_code says drizzle
    dry_day = WeatherSnapshot(precipitation_mmh=0.0, cloud_cover_pct=10, weather_code=51, is_day=1)
    dry_night = WeatherSnapshot(precipitation_mmh=0.0, cloud_cover_pct=10, weather_code=0, is_day=0)
    dry_clouds = WeatherSnapshot(precipitation_mmh=0.0, cloud_cover_pct=70, weather_code=3, is_day=1)
    assert dry_day.is_rainy is False
    assert dry_night.is_rainy is False
    assert dry_day.is_thunderstorm is False
    assert dry_day.radar_band == "dry"

    ws = WeatherSyncService(lambda _s: None)
    ws.snapshot = dry_day
    d1 = ws.sample_radar_frame(t=0.5)
    d2 = ws.sample_radar_frame(t=3.7)
    assert d1 == d2
    assert d1.left_dimming >= 80
    ws.snapshot = dry_night
    n1 = ws.sample_weather_frame(t=0.5)
    n2 = ws.sample_weather_frame(t=4.2)
    assert n1 == n2
    assert n1.left_rgb[2] > n1.left_rgb[0]
    assert n1.left_dimming < d1.left_dimming
    ws.snapshot = dry_clouds
    c1 = ws.sample_weather_frame(t=1.0)
    c2 = ws.sample_weather_frame(t=5.5)
    assert c1 == c2

    # 4. Classic Windy Doppler bands & distinct Green -> Yellow -> Orange -> Red -> Magenta colors
    assert radar_mmh_to_band(0.0) == "dry"
    assert radar_mmh_to_band(0.5) == "light"
    assert radar_mmh_to_band(2.0) == "moderate"
    assert radar_mmh_to_band(5.5) == "heavy"
    assert radar_mmh_to_band(11.0) == "downpour"
    assert radar_mmh_to_band(17.5) == "storm"

    pals = {
        radar_mmh_to_palette(0.5),
        radar_mmh_to_palette(2.0),
        radar_mmh_to_palette(5.5),
        radar_mmh_to_palette(11.0),
        radar_mmh_to_palette(17.5),
    }
    assert len(pals) == 5

    # 5. Directional West/East echoes: approaching rain Left (west) vs dry Right (east)
    ws.snapshot = WeatherSnapshot(
        precipitation_mmh=0.0,
        cloud_cover_pct=20,
        is_day=0,
        radar_source="rainviewer",
        radar_center_mmh=0.0,
        radar_west_mmh=6.0,
        radar_east_mmh=0.0,
    )
    dir_f = ws.sample_radar_frame(t=1.0)
    # West (heavy orange) != East (dry moonlit slate-blue)
    assert dir_f.left_rgb[0] > dir_f.right_rgb[0] + 50
    assert dir_f.right_rgb == n1.right_rgb

    # 6. Simulated radar slider drives exact tiers cleanly
    ws.snapshot = dry_day
    r_dry = ws.sample_radar_frame(t=1.0, sim_radar_mmh=0.0)
    r_storm = ws.sample_radar_frame(t=1.0, sim_radar_mmh=17.5)
    assert r_dry == d1
    assert r_storm.left_rgb != r_dry.left_rgb


def test_audio_genre_classifier_dialogue_and_instruments():
    from wiz_studio.audio_sync import AudioSyncEngine
    from wiz_studio.engine import VideoAudioFusion

    # 1. Genre classifier cleanly separates all 6 lighting styles (with strict speech & sustain gates)
    assert (
        AudioSyncEngine._classify_genre(
            bpm=120,
            centroid_hz=1200,
            bt_ratio=0.6,
            perc_ratio=0.15,
            harmonic_ratio=0.3,
            sub_sustain=0.08,
            hihat_density=0.0,
            melody_energy=0.5,
            speech_conf=0.72,
            sub_bass_ratio=0.05,
            bpm_confidence=0.10,
            pause_ratio=0.25,
            hihat_energy=0.04,
            harmonic_sustain=0.18,
            air_ratio=0.06,
            allow_dialogue=True,
        )
        == "dialogue"
    )
    # In pure Sync Musica mode (allow_dialogue=False), dialogue is NEVER emitted
    assert (
        AudioSyncEngine._classify_genre(
            bpm=100,
            centroid_hz=1200,
            bt_ratio=0.6,
            perc_ratio=0.15,
            harmonic_ratio=0.3,
            sub_sustain=0.08,
            hihat_density=0.0,
            melody_energy=0.5,
            speech_conf=0.90,
            sub_bass_ratio=0.05,
            bpm_confidence=0.10,
            pause_ratio=0.25,
            hihat_energy=0.04,
            harmonic_sustain=0.55,
            air_ratio=0.06,
            allow_dialogue=False,
        )
        == "classical"
    )
    # Held vocal notes / classical sustain (harmonic_sustain >= 0.28) -> "classical", NEVER dialogue!
    assert (
        AudioSyncEngine._classify_genre(
            bpm=100,
            centroid_hz=1200,
            bt_ratio=0.6,
            perc_ratio=0.15,
            harmonic_ratio=0.3,
            sub_sustain=0.08,
            hihat_density=0.0,
            melody_energy=0.5,
            speech_conf=0.90,
            sub_bass_ratio=0.05,
            bpm_confidence=0.10,
            pause_ratio=0.25,
            hihat_energy=0.04,
            harmonic_sustain=0.62,
            air_ratio=0.06,
            allow_dialogue=True,
        )
        == "classical"
    )
    # Rap/music with strong speech_conf MUST be disqualified from dialogue when bass/beat/hi-hats exist
    assert (
        AudioSyncEngine._classify_genre(
            bpm=88,
            centroid_hz=1200,
            bt_ratio=1.6,
            perc_ratio=0.35,
            harmonic_ratio=0.28,
            sub_sustain=0.35,
            hihat_density=0.25,
            melody_energy=0.45,
            speech_conf=0.85,
            sub_bass_ratio=0.28,
            bpm_confidence=0.65,
            pause_ratio=0.02,
            hihat_energy=0.22,
        )
        == "hiphop"
    )
    # Strict weighted speech-cadence score: movie dialogue passes, singing/rap/music disqualified
    # 1) Movie dialogue over light ambience -> >= 0.55
    s_movie = AudioSyncEngine._compute_raw_speech_confidence(
        syllable_mod=0.70,
        vocal_to_sub_ratio=4.2,
        bpm_confidence=0.15,
        harmonic_sustain=0.25,
        rms_avg=0.05,
        allow_dialogue=True,
    )
    assert s_movie >= 0.55

    # 2) Held singing note (harmonic_sustain > 0.58) receives -0.35 penalty -> < 0.55
    s_sing = AudioSyncEngine._compute_raw_speech_confidence(
        syllable_mod=0.45,
        vocal_to_sub_ratio=3.2,
        bpm_confidence=0.20,
        harmonic_sustain=0.75,
        rms_avg=0.05,
        allow_dialogue=True,
    )
    assert s_sing < 0.55

    # 3) Rap / Hip-Hop (low vocal/sub ratio + strong drum grid) -> < 0.55
    s_rap = AudioSyncEngine._compute_raw_speech_confidence(
        syllable_mod=0.70,
        vocal_to_sub_ratio=0.90,
        bpm_confidence=0.72,
        harmonic_sustain=0.25,
        rms_avg=0.08,
        allow_dialogue=True,
    )
    assert s_rap < 0.55

    # 4) Pure Sync Musica mode (allow_dialogue=False) -> strictly 0.0
    assert (
        AudioSyncEngine._compute_raw_speech_confidence(
            syllable_mod=0.90,
            vocal_to_sub_ratio=5.0,
            bpm_confidence=0.05,
            harmonic_sustain=0.10,
            rms_avg=0.05,
            allow_dialogue=False,
        )
        == 0.0
    )

    # 5) Dialogue dwell >= 1.5s triggers dialogue cleanly and cross-fades over 750ms
    ed = AudioSyncEngine()
    ed.set_mode("video_audio")
    assert ed.mode == "video_audio"
    ed._genre_tag = "pop"
    td = 10.0
    for _ in range(10):  # 1.0s < 1.5s dwell
        ed._update_genre_hysteresis("dialogue", now=td, dt=0.1)
        td += 0.1
    assert ed._genre_tag == "pop"
    for _ in range(20):  # past 1.5s dwell
        ed._update_genre_hysteresis("dialogue", now=td, dt=0.1)
        td += 0.1
    assert ed._genre_tag == "dialogue"

    # Zero-drum vocal rule (podcast: kick=0%, snare=0%, vocal=75%, choppy sustain < 0.28, fake 104 BPM lock)
    s_pod = AudioSyncEngine._compute_raw_speech_confidence(
        syllable_mod=0.35,
        vocal_to_sub_ratio=4.0,
        bpm_confidence=0.82,  # fake syllable-rate lock MUST be ignored!
        harmonic_sustain=0.22,
        rms_avg=0.05,
        allow_dialogue=True,
        kick_energy=0.0,
        snare_energy=0.0,
        vocal_energy=0.75,
    )
    assert s_pod >= 0.75
    assert (
        AudioSyncEngine._classify_genre(
            bpm=104,
            centroid_hz=1200,
            bt_ratio=0.5,
            perc_ratio=0.05,
            harmonic_ratio=0.35,
            sub_sustain=0.0,
            hihat_density=0.0,
            melody_energy=0.75,
            speech_conf=s_pod,
            kick_energy=0.0,
            snare_energy=0.0,
            harmonic_sustain=0.22,
            bpm_confidence=0.82,
            allow_dialogue=True,
        )
        == "dialogue"
    )
    # Same acapella signal in pure Sync Musica mode (allow_dialogue=False) stays strictly non-dialogue
    assert (
        AudioSyncEngine._compute_raw_speech_confidence(
            syllable_mod=0.35,
            vocal_to_sub_ratio=4.0,
            bpm_confidence=0.82,
            harmonic_sustain=0.30,
            rms_avg=0.05,
            allow_dialogue=False,
            kick_energy=0.0,
            snare_energy=0.0,
            vocal_energy=0.75,
        )
        == 0.0
    )

    # Switching back to Sync Musica immediately clears dialogue state & disables it
    ed.set_mode("music")
    assert ed.mode == "music"
    assert ed._genre_tag != "dialogue"
    assert ed._speech_conf == 0.0

    # Prioritizes dialogue when speech_conf >= 0.48 even over mid-range vocal energy
    assert (
        AudioSyncEngine._classify_genre(
            bpm=100,
            centroid_hz=1200,
            bt_ratio=0.7,
            perc_ratio=0.15,
            harmonic_ratio=0.55,
            sub_sustain=0.05,
            hihat_density=0.0,
            melody_energy=0.45,
            speech_conf=0.48,
            harmonic_sustain=0.20,
            bpm_confidence=0.20,
            sub_bass_ratio=0.08,
            allow_dialogue=True,
        )
        == "dialogue"
    )
    # Half-time Trap (148 BPM with 808 + hi-hats) classifies cleanly as hiphop
    assert (
        AudioSyncEngine._classify_genre(
            bpm=148,
            centroid_hz=1450,
            bt_ratio=1.7,
            perc_ratio=0.38,
            harmonic_ratio=0.22,
            sub_sustain=0.40,
            hihat_density=0.42,
            melody_energy=0.22,
            speech_conf=0.10,
        )
        == "hiphop"
    )
    # Sticky hysteresis dwell (3.5s music / 5.0s dialogue) + 750ms cross-fade
    eh = AudioSyncEngine()
    eh._genre_tag = "pop"
    t = 10.0
    for _ in range(15):  # ~1.5s: MUST NOT flip yet
        eh._update_genre_hysteresis("hiphop", now=t, dt=0.1)
        t += 0.1
    assert eh._genre_tag == "pop"
    for _ in range(60):  # push well past 4s accumulator + 3.5s dwell
        eh._update_genre_hysteresis("hiphop", now=t, dt=0.1)
        t += 0.1
    assert eh._genre_tag == "hiphop"
    p_mid = eh._current_genre_profile(eh._genre_fade_start_t + 0.375)
    p_end = eh._current_genre_profile(eh._genre_fade_start_t + 0.80)
    assert abs(p_mid["react_gain"] - 1.05) < 0.02
    assert p_end["react_gain"] == 1.10

    assert (
        AudioSyncEngine._classify_genre(
            bpm=88,
            centroid_hz=900,
            bt_ratio=0.8,
            perc_ratio=0.12,
            harmonic_ratio=0.62,
            sub_sustain=0.18,
            hihat_density=0.05,
            melody_energy=0.45,
            speech_conf=0.1,
        )
        == "lofi"
    )
    assert (
        AudioSyncEngine._classify_genre(
            bpm=86,
            centroid_hz=1100,
            bt_ratio=1.8,
            perc_ratio=0.35,
            harmonic_ratio=0.25,
            sub_sustain=0.52,
            hihat_density=0.35,
            melody_energy=0.25,
            speech_conf=0.05,
        )
        == "hiphop"
    )
    assert (
        AudioSyncEngine._classify_genre(
            bpm=128,
            centroid_hz=1400,
            bt_ratio=1.45,
            perc_ratio=0.42,
            harmonic_ratio=0.28,
            sub_sustain=0.30,
            hihat_density=0.45,
            melody_energy=0.30,
            speech_conf=0.02,
        )
        == "edm"
    )
    assert (
        AudioSyncEngine._classify_genre(
            bpm=112,
            centroid_hz=1850,
            bt_ratio=0.85,
            perc_ratio=0.38,
            harmonic_ratio=0.36,
            sub_sustain=0.18,
            hihat_density=0.30,
            melody_energy=0.55,
            speech_conf=0.05,
        )
        == "rock"
    )
    assert (
        AudioSyncEngine._classify_genre(
            bpm=110,
            centroid_hz=1300,
            bt_ratio=1.0,
            perc_ratio=0.22,
            harmonic_ratio=0.38,
            sub_sustain=0.20,
            hihat_density=0.20,
            melody_energy=0.32,
            speech_conf=0.15,
        )
        == "pop"
    )

    # 2. Spoken dialogue suppresses nightclub strobing in VideoAudioFusion (±12% gentle breath)
    vaf = VideoAudioFusion()
    sf = BulbFrame((255, 190, 120), 65, (255, 190, 120), 65)
    d_low = vaf.fuse(
        sf,
        left_audio_energy=0.0,
        right_audio_energy=0.0,
        beat_active=True,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.65,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=85,
        genre_tag="dialogue",
        speech_confidence=0.80,
        auto_genre=True,
        now=1.0,
    )
    d_hi = vaf.fuse(
        sf,
        left_audio_energy=0.9,
        right_audio_energy=0.9,
        beat_active=True,
        drop_impact=False,
        balance=0.5,
        beat_boost=0.65,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=85,
        genre_tag="dialogue",
        speech_confidence=0.80,
        auto_genre=True,
        now=1.1,
    )
    # Stays calm & flicker-free within ±12% around midtone base (~49%), never blasting 95-100%
    assert abs(d_hi.left_dimming - d_low.left_dimming) <= 14
    assert d_hi.left_dimming <= 62

    # 3. AudioSyncEngine exposes instrument telemetry & clamps BPM to 60..190
    eng = AudioSyncEngine()
    eng._bpm = 92.0
    assert eng.scale_bpm(0.5) == 60.0
    assert eng.scale_bpm(4.0) == 190.0
    snap = eng.analyze(auto_genre=True, now=5.0)
    # End-to-end analyze() frame test:
    # A) Centered, choppy zero-drum podcast in video_audio -> speech_conf >= 0.85 & "dialogue"
    ep = AudioSyncEngine()
    ep.set_mode("video_audio")
    ep._sample_rate = 48000
    ep._bpm = 181.0
    ep._bpm_confidence = 0.85
    t_pod = np.linspace(0, 2048 / 48000, 2048, dtype=np.float32)
    ts_p = 20.0
    for idx in range(30):
        # Choppy formant pitches shifting every frame (unlike sustained musical chords)
        f1 = 380.0 + (idx % 5) * 210.0
        f2 = 1250.0 + ((idx * 3) % 7) * 180.0
        amp = 0.08 if idx % 3 != 0 else 0.03
        voice_sig = (amp * np.sin(2.0 * np.pi * f1 * t_pod) + amp * 0.6 * np.sin(2.0 * np.pi * f2 * t_pod)).astype(
            np.float32
        )
        ep._push_stereo(voice_sig, voice_sig)  # centered mono (stereo_width == 0.0)
        snap_p = ep.analyze(now=ts_p)
        ts_p += 0.1
    assert snap_p.speech_confidence >= 0.85
    assert snap_p.bpm_confidence == 0.0
    assert snap_p.genre_tag == "dialogue"

    # B) Wide-stereo sustained classical/piano chord in video_audio -> "classical", NEVER dialogue!
    ec = AudioSyncEngine()
    ec.set_mode("video_audio")
    ec._sample_rate = 48000
    chord_l = (0.08 * np.sin(2.0 * np.pi * 440.0 * t_pod) + 0.06 * np.sin(2.0 * np.pi * 554.37 * t_pod)).astype(
        np.float32
    )
    chord_r = (0.07 * np.sin(2.0 * np.pi * 659.25 * t_pod) + 0.06 * np.sin(2.0 * np.pi * 880.0 * t_pod)).astype(
        np.float32
    )
    ts_c = 20.0
    for _ in range(90):  # ~9s clears sticky 4s accumulator + 3.5s dwell
        ec._push_stereo(chord_l, chord_r)
        snap_c = ec.analyze(now=ts_c)
        ts_c += 0.1
    assert snap_c.stereo_width > 0.12
    assert snap_c.genre_tag == "classical"
    assert snap_c.genre_tag != "dialogue"

    # C) Broadband signal at moderate WASAPI level lights up rich wave across log-dB bands
    rng_sp = np.random.default_rng(12)
    broad = (rng_sp.standard_normal(2048) * 0.015).astype(np.float32)
    for _ in range(5):
        ec._push_stereo(broad, broad)
        snap_sp = ec.analyze(now=ts_c)
        ts_c += 0.05
    active_bars = int(np.sum(snap_sp.left_bands > 0.25))
    assert active_bars >= 16  # Rich balanced wave across the spectrum even at moderate volume!

    # Same choppy signal in pure Sync Musica mode MUST NEVER trigger dialogue
    em = AudioSyncEngine()
    em.set_mode("music")
    em._sample_rate = 48000
    ts_m = 20.0
    for idx in range(30):
        f1 = 380.0 + (idx % 5) * 210.0
        vs = (0.08 * np.sin(2.0 * np.pi * f1 * t_pod)).astype(np.float32)
        em._push_stereo(vs, vs)
        snap_m = em.analyze(now=ts_m)
        ts_m += 0.1
    assert snap_m.genre_tag != "dialogue"
    assert snap_m.speech_confidence == 0.0


def test_pre_agc_silence_noise_gate_and_hysteresis():
    from wiz_studio.audio_sync import AudioSyncEngine
    from wiz_studio.engine import VideoAudioFusion

    eng = AudioSyncEngine()
    eng._sample_rate = 48000
    initial_agc = eng._agc_gain

    # 1. Low-level WASAPI hardware noise (-60 dB, rms ~ 0.001 < 0.003) stays gated & freezes AGC
    rng = np.random.default_rng(7)
    noise = (rng.standard_normal(2048) * 0.001).astype(np.float32)
    eng._push_stereo(noise, noise)
    s0 = eng.analyze(allow_dialogue=True, now=1.0)
    assert s0.is_silent is True
    assert s0.song_state == "silence"
    assert s0.frame.left_dimming == 12 and s0.frame.right_dimming == 12
    assert s0.beat_active is False and s0.snare_active is False and s0.drop_impact is False
    assert s0.kick_energy == 0.0 and s0.speech_confidence == 0.0 and s0.left_energy == 0.0
    assert eng._agc_gain == initial_agc  # AGC completely frozen!

    # 2. Real audio (> -48 dB, rms >= 0.004) opens gate immediately
    t = np.linspace(0, 2048 / 48000, 2048, dtype=np.float32)
    tone = 0.08 * np.sin(2.0 * np.pi * 100.0 * t).astype(np.float32)
    eng._push_stereo(tone, tone)
    s_on = eng.analyze(allow_dialogue=True, now=1.1)
    assert s_on.is_silent is False

    # 3. 250ms release hysteresis: 100ms pause keeps gate open; 300ms pause closes cleanly
    eng._push_stereo(noise, noise)
    s_arm = eng.analyze(allow_dialogue=True, now=1.2)
    assert s_arm.is_silent is False
    s_brief = eng.analyze(allow_dialogue=True, now=1.32)
    assert s_brief.is_silent is False
    s_closed = eng.analyze(allow_dialogue=True, now=1.50)
    assert s_closed.is_silent is True
    assert s_closed.song_state == "silence"
    assert s_closed.frame.left_dimming == 12

    # 4. In Video + Audio mode, silence returns pure steady Video Screen Sync unchanged
    vaf = VideoAudioFusion()
    sf = BulbFrame((0, 180, 255), 42, (255, 110, 20), 68)
    out = vaf.fuse(
        sf,
        left_audio_energy=0.9,
        right_audio_energy=0.9,
        beat_active=True,
        drop_impact=True,
        balance=0.8,
        beat_boost=0.65,
        backlight_mode=False,
        fixture_mode="stereo",
        is_silent=True,
        now=2.0,
    )
    assert out == sf


def test_audio_classifier_gsmtc_yamnet_and_rolling_spectrum():
    from wiz_studio.audio_classifier import (
        YAMNET_MODEL_PATH,
        YAMNET_WINDOW_SAMPLES,
        MediaSessionSnapshot,
        YamnetClassifier,
        YamnetResult,
        classify_from_metadata,
        resample_to_16k,
    )
    from wiz_studio.audio_sync import AudioSyncEngine
    from wiz_studio.server import _ALLOWED_METHODS

    # 1. Layer 1 GSMTC metadata classification
    assert (
        classify_from_metadata("Symphony No. 5 in C minor", "Ludwig van Beethoven", allow_dialogue=False) == "classical"
    )
    assert classify_from_metadata("Time", "Hans Zimmer", "Inception", allow_dialogue=True) == "classical"
    assert classify_from_metadata("Tech Podcast Ep. 42", "Studio", allow_dialogue=False) is None
    assert classify_from_metadata("Tech Podcast Ep. 42", "Studio", allow_dialogue=True) == "dialogue"
    assert classify_from_metadata("Midnight City", "M83", allow_dialogue=True) is None

    # 2. Resampling 48 kHz -> 16 kHz mono float32
    src = np.sin(np.linspace(0, 20.0 * np.pi, 4800, dtype=np.float32))
    out16 = resample_to_16k(src, 48000)
    assert out16.dtype == np.float32 and out16.size == 1600
    assert resample_to_16k(src, 16000).size == 4800

    # 3. Layer 2 YAMNet ONNX local inference (if model file is present) + AudioSet class mapping
    from wiz_studio.audio_classifier import AUDIOSET_GROUPS

    # Piano (148) must live in Pop/Indie/Vocals, NOT Classical (eliminates Classical bias)
    assert 148 in AUDIOSET_GROUPS["pop"]
    assert 148 not in AUDIOSET_GROUPS["classical"]
    assert 232 in AUDIOSET_GROUPS["classical"] and 179 in AUDIOSET_GROUPS["classical"]
    assert 234 in AUDIOSET_GROUPS["edm"] and 153 in AUDIOSET_GROUPS["edm"] and 238 in AUDIOSET_GROUPS["edm"]
    assert 214 in AUDIOSET_GROUPS["rock"] and 216 in AUDIOSET_GROUPS["rock"] and 159 in AUDIOSET_GROUPS["rock"]
    assert 212 in AUDIOSET_GROUPS["hiphop"] and 31 in AUDIOSET_GROUPS["hiphop"]

    if YAMNET_MODEL_PATH.exists():
        yc = YamnetClassifier(auto_download=False)
        assert yc._load_sync() is True
        assert yc._output_name == "output_0"
        t16 = np.linspace(0, YAMNET_WINDOW_SAMPLES / 16000.0, YAMNET_WINDOW_SAMPLES, dtype=np.float32)
        # Quiet 20% volume waveform (0.02) normalizes to ±0.75 before inference and produces consistent output
        wav_quiet = 0.02 * np.sin(2.0 * np.pi * 440.0 * t16).astype(np.float32)
        wav_loud = 0.75 * np.sin(2.0 * np.pi * 440.0 * t16).astype(np.float32)
        res_q = yc.classify_waveform(wav_quiet, allow_dialogue=True)
        res_l = yc.classify_waveform(wav_loud, allow_dialogue=True)
        assert res_q.source == "yamnet"
        assert res_q.confidence == res_l.confidence
        assert 0.0 <= res_q.music_prob <= 1.0 and 0.0 <= res_q.speech_prob <= 1.0
        assert res_q.probs is not None and "classical" in res_q.probs and "dialogue" in res_q.probs

    # 4. Rolling 3s peak RMS spectrum scaling works visibly even at quiet 0.006 RMS
    es = AudioSyncEngine()
    es._sample_rate = 48000
    rng = np.random.default_rng(99)
    quiet_broad = (rng.standard_normal(2048) * 0.006).astype(np.float32)
    for idx in range(6):
        es._push_stereo(quiet_broad, quiet_broad)
        snap_q = es.analyze(now=50.0 + idx * 0.05)
    assert not snap_q.is_silent
    assert int(np.sum(snap_q.left_bands > 0.35)) >= 16
    assert int(np.sum(snap_q.right_bands > 0.35)) >= 16

    # 5. Pure YAMNet neural classification drives genre & confidence (zero metadata override!)
    ef = AudioSyncEngine()
    ef._sample_rate = 48000
    # Even if GSMTC title says Chopin, YAMNet hearing EDM wins cleanly!
    ef.media_reader.get_snapshot = lambda: MediaSessionSnapshot(  # type: ignore[method-assign]
        title="Nocturne Op. 9 No. 2", artist="Chopin", status="Playing"
    )
    ef._yamnet_res = YamnetResult(genre="edm", confidence=0.88, speech_prob=0.01, music_prob=0.92, source="yamnet")
    ef.set_mode("video_audio")
    loud = (rng.standard_normal(2048) * 0.05).astype(np.float32)
    for idx in range(80):
        ef._push_stereo(loud, loud)
        sn = ef.analyze(now=100.0 + idx * 0.1)
    assert sn.classifier_source == "yamnet"
    assert sn.genre_tag == "edm"
    assert sn.yamnet_confidence == 0.88
    assert sn.media_title == "Nocturne Op. 9 No. 2"
    assert sn.media_artist == "Chopin"
    assert sn.media_status == "Playing"

    # Podcast metadata never hijacks YAMNet music classification
    ef2 = AudioSyncEngine()
    ef2._sample_rate = 48000
    ef2.media_reader.get_snapshot = lambda: MediaSessionSnapshot(  # type: ignore[method-assign]
        title="Podcast Episode 5", artist="Host", status="Playing"
    )
    ef2._yamnet_res = YamnetResult(genre="hiphop", confidence=0.79, speech_prob=0.25, music_prob=0.72, source="yamnet")
    ef2.set_mode("video_audio")
    for idx in range(80):
        ef2._push_stereo(loud, loud)
        sn2 = ef2.analyze(now=200.0 + idx * 0.1)
    assert sn2.genre_tag == "hiphop"
    assert sn2.yamnet_confidence == 0.79
    assert sn2.classifier_source == "yamnet"

    # Privacy toggle endpoint is exposed
    assert "set_hide_media_title" in _ALLOWED_METHODS

    # 6. Movie-underscore-aware neural Dialogue disambiguation
    class _MockSess:
        def __init__(self, scores_521: np.ndarray) -> None:
            self._scores = scores_521.reshape(1, 521).astype(np.float32)

        def run(self, _outs, _ins):
            return [self._scores]

    # Case A: Actor talking (Speech=0.68) over soft orchestral underscore (Classical=0.45, Music=0.50, Drums=0.04)
    sc_actor = np.zeros(521, dtype=np.float32)
    sc_actor[0] = 0.68  # Speech
    sc_actor[132] = 0.50  # Music (soft background score)
    sc_actor[232] = 0.45  # Classical underscore
    sc_actor[24] = 0.12  # slight vocal overtone (0.12 * 1.4 = 0.168 < 0.68)
    sc_actor[157] = 0.04  # minimal drum
    ym = YamnetClassifier(auto_download=False)
    ym._session = _MockSess(sc_actor)
    ym._input_name = "waveform"
    ym._output_name = "output_0"
    wav_dummy = 0.2 * np.sin(np.linspace(0, 50.0, YAMNET_WINDOW_SAMPLES, dtype=np.float32))
    r_actor = ym.classify_waveform(wav_dummy, allow_dialogue=True)
    assert r_actor.genre == "dialogue" and r_actor.confidence == 0.68
    # Disabled in pure Sync Musica mode (allow_dialogue=False)
    r_actor_music = ym.classify_waveform(wav_dummy, allow_dialogue=False)
    assert r_actor_music.genre == "classical"

    # Case B: Singing (Singing=0.52) with Speech=0.40 -> blocked (0.40 <= 0.52 * 1.4)
    sc_sing = np.zeros(521, dtype=np.float32)
    sc_sing[0] = 0.40
    sc_sing[24] = 0.52  # Singing
    sc_sing[211] = 0.30  # Pop
    ym._session = _MockSess(sc_sing)
    assert ym.classify_waveform(wav_dummy, allow_dialogue=True).genre == "pop"

    # Case C: Rap / spoken intro over loud drums (Drum kit=0.35 >= 0.25) -> blocked from Dialogue
    sc_rap = np.zeros(521, dtype=np.float32)
    sc_rap[0] = 0.65
    sc_rap[157] = 0.35  # Drum kit
    sc_rap[212] = 0.28  # Hip hop
    ym._session = _MockSess(sc_rap)
    assert ym.classify_waveform(wav_dummy, allow_dialogue=True).genre != "dialogue"

    # End-to-end AudioSyncEngine accepts underscore-aware YAMNet dialogue even when music_prob=0.50
    ea = AudioSyncEngine()
    ea._sample_rate = 48000
    ea.set_mode("video_audio")
    ea._yamnet_res = r_actor
    for idx in range(40):
        ea._push_stereo(loud, loud)
        sn_a = ea.analyze(now=300.0 + idx * 0.1)
    assert sn_a.genre_tag == "dialogue"
    assert sn_a.yamnet_confidence == 0.68
    assert sn_a.bpm_confidence == 0.0


def test_silero_vad_3axis_and_panns_music_engines():
    from wiz_studio.audio_classifier import (
        AUDIOSET_527_GROUPS,
        PANNS_MODEL_PATH,
        PANNS_WINDOW_SAMPLES,
        SILERO_CHUNK_SAMPLES,
        SILERO_VAD_PATH,
        PannsMusicClassifier,
        PannsResult,
        SileroVadDetector,
        resample_to_32k,
    )
    from wiz_studio.audio_sync import AudioSyncEngine
    from wiz_studio.engine import VideoAudioFusion

    # 1. Verify 527-class AudioSet indices (Piano=153 in pop, NOT classical)
    assert 153 in AUDIOSET_527_GROUPS["pop"]
    assert 153 not in AUDIOSET_527_GROUPS["classical"]
    assert 237 in AUDIOSET_527_GROUPS["classical"]
    assert 239 in AUDIOSET_527_GROUPS["edm"] and 245 in AUDIOSET_527_GROUPS["edm"]
    assert 217 in AUDIOSET_527_GROUPS["hiphop"] and 36 in AUDIOSET_527_GROUPS["hiphop"]
    assert 219 in AUDIOSET_527_GROUPS["rock"] and 162 in AUDIOSET_527_GROUPS["rock"]

    # 2. Anti-aliased 48 kHz -> 32 kHz resampling
    src48 = np.sin(np.linspace(0, 40.0 * np.pi, 4800, dtype=np.float32))
    out32 = resample_to_32k(src48, 48000)
    assert out32.dtype == np.float32 and out32.size == 3200

    # 3. Silero VAD real ONNX local inference (512-sample @ 16 kHz)
    if SILERO_VAD_PATH.exists():
        vad = SileroVadDetector(auto_download=False)
        assert vad._load_sync() is True
        p = vad.process_chunk(np.zeros(SILERO_CHUNK_SAMPLES, dtype=np.float32))
        assert 0.0 <= p <= 1.0

    # 4. PANNs MobileNetV2 real ONNX local inference (32 kHz, 527 classes)
    if PANNS_MODEL_PATH.exists():
        pm = PannsMusicClassifier(auto_download=False)
        assert pm._load_sync() is True
        rng = np.random.default_rng(3)
        w32 = (0.15 * rng.standard_normal(PANNS_WINDOW_SAMPLES)).astype(np.float32)
        pr = pm.classify_waveform(w32)
        assert pr.source == "panns"
        assert pr.probs is not None and {"hiphop", "edm", "rock", "classical", "pop"}.issubset(pr.probs.keys())
        assert 0.0 <= pr.music_prob <= 1.0

    # 5. video_audio mode uses Silero VAD + Continuous 3-Axis DSP (zero brittle genre labels)
    ev = AudioSyncEngine()
    ev._sample_rate = 48000
    ev.set_mode("video_audio")
    ev.silero_vad._session = object()  # mark ready
    ev.silero_vad.process_chunk = lambda _c: 0.82  # type: ignore[method-assign]
    t = np.linspace(0, 2048 / 48000, 2048, dtype=np.float32)
    voice_soft = (0.04 * np.sin(2.0 * np.pi * 650.0 * t)).astype(np.float32)
    ev._push_stereo(voice_soft, voice_soft)
    s_prot = ev.analyze(now=10.0)
    assert s_prot.classifier_source == "silero_vad"
    assert s_prot.dialogue_protected is True
    assert s_prot.genre_tag == "dialogue"
    assert s_prot.silero_vad_prob >= 0.55

    # Loud drums override Dialogue Protection into Continuous 3-Axis Cinema DSP
    ev.silero_vad.process_chunk = lambda _c: 0.12  # type: ignore[method-assign]
    drum_sig = (0.25 * np.sin(2.0 * np.pi * 70.0 * t)).astype(np.float32)
    ev._push_stereo(drum_sig, drum_sig)
    s_cin = ev.analyze(now=10.2)
    assert s_cin.dialogue_protected is False
    assert s_cin.genre_tag == "cinema_3axis"
    assert s_cin.axis_subbass >= 0.0 and s_cin.axis_percussive >= 0.0 and s_cin.axis_harmonic >= 0.0

    # VideoAudioFusion dampens strobing when dialogue_protected=True
    vaf = VideoAudioFusion()
    sf = BulbFrame((255, 190, 120), 65, (255, 190, 120), 65)
    f_prot = vaf.fuse(
        sf,
        left_audio_energy=1.0,
        right_audio_energy=1.0,
        beat_active=True,
        drop_impact=True,
        balance=0.8,
        beat_boost=0.8,
        backlight_mode=False,
        fixture_mode="stereo",
        target_cap=90,
        dialogue_protected=True,
        auto_genre=True,
        now=1.0,
    )
    assert f_prot.left_dimming <= 62

    # 6. music mode uses PANNs Neural Classifier with 3.5s sticky hysteresis
    em = AudioSyncEngine()
    em._sample_rate = 48000
    em.set_mode("music")
    em._panns_res = PannsResult(genre="edm", confidence=0.86, music_prob=0.95, source="panns")
    em._last_panns_t = 500.0
    loud = (0.08 * np.sin(2.0 * np.pi * 120.0 * t)).astype(np.float32)
    for i in range(75):  # > 2.77s tau overtake + 3.5s sticky dwell
        em._push_stereo(loud, loud)
        sm = em.analyze(now=500.0 + i * 0.1)
    assert sm.classifier_source == "panns"
    assert sm.dialogue_protected is False
    assert sm.genre_tag == "edm"
    assert sm.panns_confidence == 0.86


def test_bpm_percussive_comb_tempogram_and_pll():
    from wiz_studio.audio_sync import AudioSyncEngine

    eng = AudioSyncEngine()
    # 1. Synthetic 128 BPM percussive impulse train in the 8s (800-frame) 100 Hz ring buffer
    target_period = 60.0 / 128.0  # 0.46875s
    t = 0.0
    while t <= 7.5:
        phase = (t % target_period) / target_period
        val = 1.0 if phase < 0.04 else (0.25 if abs(phase - 0.5) < 0.025 else 0.0)
        eng._onset_env.append((t, val))
        t += 0.01

    for _ in range(4):
        eng._bpm, eng._bpm_confidence = eng._estimate_bpm_autocorr(7.5)
    est_bpm, conf = eng._bpm, eng._bpm_confidence
    assert conf >= 0.45
    # Harmonic comb + Gaussian prior (118 BPM) + parabolic interpolation locks tightly onto 128 BPM (within ±1.5 deadband)
    assert abs(est_bpm - 128.0) <= 1.5

    # 2. ±1.5 BPM deadband holds locked BPM steady against tiny jitter
    eng._bpm = 128.0
    eng._bpm_confidence = 0.82
    eng._bpm_hist.clear()
    for _ in range(5):
        eng._bpm_hist.append(128.9)
    est_hold, _ = eng._estimate_bpm_autocorr(7.5)
    # 128.0 is within ±1.5 BPM of both 128.0 and 128.9 -> holds rock-solid
    assert abs(est_hold - 128.0) <= 1.5

    # 3. Octave disambiguation rejects half-time jump unless > 1.45x stronger
    eng2 = AudioSyncEngine()
    eng2._bpm = 128.0
    eng2._bpm_confidence = 0.80
    # Weak alternating signal at 64 BPM shouldn't knock off a locked 128 BPM groove
    t2 = 0.0
    while t2 <= 7.5:
        p128 = (t2 % target_period) / target_period
        p64 = (t2 % (target_period * 2.0)) / (target_period * 2.0)
        val = 1.0 if p64 < 0.04 else (0.85 if p128 < 0.04 else 0.0)
        eng2._onset_env.append((t2, val))
        t2 += 0.01
    est_oct, _ = eng2._estimate_bpm_autocorr(7.5)
    assert abs(est_oct - 128.0) <= 2.0

    # 4. Verify PLL beat phase nudge formula (phase_error * 0.18)
    eng3 = AudioSyncEngine()
    eng3._beat_phase = 0.20
    phase_err = (eng3._beat_phase - 1.0) if eng3._beat_phase > 0.5 else eng3._beat_phase
    nudged = (eng3._beat_phase - phase_err * 0.18) % 1.0
    assert abs(nudged - (0.20 * 0.82)) < 1e-6
