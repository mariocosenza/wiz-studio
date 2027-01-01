# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2027 WiZ Studio Contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; version 2 of the License only.

"""Pure-Python astronomical Sun & Moon cycle engine (NOAA solar + Meeus lunar equations)."""

from __future__ import annotations

import datetime
import math
from dataclasses import dataclass

from .color_engine import kelvin_to_rgb255, lerp_rgb_oklab
from .scenes import BulbFrame


@dataclass
class AstroSnapshot:
    timestamp: datetime.datetime
    solar_elevation_deg: float
    solar_azimuth_deg: float
    sunrise_str: str
    sunset_str: str
    lunar_illumination_pct: float
    lunar_age_days: float
    lunar_phase_key: str
    lunar_altitude_deg: float
    is_daylight: bool
    is_golden_hour: bool
    is_blue_hour: bool


def _to_utc(dt: datetime.datetime | None) -> datetime.datetime:
    if dt is None:
        return datetime.datetime.now(datetime.timezone.utc)
    if dt.tzinfo is None:
        local_tz = datetime.datetime.now().astimezone().tzinfo
        return dt.replace(tzinfo=local_tz).astimezone(datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def solar_position(
    lat: float,
    lon: float,
    dt: datetime.datetime | None = None,
) -> tuple[float, float]:
    """Return (elevation_deg, azimuth_deg) using NOAA simplified equations."""
    utc = _to_utc(dt)
    day_of_year = utc.timetuple().tm_yday
    hour_utc = utc.hour + utc.minute / 60.0 + utc.second / 3600.0

    gamma = (2.0 * math.pi / 365.0) * (day_of_year - 1 + (hour_utc - 12.0) / 24.0)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    true_solar_time = (hour_utc * 60.0 + eqtime + 4.0 * lon) % 1440.0
    hour_angle_deg = (true_solar_time / 4.0) - 180.0
    ha = math.radians(hour_angle_deg)
    lat_rad = math.radians(lat)

    cos_zenith = math.sin(lat_rad) * math.sin(decl) + math.cos(lat_rad) * math.cos(decl) * math.cos(ha)
    cos_zenith = max(-1.0, min(1.0, cos_zenith))
    zenith = math.acos(cos_zenith)
    elev = 90.0 - math.degrees(zenith)

    # Azimuth clockwise from North (0=N, 90=E, 180=S, 270=W)
    sin_z = max(1e-6, math.sin(zenith))
    cos_az = (math.sin(decl) - math.sin(lat_rad) * cos_zenith) / (math.cos(lat_rad) * sin_z + 1e-9)
    cos_az = max(-1.0, min(1.0, cos_az))
    az = math.degrees(math.acos(cos_az))
    if hour_angle_deg > 0:
        az = 360.0 - az
    return elev, az


def solar_elevation_deg(lat: float, lon: float, dt: datetime.datetime | None = None) -> float:
    return solar_position(lat, lon, dt)[0]


def sunrise_sunset_times(
    lat: float,
    lon: float,
    dt: datetime.datetime | None = None,
) -> tuple[str, str]:
    """Compute approximate local sunrise and sunset times ('HH:MM', 'HH:MM')."""
    local_dt = dt or datetime.datetime.now().astimezone()
    if local_dt.tzinfo is None:
        local_dt = local_dt.replace(tzinfo=datetime.datetime.now().astimezone().tzinfo)
    utc_offset_h = (local_dt.utcoffset() or datetime.timedelta(0)).total_seconds() / 3600.0
    day_of_year = local_dt.timetuple().tm_yday

    gamma = (2.0 * math.pi / 365.0) * (day_of_year - 1)
    eqtime = 229.18 * (
        0.000075
        + 0.001868 * math.cos(gamma)
        - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma)
        - 0.040849 * math.sin(2 * gamma)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(gamma)
        + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma)
        + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma)
        + 0.00148 * math.sin(3 * gamma)
    )
    lat_rad = math.radians(lat)
    zenith_rad = math.radians(90.833)
    cos_ha = math.cos(zenith_rad) / max(1e-6, math.cos(lat_rad) * math.cos(decl)) - math.tan(lat_rad) * math.tan(decl)
    if cos_ha > 1.0:
        return ("--:--", "--:--")  # polar night
    if cos_ha < -1.0:
        return ("00:00", "23:59")  # midnight sun

    ha_deg = math.degrees(math.acos(cos_ha))
    sr_min = 720.0 - 4.0 * (lon + ha_deg) - eqtime + utc_offset_h * 60.0
    ss_min = 720.0 - 4.0 * (lon - ha_deg) - eqtime + utc_offset_h * 60.0

    def _fmt(mins: float) -> str:
        m = int(round(mins)) % 1440
        return f"{m // 60:02d}:{m % 60:02d}"

    return (_fmt(sr_min), _fmt(ss_min))


