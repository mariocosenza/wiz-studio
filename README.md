# WiZ Studio

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-Astral-6366F1)](https://docs.astral.sh/uv/)
[![Tauri v2](https://img.shields.io/badge/Tauri-v2-24C8DB?logo=tauri&logoColor=white)](https://v2.tauri.app/)
[![React + Three.js](https://img.shields.io/badge/React%20%2B%20Three.js-60%20FPS%203D-0EA5E9?logo=react&logoColor=white)](https://threejs.org/)
[![CI](https://github.com/your-username/wiz-studio/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![License: GPL v2](https://img.shields.io/badge/License-GPL%20v2-blue.svg)](LICENSE)

> **English** | [Italiano](#italiano)

**100% Local UDP (`port 38899`) Zero-Cloud Lighting Studio** for **WiZ Smart LED A60 E27 RGBW bulbs** (`929003601024`, `8.5W`, `806 lm`, `2200K–6500K`), combining an **Interactive WebGL 3D Room Visualizer**, **Cinema-Grade Optical & Screen Sync**, **Predictive BPM Music DSP**, and **Single-Command `uv run app.py` Launch**.

![WiZ Studio 3D Room Preview](docs/screenshot-main.png)

---

## Why WiZ Studio Is Different

- **Linear-Light Optical & Surface Calibration:**
  - Subtractive tinted/satinated ceiling cover compensation (`G_i = min(T) / T_i` in linear RGB space) + anti-magenta `wiz_a60_curve.json` LUT.
  - 4-slot **Multi-Angle Room Photo Eyedropper** with 4× magnified loupe for independent Left/Right wall, ceiling, and furniture bounce compensation.
  - Strict **WiZ A60 E27 (`8.5W / 806 lm / 2200K–6500K`)** 5-channel RGBCW power-budget normalization, `dimming: 10..100` compliance, and `1%–9%` ultra-low nightlight scaling.

- **Cinema-Grade Screen, Webcam & Phone Camera Sync (*Regia Adattiva*):**
  - **12-Bin Dominant Hue Voting:** Prevents complementary colors (e.g. pink + cyan) from canceling into muddy gray/white while preserving rich dark amber/orange (`L >= 0.04`) and deepening bright pastel colors (`HSV S >= 0.14`, deepening `S = max(S * 1.65, 0.62)`).
  - **Dynamic Glare-Adaptive Brightness & Zero White LEDs:** Automatically pulls pale pastel scenes down into `32%–48%` comfort dimming, boosts deep saturated tones up to `75%–95%`, and locks `"c": 0, "w": 0` under *Evita Bianco Abbagliante*.
  - **Auto-Letterbox, Subtitle & HUD Ignore Masks** with live `16:9` **Zone Campionamento Live** diagram.
  - **Dual-Speed *Regia Adattiva* Easing:** Same-family hues (`ΔHue < 38°`) glide smoothly (`~350ms`); drastic cuts (`ΔHue >= 38°`) snap instantaneously (`~85ms`).
  - **Multi-Source Video:** Switch seamlessly between **PC Monitor (`dxcam` / `mss`)**, **PC / USB Webcam (`cv2`, incl. DroidCam / Iriun / Camo)**, or **Direct Smartphone Browser Camera (`160×90 @ ~15 FPS` over WebSocket)** with `0%–35%` **TV Frame Crop**.

- **Predictive BPM & Drop/Breakdown Audio DSP:**
  - Real-time WASAPI stereo loopback (`pyaudiowpatch` / `sounddevice`) with rolling 3s AGC and spectral flux onset detection (`30–140 Hz` + `1.5–5 kHz`).
  - **Autocorrelation + Comb-Filter BPM Detector (`65–185 BPM`)** with octave-error stabilization, `Tap Tempo`, and `×½ / ×2` controls.
  - **Latency-Compensated Predictive Beat Clock:** Fires Beat 1 downbeats (`+90°..+140°` hue jumps) and Beats 2–4 accents early by each bulb's measured Wi-Fi `delay_ms`.
  - **Song-Section State Machine:** Automatically transitions between **`Breakdown`**, **`Build-Up`**, **`DROP!`** (100% impact flash + `180°` complementary flip + Ping-Pong lock), and **`Cambio Ritmo`** (*Rhythm Shift*).

- **Flexible Multi-Light Topologies & Per-Bulb Latency Alignment:**
  - Works with **1 bulb**, **2 isolated Left/Right directional bulbs (`Stereo`)**, **Unified Group Mode (`1612 lm`)**, or **Alternating Ping-Pong**.
  - **15-sample Rolling Median RTT Profiler** + **Reverse-Delay Dispatch (`slowest → fastest`)** via `asyncio` `loop.call_later()` with `±50ms` manual trim and 1-click **Calibra Latenza Ora** burst calibration.

- **46 Spatial Scenes, Live Weather/Radar & 3-Node Wi-Fi Presence:**
  - 36 dynamic scenes + 10 curated static solid colors (plus custom L/R hex picker).
  - **Open-Meteo** live weather (zero API key), periodic auto-refresh (`5–30 min`), precipitation radar (`mm/h`), **Live Outdoor Temperature** (`SX Real | DX Feels-Like`, Blue → Green → Red transitioning warm above **25°C**), and NOAA **Sun & Moon Cycle**.
  - **3-Node PC + Wi-Fi Spatial Presence Engine** (with automatic **2-Node Ethernet fallback**), live 30s RSSI variance plot, PC media/fullscreen lock, and anti-sleep **Smartphone Digital Room Key** (mDNS `5353/62078` + ARP + TCP SYN + ICMP RTT with 3-miss hysteresis).

- **Mobile LAN QR Remote, Webhooks & Virtual Demo Mode:**
  - Toggle optional LAN remote (`0.0.0.0:8765`, **off by default**) to scan the QR code from any smartphone (lightweight `< 768px` portrait UI).
  - Local REST/Webhook endpoints (`/api/status`, `/api/trigger/power/*`, `/api/trigger/mode/*`, `/api/trigger/scene/*`, `/api/trigger/backlight/*`, `/api/trigger/release`) for Stream Deck & Home Assistant.
  - **Virtual Demo Mode** lets you explore the entire 3D room, scenes, BPM sync, and presence simulator without physical bulbs.

---

## Architecture

```text
+-----------------------------------+       HTTP / 60 FPS WebSocket       +------------------------------------+
|  Tauri v2 Desktop Shell (Rust)    | <---------------------------------> |  Python Backend (uv + FastAPI)     |
|  - Frameless Dark Title Bar       |     127.0.0.1:8765 (LAN opt-in)     |  - Screen / Webcam / Phone Cam     |
|  - Native System Tray & Hotkeys   |     /ws, /ws/phone_cam, /api/*      |  - WASAPI Audio DSP + BPM Clock    |
|  - React 18 + Tailwind + Lucide   |                                     |  - Linear-Light Color Calibration  |
|  - Three.js 60 FPS 3D Room Stage  |                                     |  - 3-Node Presence & Room-Key      |
+-----------------------------------+                                     |  - Open-Meteo Weather & Astro      |
                                                                          +-----------------+------------------+
                                                                                            |
                                                                             Asyncio UDP (Port 38899)
                                                                             Reverse-Delay Aligned Dispatch
                                                                                            |
                                                                          +-----------------v------------------+
                                                                          |  WiZ A60 E27 RGBW Bulbs (Local)    |
                                                                          |  Left (192.168.1.101) | Right (.102)|
                                                                          +------------------------------------+
```

---

## Quick Start (`uv`)

### Prerequisites
- **Python 3.11–3.13** with [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** and **Rust** (for Tauri v2 desktop window)
- In the official **WiZ v2** mobile app, enable **Settings → Security → Allow Local Communication** on both bulbs.

```powershell
# 1. Sync Python environment (includes FastAPI, dxcam, WASAPI audio, OpenCV)
uv sync --dev

# 2. Launch FastAPI backend + Tauri v2 desktop window in a single command
uv run app.py
# (or: uv run main.py)
```

On first launch, `config.json` and `wiz_a60_curve.json` are generated automatically from neutral defaults (`192.168.1.101` / `192.168.1.102`, `Rome, IT`). See [`config.example.json`](config.example.json) and [`wiz_a60_curve.example.json`](wiz_a60_curve.example.json).

### Local HTTP / Webhook Automation API

| Endpoint | Method | Action |
|---|---|---|
| `/api/status` | `GET` | Live state, active mode, calibrated L/R colors, BPM, presence & telemetry |
| `/api/lan_info` | `GET` | Detected LAN IPv4 address, URL, and remote toggle status |
| `/api/trigger/power/{on\|off\|toggle}` | `GET`/`POST` | Turn bulbs on, off, or toggle |
| `/api/trigger/mode/{normal\|screen\|music\|video_audio\|weather\|astro}` | `GET`/`POST` | Switch active lighting mode |
| `/api/trigger/scene/{scene_id}` | `GET`/`POST` | Activate any of the 46 scenes |
| `/api/trigger/backlight/{on\|off}` | `GET`/`POST` | Enable/disable *Backlight Immersivo (Cinema)* |
| `/api/trigger/release` | `GET`/`POST` | Release control back to the WiZ v2 mobile app |

### Tests & Build

```powershell
uv run pytest -v
uv run ruff check .
cd ui && npm ci --legacy-peer-deps && npm run build
```

---

## Italiano

**Studio di illuminazione 100% locale via UDP (`porta 38899`), zero cloud**, progettato per lampadine **WiZ Smart LED A60 E27 RGBW** (`929003601024`, `8.5W`, `806 lm`, `2200K–6500K`), con **Stanza 3D interattiva WebGL (Three.js)**, **calibrazione ottica lineare**, **BPM predittivo** e avvio con un solo comando: **`uv run app.py`**.

### Punti di Forza Ingegneristici

- **Calibrazione Ottica Lineare & Multi-Angolo:** Compensazione sottrattiva per copertura gialla satinata in luce lineare (`sRGB → Linear`), curva anti-magenta `wiz_a60_curve.json`, wizard guidato 3-step e **Contagocce Multi-Angolo da 4 foto** con lente 4× per soffitto, pareti e mobili SX/DX.
- **Sync Schermo, Webcam & Fotocamera Smartphone (*Regia Adattiva*):** Voto dominante su **12 spicchi Hue OKLab** (mantiene ambra scura, arancio e pastelli luminosi `S >= 0.14`), dimming dinamico anti-abbagliamento (`32%–48%` sui pastelli chiari, `75%–95%` sui colori saturi), `c=0 / w=0` forzati sui LED bianchi, transizioni a doppia velocità (`350ms` fluido / `85ms` snap sul taglio scena) e supporto **Webcam PC / USB (DroidCam, Iriun)** + **Fotocamera Smartphone diretta dal browser (`160×90 @ ~15 FPS`)** con ritaglio cornice TV (`0%–35%`).
- **Sync Musica con BPM Predittivo & Stato Struttura Brano:** Loopback audio stereo WASAPI con autocorrelazione + comb-filter (`65–185 BPM`), `Tap Tempo`, `×½ / ×2`, anticipo predittivo compensato sulla latenza Wi-Fi delle lampadine e macchina a stati **`Breakdown → Build-Up → DROP! → Cambio Ritmo`**.
- **Allineamento Latenza Multi-Luce:** Profilo RTT mediano su 15 campioni e invio inverso (`lampadina più lenta per prima`) tramite `loop.call_later()` con trim manuale `±50ms` e calibrazione a raffica.
- **46 Scene (36 Dinamiche + 10 Colori Statici), Meteo/Radar Live & Temperatura `> 25°C`:** Include Open-Meteo (zero API key), aggiornamento automatico configurabile (`5–30 min`), **Temperatura Esterna Live** (*SX Reale / DX Percepita*) e **Ciclo Sole/Luna**.
- **Presenza Spaziale 3-Nodi PC + Wi-Fi & Chiave Digitale Stanza:** Fallback automatico a 2 nodi su Ethernet, grafico RSSI live 30s, blocco media/schermo intero e radar smartphone anti-sleep (mDNS + ARP + TCP SYN + ICMP RTT) con isteresi a 3 cicli.
- **Telecomando Mobile QR, Webhook Locali & Modalità Prova (Demo):** Controllo da smartphone (`< 768px`), endpoint REST per Stream Deck / Home Assistant e simulazione completa 3D senza hardware fisico.

### Avvio Rapido

```powershell
uv sync --dev
uv run app.py
```

> Ricorda di attivare **Impostazioni → Sicurezza → Consenti comunicazione locale** nell'app mobile WiZ v2.

---

## License

Released under the **GNU General Public License v2.0 (`GPL-2.0-only`)** — see [LICENSE](LICENSE).