def lunar_phase(dt: datetime.datetime | None = None) -> tuple[float, float, str]:
    """Return (illumination_pct 0..100, age_days 0..29.53, phase_key)."""
    utc = _to_utc(dt)
    # Synodic month calculation referenced to known New Moon: 2000-01-06 18:14 UTC
    ref = datetime.datetime(2000, 1, 6, 18, 14, 0, tzinfo=datetime.timezone.utc)
    days = (utc - ref).total_seconds() / 86400.0
    synodic = 29.530588853
    age = days % synodic
    phase_frac = age / synodic
    illum = 0.5 * (1.0 - math.cos(2.0 * math.pi * phase_frac)) * 100.0

    if age < 1.85 or age >= 27.68:
        key = "moon_new"
    elif age < 5.54:
        key = "moon_waxing_crescent"
    elif age < 9.23:
        key = "moon_first_quarter"
    elif age < 12.92:
        key = "moon_waxing_gibbous"
    elif age < 16.61:
        key = "moon_full"
    elif age < 20.30:
        key = "moon_waning_gibbous"
    elif age < 23.99:
        key = "moon_last_quarter"
    else:
        key = "moon_waning_crescent"
    return (round(illum, 1), round(age, 2), key)


def lunar_altitude_deg(
    lat: float,
    lon: float,
    dt: datetime.datetime | None = None,
) -> float:
    """Approximate lunar altitude in degrees (simplified opposition offset from sun)."""
    utc = _to_utc(dt)
    _illum, age, _key = lunar_phase(utc)
    # Moon lags sun by ~12.19 deg per day (~0.812 hours/day)
    lag_hours = (age / 29.530588853) * 24.0
    pseudo_dt = utc - datetime.timedelta(hours=lag_hours)
    return solar_elevation_deg(lat, lon, pseudo_dt)


def compute_astro_snapshot(
    lat: float,
    lon: float,
    dt: datetime.datetime | None = None,
) -> AstroSnapshot:
    local_dt = dt or datetime.datetime.now().astimezone()
    elev, az = solar_position(lat, lon, local_dt)
    sr, ss = sunrise_sunset_times(lat, lon, local_dt)
    illum, age, pkey = lunar_phase(local_dt)
    moon_alt = lunar_altitude_deg(lat, lon, local_dt)
    return AstroSnapshot(
        timestamp=local_dt,
        solar_elevation_deg=round(elev, 1),
        solar_azimuth_deg=round(az, 1),
        sunrise_str=sr,
        sunset_str=ss,
        lunar_illumination_pct=illum,
        lunar_age_days=age,
        lunar_phase_key=pkey,
        lunar_altitude_deg=round(moon_alt, 1),
        is_daylight=elev > 0.0,
        is_golden_hour=-2.0 <= elev <= 8.0,
        is_blue_hour=-10.0 <= elev < -2.0,
    )


def sample_solar_frame(snap: AstroSnapshot, t: float) -> BulbFrame:
    """Sun Cycle lighting with Left/Right azimuth bias across the room."""
    elev = snap.solar_elevation_deg
    if elev <= -12.0:
        # Deep night moonlight hint scaled by actual lunar phase
        illum_f = snap.lunar_illumination_pct / 100.0
        l_rgb = lerp_rgb_oklab((14, 24, 62), (76, 108, 170), illum_f)
        r_rgb = lerp_rgb_oklab((18, 28, 68), (88, 122, 185), illum_f)
        dim = int(round(16 + 26 * illum_f))
        return BulbFrame(l_rgb, dim, r_rgb, dim)
    if elev <= -2.0:
        # Pre-dawn / nautical twilight blue hour
        u = (elev + 12.0) / 10.0
        base = lerp_rgb_oklab((22, 42, 118), (64, 96, 182), u)
        accent = lerp_rgb_oklab((44, 34, 110), (195, 112, 92), u * 0.65)
        dim = int(round(24 + u * 26))
        bias = 0.0 if snap.solar_azimuth_deg < 180.0 else 1.0
        return BulbFrame(accent, dim, base, dim) if bias < 0.5 else BulbFrame(base, dim, accent, dim)
    if elev <= 10.0:
        # Sunrise / sunset golden hour warm coral-gold vs cooler sky opposite side
        u = (elev + 2.0) / 12.0
        sun_side = lerp_rgb_oklab((255, 104, 68), (255, 206, 148), u)
        sky_side = lerp_rgb_oklab((78, 108, 188), (208, 224, 250), u)
        dim = int(round(50 + u * 35))
        if snap.solar_azimuth_deg < 180.0:
            # Morning sun from East (Left bias)
            return BulbFrame(sun_side, dim, sky_side, max(35, dim - 10))
        return BulbFrame(sky_side, max(35, dim - 10), sun_side, dim)

    # Full daylight -> crisp neutral anti-magenta white (5000K..6000K)
    u = min(1.0, (elev - 10.0) / 45.0)
    kelvin = 4500.0 + u * 1500.0
    base = kelvin_to_rgb255(kelvin)
    dim = int(round(85 + 15 * u))
    drift = 0.04 * math.sin(t * 0.08)
    l_rgb = lerp_rgb_oklab(base, kelvin_to_rgb255(kelvin + 250), 0.1 + drift)
    r_rgb = lerp_rgb_oklab(base, kelvin_to_rgb255(kelvin - 250), 0.1 - drift)
    return BulbFrame(l_rgb, dim, r_rgb, dim)


def sample_lunar_frame(snap: AstroSnapshot, t: float) -> BulbFrame:
    """Moon Cycle lighting scaling brightness with lunar illumination (15%..65%)."""
    illum_f = max(0.0, min(1.0, snap.lunar_illumination_pct / 100.0))
    alt_factor = 1.0 if snap.lunar_altitude_deg > 0 else 0.55
    # 15% dim silvery-indigo on crescent nights -> 65% luminous cool moonlight on Full Moon
    base_dim = (15.0 + 50.0 * illum_f) * alt_factor
    shimmer_l = 0.5 + 0.5 * math.sin(t * 0.35)
    shimmer_r = 0.5 + 0.5 * math.sin(t * 0.35 + 1.85)
    c_dark = (22, 34, 86)
    c_silver = (165, 198, 255)
    l_rgb = lerp_rgb_oklab(c_dark, c_silver, 0.25 + 0.65 * illum_f * (0.85 + 0.15 * shimmer_l))
    r_rgb = lerp_rgb_oklab(c_dark, c_silver, 0.25 + 0.65 * illum_f * (0.85 + 0.15 * shimmer_r))
    l_dim = int(round(max(15, min(65, base_dim + 4 * (shimmer_l - 0.5)))))
    r_dim = int(round(max(15, min(65, base_dim + 4 * (shimmer_r - 0.5)))))
    return BulbFrame(l_rgb, l_dim, r_rgb, r_dim)


def sample_twilight_frame(snap: AstroSnapshot, t: float) -> BulbFrame:
    """Tracks civil/nautical golden & blue hour transitions smoothly."""
    elev = snap.solar_elevation_deg
    wave = 0.5 + 0.5 * math.sin(t * 0.22)
    if elev >= 8.0:
        # Bright crisp morning/afternoon hint
        l_rgb = lerp_rgb_oklab((170, 212, 255), (255, 224, 178), 0.35 + 0.15 * wave)
        r_rgb = lerp_rgb_oklab((140, 192, 255), (255, 212, 162), 0.25 + 0.15 * (1 - wave))
        return BulbFrame(l_rgb, 82, r_rgb, 78)
    if elev >= -2.0:
        # Golden hour
        l_rgb = lerp_rgb_oklab((255, 128, 62), (255, 188, 92), wave)
        r_rgb = lerp_rgb_oklab((112, 76, 168), (222, 108, 122), 1.0 - wave * 0.6)
        return BulbFrame(l_rgb, 76, r_rgb, 62)
    # Blue hour / twilight
    l_rgb = lerp_rgb_oklab((26, 56, 148), (64, 92, 195), wave)
    r_rgb = lerp_rgb_oklab((48, 36, 128), (118, 68, 162), 1.0 - wave * 0.5)
    return BulbFrame(l_rgb, 48, r_rgb, 42)
