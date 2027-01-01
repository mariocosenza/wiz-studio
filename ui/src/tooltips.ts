// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import type { Lang } from "./types";

export interface TipEntry {
  title: string;
  desc: string;
  badge?: string;
  shortcut?: string;
}

export const TOOLTIPS: Record<string, Record<Lang, TipEntry>> = {
  // ── Top Bar & Global Controls ──────────────────────────────────────────
  status_left: {
    it: { title: "Lampadina Sinistra", desc: "Stato di connessione locale UDP della lampadina che illumina il lato sinistro della stanza.", badge: "Canale SX" },
    en: { title: "Left Bulb", desc: "Local UDP connection status for the bulb illuminating the left half of the room.", badge: "Left Channel" },
  },
  status_right: {
    it: { title: "Lampadina Destra", desc: "Stato di connessione locale UDP della lampadina che illumina il lato destro della stanza.", badge: "Canale DX" },
    en: { title: "Right Bulb", desc: "Local UDP connection status for the bulb illuminating the right half of the room.", badge: "Right Channel" },
  },
  demo_mode: {
    it: { title: "Modalità Prova (Demo Virtuale)", desc: "Simula due lampadine WiZ A60 virtuali senza inviare traffico UDP. Ideale per testare tutte le 46 scene senza hardware.", badge: "Zero Rete" },
    en: { title: "Virtual Demo Mode", desc: "Simulates two responsive virtual WiZ A60 bulbs with zero UDP traffic. Explore all 46 scenes without hardware.", badge: "No Hardware" },
  },
  min_tray_close: {
    it: { title: "Riduci nella System Tray", desc: "Alla chiusura della finestra mantiene attive in background le sincronizzazioni (Schermo, Musica, Meteo, Timer).", badge: "Background" },
    en: { title: "Minimize to Tray on Close", desc: "Closing the window hides it to the System Tray while keeping Screen, Music, Weather, and Timer loops active.", badge: "Background" },
  },
  min_tray: {
    it: { title: "Nascondi nella Tray", desc: "Riduce subito WiZ Studio nell'icona vicino all'orologio di Windows senza fermare le luci.", badge: "System Tray" },
    en: { title: "Hide to Tray", desc: "Immediately hides WiZ Studio to the system tray icon without stopping active lighting modes.", badge: "System Tray" },
  },
  win_min: {
    it: { title: "Riduci a icona", desc: "Riduce la finestra sulla barra delle applicazioni." },
    en: { title: "Minimize", desc: "Minimizes the window to the taskbar." },
  },
  win_max: {
    it: { title: "Ingrandisci / Ripristina", desc: "Alterna tra finestra a tutto schermo e dimensione normale." },
    en: { title: "Maximize / Restore", desc: "Toggles between maximized and normal window size." },
  },
  win_close: {
    it: { title: "Chiudi", desc: "Riduce nella System Tray (se attivo) oppure chiude l'applicazione." },
    en: { title: "Close", desc: "Hides to System Tray (when enabled) or exits the app." },
  },
  lang_toggle: {
    it: { title: "Lingua Interfaccia", desc: "Alterna istantaneamente tutta l'interfaccia, i tooltip e i nomi delle scene tra Italiano e Inglese.", badge: "IT / EN" },
    en: { title: "Interface Language", desc: "Instantly switches all UI labels, tooltips, and scene descriptions between Italian and English.", badge: "IT / EN" },
  },
  power_toggle: {
    it: { title: "Accendi / Spegni Luci", desc: "Invia il comando di accensione o spegnimento immediato a entrambe le lampadine WiZ.", badge: "Master Power", shortcut: "Ctrl+Alt+O" },
    en: { title: "Power Toggle", desc: "Sends an immediate on/off command to both WiZ bulbs simultaneously.", badge: "Master Power", shortcut: "Ctrl+Alt+O" },
  },
  release_wiz: {
    it: { title: "Rilascia Controllo a WiZ", desc: "Chiude il socket UDP e ferma tutti i cicli in background così l'app mobile WiZ v2, Alexa o Google Home riprendono subito il controllo.", badge: "Handover Pulito" },
    en: { title: "Release Control to WiZ", desc: "Closes the UDP socket and pauses polling so the official WiZ v2 app, Alexa, or Google Home regain immediate control.", badge: "Clean Handover" },
  },
  pure_view: {
    it: { title: "Vista Pura (Nascondi UI)", desc: "Nasconde i pannelli inferiori per ammirare e ruotare liberamente la stanza 3D e la plafoniera WiZ A60.", badge: "3D Focus" },
    en: { title: "Pure View (Hide UI)", desc: "Collapses the lower glass controls so you can freely orbit and inspect the full 3D room.", badge: "3D Focus" },
  },
  cam_front: {
    it: { title: "Vista Frontale", desc: "Inquadra la stanza frontalmente con entrambe le lampadine WiZ A60 visibili dentro la plafoniera.", badge: "Camera 3D" },
    en: { title: "Front View", desc: "Frames the room straight-on with both WiZ A60 bulbs clearly visible inside the ceiling fixture.", badge: "3D Camera" },
  },
  cam_left: {
    it: { title: "Angolo Sinistro", desc: "Ruota la camera verso il lato sinistro per ispezionare il divano e il fascio della lampadina SX.", badge: "Camera 3D" },
    en: { title: "Left Angle", desc: "Orbits left to inspect the sofa and the Left bulb's wall wash.", badge: "3D Camera" },
  },
  cam_right: {
    it: { title: "Angolo Destro", desc: "Ruota la camera verso il lato destro per ispezionare la scrivania PC e il fascio della lampadina DX.", badge: "Camera 3D" },
    en: { title: "Right Angle", desc: "Orbits right to inspect the PC desk setup and the Right bulb's wall wash.", badge: "3D Camera" },
  },
  cam_ceiling: {
    it: { title: "Vista Soffitto", desc: "Avvicina l'inquadratura alla plafoniera satinata per controllare i colori reali dei due bulbi WiZ A60.", badge: "Macro Plafoniera" },
    en: { title: "Ceiling View", desc: "Focuses closely on the satinated ceiling dome to inspect both WiZ A60 bulbs.", badge: "Fixture Macro" },
  },
  fm_stereo: {
    it: { title: "Luci Separate (SX / DX)", desc: "Le due lampadine operano in totale isolamento senza mescolare i colori sui due lati della stanza.", badge: "SX + DX Indipendenti" },
    en: { title: "Separate Lights (L / R)", desc: "Both bulbs operate independently with zero color cross-bleed across the two halves of the room.", badge: "L + R Independent" },
  },
  fm_unified: {
    it: { title: "Luci Unite (Potenza Massima)", desc: "Entrambe le lampadine mostrano lo stesso colore per la massima luminosità combinata attraverso la plafoniera.", badge: "1612 lm Combinati" },
    en: { title: "Unified Power (Max)", desc: "Mirrors identical color on both bulbs for maximum combined output through the frosted cover.", badge: "1612 lm Combined" },
  },
  fm_pingpong: {
    it: { title: "Alternata (Ping-Pong)", desc: "Sposta ritmicamente la luminosità avanti e indietro tra sinistra e destra mantenendo distinti i colori.", badge: "Movimento Spaziale" },
    en: { title: "Alternating (Ping-Pong)", desc: "Smoothly pans brightness back and forth across Left and Right while keeping distinct hues.", badge: "Spatial Pan" },
  },
  preview_calibrated: {
    it: { title: "Anteprima Luce Calibrata", desc: "Mostra il segnale compensato attraverso la curva WiZ A60, la copertura satinata e le pareti della stanza.", badge: "Curva WiZ A60 Attiva" },
    en: { title: "Calibrated Light Preview", desc: "Displays the compensated output routed through the WiZ A60 curve, cover tint, and wall reflections.", badge: "WiZ A60 Curve Active" },
  },
  preview_raw: {
    it: { title: "Anteprima Segnale Grezzo", desc: "Mostra il colore target originale prima della compensazione ottica del vetro giallo.", badge: "Target Originale" },
    en: { title: "Raw Signal Preview", desc: "Shows the original target color before optical yellow-cover compensation.", badge: "Raw Target" },
  },
  max_brightness: {
    it: { title: "Luminosità Massima Globale", desc: "Limita il tetto massimo di luminosità (10%–100%) in tempo reale su tutte le modalità e scene attive.", badge: "Limite Master" },
    en: { title: "Global Max Brightness", desc: "Caps maximum output (10%–100%) globally across every active mode and scene.", badge: "Master Cap" },
  },

  // ── Luce Normale & Colori Statici ──────────────────────────────────────
  nl_neutral_4500: {
    it: { title: "Bianco Puro Neutro (4500K)", desc: "Luce bianca quotidiana bilanciata tramite LED bianco freddo e curva anti-magenta.", badge: "Curva WiZ A60" },
    en: { title: "Pure Neutral White (4500K)", desc: "Clean everyday white balanced with cool-white LEDs and anti-magenta compensation.", badge: "WiZ A60 Curve" },
  },
  nl_daylight_6000: {
    it: { title: "Luce Giorno Focus (6000K)", desc: "Luce fredda nitida ad alta chiarezza per studio, lavoro o concentrazione al PC.", badge: "Focus" },
    en: { title: "Daylight Focus (6000K)", desc: "Crisp cool daylight for studying, working, and high-clarity focus.", badge: "Focus" },
  },
  nl_warm_2700: {
    it: { title: "Bianco Caldo (2700K)", desc: "Classica tonalità calda accogliente ideale per la sera.", badge: "Serale" },
    en: { title: "Warm White (2700K)", desc: "Classic cozy warm tone for relaxed evening lighting.", badge: "Evening" },
  },
  nl_relax_2200: {
    it: { title: "Luce Morbida Relax (2200K)", desc: "Illuminazione tenue antiriflesso al limite caldo nativo delle WiZ A60.", badge: "2200K Minimo" },
    en: { title: "Soft Relax (2200K)", desc: "Low-glare warm glow at the native warm limit of the WiZ A60 emitter.", badge: "2200K Native" },
  },
  nl_night_2000: {
    it: { title: "Luce Notturna (1%)", desc: "Simula luminosità ultra-bassa scalando i canali RGBCW a dimming hardware 10.", badge: "Dimming 10 Scalato" },
    en: { title: "Nightlight (1%)", desc: "Simulates ultra-low 1% output by scaling RGBCW channels down at hardware dimming 10.", badge: "Scaled Dim 10" },
  },
  kelvin: {
    it: { title: "Temperatura Colore", desc: "Regola il punto di bianco tra 2200K (caldo ambrato) e 6500K (bianco diurno), limiti nativi WiZ A60.", badge: "2200K – 6500K" },
    en: { title: "Color Temperature", desc: "Adjusts white balance strictly within the WiZ A60 hardware range (2200K–6500K).", badge: "2200K – 6500K" },
  },
  brightness: {
    it: { title: "Luminosità", desc: "Controlla l'intensità della Luce Normale da 1% equivalente fino a 100% (806 lm per bulbo).", badge: "1% – 100%" },
    en: { title: "Brightness", desc: "Adjusts Normal Light output from 1% equivalent up to 100% (806 lm per bulb).", badge: "1% – 100%" },
  },
  balance_lr: {
    it: { title: "Bilanciamento Sinistra / Destra", desc: "Attenua un lato della stanza rispetto all'altro quando vuoi illuminare solo la scrivania o il divano.", badge: "SX ↔ DX" },
    en: { title: "Left / Right Balance", desc: "Dims one half of the room independently when you only need light on the desk or sofa.", badge: "L ↔ R" },
  },
  activate_normal: {
    it: { title: "Attiva / Ferma Luce Normale", desc: "Applica subito la luce quotidiana calibrata oppure mette in pausa la modalità attiva." },
    en: { title: "Activate / Stop Normal Light", desc: "Applies calibrated everyday lighting or pauses the active output." },
  },
  static_left: {
    it: { title: "Colore Fisso Sinistra", desc: "Scegli un colore solido personalizzato per la lampadina sinistra (passato dalla curva WiZ A60).", badge: "Canale SX" },
    en: { title: "Left Solid Color", desc: "Pick any custom steady hex color for the Left bulb (calibrated through the WiZ A60 curve).", badge: "Left Channel" },
  },
  static_right: {
    it: { title: "Colore Fisso Destra", desc: "Scegli un colore solido personalizzato per la lampadina destra.", badge: "Canale DX" },
    en: { title: "Right Solid Color", desc: "Pick any custom steady hex color for the Right bulb.", badge: "Right Channel" },
  },
  static_copy_lr: {
    it: { title: "Copia SX → DX", desc: "Applica istantaneamente il colore selezionato a sinistra anche alla lampadina destra." },
    en: { title: "Copy L → R", desc: "Immediately copies the Left solid color over to the Right bulb." },
  },
  static_apply: {
    it: { title: "Attiva / Ferma Colore Fisso", desc: "Invia i colori solidi personalizzati alle due lampadine senza animazioni.", badge: "Calibrato" },
    en: { title: "Activate / Stop Solid Color", desc: "Applies your custom solid colors continuously with no animation.", badge: "Calibrated" },
  },

  // ── Sync Schermo, Musica & Video + Audio ───────────────────────────────
  scr_monitor: {
    it: { title: "Seleziona Monitor", desc: "Sceglie lo schermo da acquisire ad alta velocità tramite DXGI (Windows) o mss.", badge: "Sub-5ms" },
    en: { title: "Monitor Selector", desc: "Selects which display to capture via high-speed DXGI (Windows) or mss.", badge: "Sub-5ms" },
  },
  scr_bg_priority: {
    it: { title: "Priorità Sfondo Schermo", desc: "Ignora volti e soggetti al centro dello schermo e campiona i bordi esterni per estendere lo sfondo del film.", badge: "Bordi Esterni" },
    en: { title: "Background Priority", desc: "Ignores centered subjects and favors outer screen borders to extend movie backdrops.", badge: "Outer Edges" },
  },
  scr_int_bright: {
    it: { title: "Profilo Luminoso", desc: "Gamma ampia 45%–100% per il massimo impatto cinematografico e nei giochi.", badge: "45% – 100%" },
    en: { title: "Bright Profile", desc: "Wide 45%–100% range for vivid gaming and dramatic cinema scenes.", badge: "45% – 100%" },
  },
  scr_int_mid: {
    it: { title: "Profilo Medio", desc: "Gamma equilibrata 25%–75% ideale per uso quotidiano serale.", badge: "25% – 75%" },
    en: { title: "Mid Profile", desc: "Balanced 25%–75% range suited for comfortable evening viewing.", badge: "25% – 75%" },
  },
  scr_int_dim: {
    it: { title: "Profilo Soffuso", desc: "Gamma contenuta 15%–40% per film al buio senza abbagliamenti.", badge: "15% – 40%" },
    en: { title: "Dim Profile", desc: "Soft 15%–40% envelope for low-glare dark-room movies.", badge: "15% – 40%" },
  },
  scr_backlight: {
    it: { title: "Backlight Immersivo (Cinema)", desc: "Comfort visivo da sala: luminosità dolce 12%–38%, transizioni lente (~400ms), priorità bordi ≥85% e respiro audio ±8%.", badge: "Cinema Comfort" },
    en: { title: "Immersive Backlight (Cinema)", desc: "Eye-comfort bias lighting: 12%–38% cap, ~400ms smooth easing, ≥85% edge sampling, and gentle ±8% audio breathing.", badge: "Cinema Comfort" },
  },
  scr_anti_white: {
    it: { title: "Evita Bianco Abbagliante", desc: "Impedisce ai riflessi bianchi/beige o ai sottotitoli di lavare la stanza: limita la luminanza (L ≤ 0.68) e potenzia la crominanza OKLab verso la tinta ambientale.", badge: "Anti-Glare OKLab" },
    en: { title: "Avoid Harsh White", desc: "Prevents bright glare, sky haze, or subtitles from flashing white: caps luminance (L ≤ 0.68) and boosts OKLab chroma toward the underlying atmospheric hue.", badge: "OKLab Guard" },
  },
  scr_ignore_mask: {
    it: { title: "Maschera Sottotitoli & HUD", desc: "Esclude automaticamente le zone con sottotitoli bianchi (Cinema) o minimappe/barre azioni (Gaming).", badge: "Zero Flash" },
    en: { title: "Subtitle & HUD Ignore Mask", desc: "Masks out white bottom-center subtitles (Cinema) or corner minimaps/action bars (Gaming).", badge: "Zero Flash" },
  },
  lan_toggle: {
    it: { title: "Accesso Mobile / LAN", desc: "Abilita il binding su 0.0.0.0:8765 per controllare WiZ Studio da smartphone e tablet sulla stessa rete Wi-Fi.", badge: "Sicuro (OFF di default)" },
    en: { title: "Mobile / LAN Access", desc: "Binds the server on 0.0.0.0:8765 so phones and tablets on your Wi-Fi can open the web remote.", badge: "OFF by default" },
  },
  scr_smoothing: {
    it: { title: "Fluidità Transizione", desc: "Smussa i cambi rapidi tra inquadrature per evitare sfarfallii fastidiosi.", badge: "EMA Filter" },
    en: { title: "Transition Smoothing", desc: "Smooths rapid scene cuts to prevent distracting flashes.", badge: "EMA Filter" },
  },
  scr_saturation: {
    it: { title: "Saturazione Colori", desc: "Potenzia la vividezza nello spazio OKLab così le scene cinematografiche non appaiono spente.", badge: "OKLab" },
    en: { title: "Color Saturation", desc: "Boosts vibrancy in OKLab space so movie hues stay rich and cinematic.", badge: "OKLab" },
  },
  scr_autocrop: {
    it: { title: "Ritaglio Bande Nere", desc: "Rileva ed esclude automaticamente le bande nere letterbox/pillarbox di film e video.", badge: "Auto-Crop" },
    en: { title: "Auto-Crop Black Bars", desc: "Automatically detects and ignores movie letterbox/pillarbox black bars.", badge: "Auto-Crop" },
  },
  activate_screen: {
    it: { title: "Sync Schermo Direzionale", desc: "Avvia o ferma la campionatura 50% SX / 50% DX dello schermo.", shortcut: "Ctrl+Alt+S" },
    en: { title: "Directional Screen Sync", desc: "Starts or stops strict 50% Left / 50% Right screen sampling.", shortcut: "Ctrl+Alt+S" },
  },
  aud_device: {
    it: { title: "Dispositivo Loopback", desc: "Sorgente audio di sistema (WASAPI loopback): cattura Spotify, browser e giochi senza API key.", badge: "Zero-Config" },
    en: { title: "Loopback Device", desc: "System audio source (WASAPI loopback) capturing Spotify, browsers, and games with no API keys.", badge: "Zero-Config" },
  },
  aud_mode: {
    it: { title: "Modalità Reattiva", desc: "Scegli tra panoramica stereo SX/DX, divisione bassi/alti o flusso spettrale guidato dall'energia.", badge: "DSP Stereo" },
    en: { title: "Reactive Mode", desc: "Choose stereo L/R panning, bass/treble frequency split, or energy-driven spectral flow.", badge: "Stereo DSP" },
  },
  aud_palette: {
    it: { title: "Palette Colori Musica", desc: "Combinazione cromatica ad alto contrasto attivata dai picchi musicali e dai battiti.", badge: "OKLab Jumps" },
    en: { title: "Music Color Palette", desc: "High-contrast color theme triggered across beat drops and spectral flux onsets.", badge: "OKLab Jumps" },
  },
  aud_punchiness: {
    it: { title: "Reattività / Intensità", desc: "Amplifica lo swing di luminosità sui bassi e sui rullanti (curva esponenziale fino al 100%).", badge: "AGC 3s" },
    en: { title: "Punchiness / Reactivity", desc: "Amplifies brightness swings on bass and snare hits using a dynamic power curve.", badge: "3s AGC" },
  },
  aud_crossover: {
    it: { title: "Soglia Bassi (Hz)", desc: "Imposta la frequenza di separazione tra sub-bassi (SX) e voci/alti (DX) nella modalità Bassi/Alti.", badge: "60 – 260 Hz" },
    en: { title: "Bass Crossover (Hz)", desc: "Sets the cutoff frequency separating sub-bass (Left) from vocals/highs (Right).", badge: "60 – 260 Hz" },
  },
  aud_sensitivity: {
    it: { title: "Sensibilità Spettro", desc: "Regola la risposta delle 32 bande FFT sia sui brani calmi sia sui drop ad alto volume.", badge: "32-Band FFT" },
    en: { title: "Spectrum Sensitivity", desc: "Scales the 32-band FFT analyzer sensitivity for quiet tracks and loud drops.", badge: "32-Band FFT" },
  },
  activate_audio: {
    it: { title: "Sync Musica Stereo", desc: "Avvia o ferma la sincronizzazione musicale reattiva in tempo reale.", shortcut: "Ctrl+Alt+M" },
    en: { title: "Stereo Music Sync", desc: "Starts or stops real-time stereo music reactivity.", shortcut: "Ctrl+Alt+M" },
  },
  hyb_balance: {
    it: { title: "Bilanciamento Video ↔ Audio", desc: "Mescola i colori dello schermo (sinistra) con la pulsazione ritmica della musica (destra).", badge: "Ibrido" },
    en: { title: "Video ↔ Audio Balance", desc: "Blends screen backdrop colors (left) with audio beat energy (right).", badge: "Hybrid" },
  },
  hyb_beat_boost: {
    it: { title: "Boost Flash sui Bassi", desc: "Aggiunge un picco luminoso rapido ad ogni colpo di cassa nei videoclip e concerti.", badge: "Beat Onset" },
    en: { title: "Bass Flash Boost", desc: "Adds a snappy brightness swell on kick-drum hits during concerts and music videos.", badge: "Beat Onset" },
  },
  activate_hybrid: {
    it: { title: "Sync Video + Audio", desc: "Avvia o ferma la modalità combinata schermo + musica." },
    en: { title: "Video + Audio Sync", desc: "Starts or stops combined screen + audio synchronization." },
  },

  // ── Scene Controls ─────────────────────────────────────────────────────
  sc_search: {
    it: { title: "Cerca Scena", desc: "Filtra rapidamente tutte le 46 scene per nome o descrizione." },
    en: { title: "Search Scenes", desc: "Quickly filters all 46 scenes by title or description." },
  },
  sc_speed: {
    it: { title: "Velocità Animazione", desc: "Accelera o rallenta il ritmo delle onde matematiche (da 0.2× a 3.0×)." },
    en: { title: "Animation Speed", desc: "Speeds up or slows down procedural wave generators (0.2×–3.0×)." },
  },
  sc_phase: {
    it: { title: "Sfasamento SX / DX", desc: "Ritarda temporalmente la lampadina destra rispetto alla sinistra per un effetto onda." },
    en: { title: "L / R Phase Offset", desc: "Offsets the Right bulb in time relative to the Left bulb for a traveling wave effect." },
  },
  sc_bright: {
    it: { title: "Luminosità Scene", desc: "Scala l'intensità complessiva della scena attiva senza modificare il limite globale." },
    en: { title: "Scene Brightness", desc: "Scales overall brightness for the active scene within the global cap." },
  },

  // ── Meteo & Astri ──────────────────────────────────────────────────────
  wx_refresh: {
    it: { title: "Aggiorna Meteo Ora", desc: "Interroga subito Open-Meteo per meteo, radar pioggia (mm/h) e temperatura percepita.", badge: "Zero API Key" },
    en: { title: "Refresh Weather Now", desc: "Fetches fresh weather, rain radar (mm/h), and feels-like temperature from Open-Meteo.", badge: "No API Key" },
  },
  wx_interval: {
    it: { title: "Intervallo Aggiornamento Meteo", desc: "Sceglie ogni quanti minuti aggiornare automaticamente meteo e radar anche nella System Tray.", badge: "Auto-Polling" },
    en: { title: "Weather Refresh Interval", desc: "Configures automatic background weather & radar polling interval, even while minimized to tray.", badge: "Auto-Polling" },
  },
  wx_city: {
    it: { title: "Città", desc: "Inserisci una città per ricavare automaticamente latitudine e longitudine via Open-Meteo." },
    en: { title: "City Name", desc: "Enter a city name to automatically geocode latitude and longitude via Open-Meteo." },
  },
  wx_find: {
    it: { title: "Cerca Città", desc: "Risolve le coordinate geografiche e aggiorna subito i dati meteo locali." },
    en: { title: "Find City", desc: "Resolves coordinates and refreshes local weather data immediately." },
  },
  wx_temp_sim: {
    it: { title: "Simula Temperatura", desc: "Testa subito la scala Blu (≤5°C) → Verde (14–21°C) → Rosso (>25°C Caldo) sulle due lampadine e nel 3D.", badge: "Preview Live" },
    en: { title: "Simulate Temperature", desc: "Previews the Blue (≤5°C) → Green (14–21°C) → Red (>25°C Warm) spectrum on both bulbs and 3D room.", badge: "Live Preview" },
  },
  wx_live_temp_btn: {
    it: { title: "Temperatura Esterna Live", desc: "Mostra la temperatura reale a sinistra e la temperatura percepita a destra con respiro dolce.", badge: "SX Reale | DX Percepita" },
    en: { title: "Live Outdoor Temperature", desc: "Displays real temperature Left and feels-like temperature Right with gentle breathing.", badge: "L Real | R Feels" },
  },
  astro_sim: {
    it: { title: "Simula 24h in 30s", desc: "Accelera il ciclo astronomico del sole e della luna per vedere l'intera giornata in 30 secondi.", badge: "Time-Lapse" },
    en: { title: "Simulate 24h in 30s", desc: "Runs a 30-second time-lapse of the full solar and lunar elevation cycle.", badge: "Time-Lapse" },
  },
  astro_scrub: {
    it: { title: "Ora Simulata", desc: "Trascina per saltare a qualsiasi ora del giorno (alba, mezzogiorno, tramonto, notte)." },
    en: { title: "Simulated Hour", desc: "Scrub directly to any hour of the day (sunrise, noon, sunset, night)." },
  },

  // ── Timers ─────────────────────────────────────────────────────────────
  tm_sleep: {
    it: { title: "Timer Spegnimento Graduale", desc: "Attenua e riscalda la luce fino a 2200K / 1% negli ultimi 5 minuti prima di spegnere le lampadine.", badge: "Sleep Fade" },
    en: { title: "Sleep Fade-Out Timer", desc: "Smoothly dims and warms down to 2200K / 1% over the final 5 minutes before powering off.", badge: "Sleep Fade" },
  },
  tm_dur: {
    it: { title: "Timer Durata Scena", desc: "Mantiene la modalità attiva per X minuti e poi passa automaticamente all'azione scelta.", badge: "Auto-Switch" },
    en: { title: "Scene Duration Timer", desc: "Runs the active mode for X minutes, then switches to your chosen follow-up action.", badge: "Auto-Switch" },
  },
  sched_add: {
    it: { title: "Nuova Regola Oraria", desc: "Crea un'automazione giornaliera (es. sveglia alba 07:30 o luce notturna 23:30) salvata in config.json.", badge: "Lun–Dom" },
    en: { title: "Add Schedule Rule", desc: "Creates a persistent daily automation rule (e.g., 07:30 sunrise alarm or 23:30 nightlight).", badge: "Mon–Sun" },
  },

  // ── Calibrazione Ambiente ──────────────────────────────────────────────
  cal_preset: {
    it: { title: "Preset Copertura Plafoniera", desc: "Applica parametri predefiniti in base al vetro/plastica che copre le due lampadine WiZ." },
    en: { title: "Fixture Cover Preset", desc: "Applies optical transmission presets matching your ceiling fixture cover." },
  },
  cal_tint: {
    it: { title: "Colore Copertura", desc: "Scegli la tinta del vetro satinato per calcolare la matrice inversa in luce lineare.", badge: "Linear RGB" },
    en: { title: "Cover Tint Color", desc: "Pick your ceiling cover tint to compute the linear-light inverse chromatic matrix.", badge: "Linear RGB" },
  },
  cal_opacity: {
    it: { title: "Opacità / Diffusione", desc: "Compensa vetri spessi o opachi potenziando gamma e saturazione OKLab." },
    en: { title: "Opacity / Diffusion", desc: "Compensates thick frosted glass with non-linear gamma and OKLab chroma boost." },
  },
  cal_min_floor: {
    it: { title: "Luminosità Minima Visibilità", desc: "Alza il pavimento minimo (10%–60%) così le scene scure attraversano bene il vetro satinato." },
    en: { title: "Minimum Visibility Floor", desc: "Raises the dimming floor (10%–60%) so dark scenes still penetrate thick frosted glass." },
  },
  cal_deep_blue: {
    it: { title: "Compensazione Blu Profondo", desc: "Riduce le perdite residue di Rosso/Verde sui blu saturi evitando sfumature verde-acqua.", badge: "Anti-Teal" },
    en: { title: "Deep Blue Compensation", desc: "Crushes residual Red/Green leakage on saturated blues so they stay rich cobalt.", badge: "Anti-Teal" },
  },
  cal_cw_helper: {
    it: { title: "Aiuto Bianco Freddo (c)", desc: "Usa il LED bianco freddo nativo WiZ sui bianchi/pastelli mantenendo c=0 sui colori puri.", badge: "RGBCW 8.5W" },
    en: { title: "Cool White Helper (c)", desc: "Blends WiZ native cool-white LEDs on whites/pastels while keeping c=0 on saturated hues.", badge: "RGBCW 8.5W" },
  },
  cal_refl_comp: {
    it: { title: "Compensazione Riflesso Pareti", desc: "Corregge separatamente il riflesso della parete/arredo sinistro su SX e destro su DX.", badge: "SX ≠ DX" },
    en: { title: "Wall Reflection Compensation", desc: "Independently compensates Left wall/furniture reflection on Left bulb and Right on Right bulb.", badge: "L ≠ R" },
  },
  cal_pad: {
    it: { title: "Pad Bilanciamento Bianco 2D", desc: "Trascina verso Verde se il bianco appare rosato/magenta, o verso Blu se appare giallastro.", badge: "Anti-Magenta" },
    en: { title: "2D White Balance Pad", desc: "Drag toward Green if white looks pinkish/magenta, or toward Blue if it looks yellowish.", badge: "Anti-Magenta" },
  },
  cal_test_white: {
    it: { title: "Test Bianco Puro", desc: "Proietta bianco puro al 100% su entrambe le lampadine per calibrare a occhio il soffitto." },
    en: { title: "Test Pure White", desc: "Projects 100% pure white to both bulbs so you can tune your ceiling balance by eye." },
  },
  cal_reset_curve: {
    it: { title: "Ripristina Curva", desc: "Riporta wiz_a60_curve.json ai parametri calibrati di default." },
    en: { title: "Reset Curve", desc: "Resets wiz_a60_curve.json back to default WiZ A60 calibration values." },
  },
  cal_wizard: {
    it: { title: "Calibrazione Guidata 3-Step", desc: "Proietta in sequenza Bianco 4500K, Blu Cobalto e Verde Smeraldo salvando i trim nella curva WiZ A60.", badge: "Wizard" },
    en: { title: "3-Step Guided Calibration", desc: "Projects 4500K White, Cobalt Blue, and Emerald Green in sequence and saves trims to wiz_a60_curve.json.", badge: "Wizard" },
  },

  // ── Diagnostica Rete ───────────────────────────────────────────────────
  net_save_ping: {
    it: { title: "Salva IP e Verifica", desc: "Salva i due indirizzi statici in config.json e invia subito una verifica getPilot + getSystemConfig." },
    en: { title: "Save IPs & Check", desc: "Persists both static IPs to config.json and runs an immediate getPilot + getSystemConfig check." },
  },
  net_swap_lr: {
    it: { title: "Inverti Sinistra / Destra", desc: "Scambia gli IP di Lampadina Sinistra e Destra se sono montati invertiti nella plafoniera." },
    en: { title: "Swap Left / Right", desc: "Swaps Left and Right bulb IPs if they are physically reversed in your ceiling fixture." },
  },
  net_ping: {
    it: { title: "Verifica Ora", desc: "Misura latenza RTT (ms), segnale RSSI (dBm) e firmware di entrambe le lampadine." },
    en: { title: "Check Now", desc: "Queries RTT latency (ms), Wi-Fi RSSI (dBm), and firmware version for both bulbs." },
  },
  net_diag: {
    it: { title: "Test Completo 4-Step", desc: "Verifica socket UDP, config hardware, flash orientamento (SX Ciano → DX Magenta → Bianco) e jitter.", badge: "Diagnostica" },
    en: { title: "4-Step Full Test", desc: "Verifies UDP socket, hardware config, orientation flash (Left Cyan → Right Magenta → White), and jitter.", badge: "Diagnostics" },
  },
  net_scan: {
    it: { title: "Scansiona Rete", desc: "Invia un broadcast UDP locale sulla porta 38899 per rilevare tutte le lampadine WiZ connesse.", badge: "UDP 38899" },
    en: { title: "Scan Network", desc: "Broadcasts a local UDP discovery probe on port 38899 to list all WiZ devices on your LAN.", badge: "UDP 38899" },
  },
  net_ip_l: {
    it: { title: "Indirizzo IP Sinistra", desc: "IP statico locale della lampadina WiZ A60 sul lato sinistro della plafoniera." },
    en: { title: "Left Bulb IP", desc: "Local static IP address of the Left WiZ A60 bulb." },
  },
  net_ip_r: {
    it: { title: "Indirizzo IP Destra", desc: "IP statico locale della lampadina WiZ A60 sul lato destro della plafoniera." },
    en: { title: "Right Bulb IP", desc: "Local static IP address of the Right WiZ A60 bulb." },
  },
  net_assign_l: {
    it: { title: "Assegna a Sinistra", desc: "Imposta questo dispositivo rilevato come Lampadina Sinistra e salva in config.json." },
    en: { title: "Assign to Left", desc: "Assigns this discovered bulb as Left Bulb and saves to config.json." },
  },
  net_assign_r: {
    it: { title: "Assegna a Destra", desc: "Imposta questo dispositivo rilevato come Lampadina Destra e salva in config.json." },
    en: { title: "Assign to Right", desc: "Assigns this discovered bulb as Right Bulb and saves to config.json." },
  },
  wx_lat: {
    it: { title: "Latitudine", desc: "Coordinata nord/sud usata per meteo locale, elevazione solare e fasi lunari." },
    en: { title: "Latitude", desc: "North/south coordinate used for local weather, sun elevation, and lunar phases." },
  },
  wx_lon: {
    it: { title: "Longitudine", desc: "Coordinata est/ovest usata per alba, tramonto e meteo locale." },
    en: { title: "Longitude", desc: "East/west coordinate used for sunrise, sunset, and local weather." },
  },
  tm_cancel: {
    it: { title: "Annulla Timer", desc: "Interrompe immediatamente il conto alla rovescia attivo mantenendo lo stato corrente delle luci." },
    en: { title: "Cancel Timer", desc: "Stops the active countdown immediately while keeping current lighting output." },
  },
  cal_ceiling: {
    it: { title: "Colore Soffitto", desc: "Tinta reale del soffitto sopra la plafoniera (riflessa anche nella stanza 3D)." },
    en: { title: "Ceiling Color", desc: "Actual paint tint of your ceiling above the fixture (mirrored in 3D)." },
  },
  cal_front_wall: {
    it: { title: "Parete Frontale", desc: "Tinta della parete di fondo della stanza per una simulazione 3D fedele." },
    en: { title: "Front Wall", desc: "Back wall paint tone for realistic 3D room reflection preview." },
  },
  cal_left_wall: {
    it: { title: "Parete Sinistra", desc: "Tinta della parete sinistra usata per compensare i riflessi su Lampadina Sinistra." },
    en: { title: "Left Wall", desc: "Left wall tint used to compensate reflections for the Left bulb." },
  },
  cal_right_wall: {
    it: { title: "Parete Destra", desc: "Tinta della parete destra usata per compensare i riflessi su Lampadina Destra." },
    en: { title: "Right Wall", desc: "Right wall tint used to compensate reflections for the Right bulb." },
  },
  cal_furn_left: {
    it: { title: "Arredamento SX", desc: "Colore dominante del divano/mobili a sinistra per il calcolo riflessi SX." },
    en: { title: "Left Furniture", desc: "Dominant sofa/furniture tone on the left side for Left bulb reflection balance." },
  },
  cal_furn_right: {
    it: { title: "Arredamento DX", desc: "Colore dominante della scrivania/mobili a destra per il calcolo riflessi DX." },
    en: { title: "Right Furniture", desc: "Dominant desk/furniture tone on the right side for Right bulb reflection balance." },
  },
  cal_photo: {
    it: { title: "Foto Stanza Multi-Angolo", desc: "Carica fino a 4 foto da diverse angolazioni e campiona i colori reali con la lente 4×.", badge: "4 Slot + Lente" },
    en: { title: "Multi-Angle Room Photos", desc: "Upload up to 4 room photos and sample exact surface tones using the 4× loupe.", badge: "4 Slots + Loupe" },
  },
  cal_curve_section: {
    it: { title: "Curva Spettrale WiZ A60 E27", desc: "Espandi per regolare manualmente Ombre (15%), Mezzitoni (50%) e Punto di Bianco (100%).", badge: "8.5W / 806 lm" },
    en: { title: "WiZ A60 E27 Spectral Curve", desc: "Expand to fine-tune Shadows (15%), Midtones (50%), and White Point (100%).", badge: "8.5W / 806 lm" },
  },
  cal_curve_shadow: {
    it: { title: "Curva Ombre (15%)", desc: "Regola la risposta gamma sulle basse luminosità della lampadina WiZ A60." },
    en: { title: "Shadow Curve (15%)", desc: "Adjusts low-level gamma response of the WiZ A60 emitters." },
  },
  cal_curve_mid: {
    it: { title: "Curva Mezzitoni (50%)", desc: "Bilancia la resa di Green/Red/Blue ai livelli intermedi." },
    en: { title: "Midtone Curve (50%)", desc: "Balances Green/Red/Blue response across midtone brightness levels." },
  },
  cal_curve_white: {
    it: { title: "Punto di Bianco (100%)", desc: "Affina il bilanciamento del bianco alla massima potenza (806 lm)." },
    en: { title: "White Point (100%)", desc: "Refines white-point balance at full brightness (806 lm)." },
  },
  cal_exit_test: {
    it: { title: "Esci dal Test", desc: "Termina la proiezione dello swatch di calibrazione e torna a Luce Normale." },
    en: { title: "Exit Calibration Test", desc: "Exits reference swatch projection and returns to Normal Light." },
  },
  static_dim: {
    it: { title: "Luminosità Colore Fisso", desc: "Regola l'intensità luminosa (10%–100%) per i due colori solidi personalizzati." },
    en: { title: "Solid Color Brightness", desc: "Adjusts brightness (10%–100%) for your custom solid colors." },
  },
  photo_upload: {
    it: { title: "Carica Foto Slot", desc: "Seleziona una foto dal PC (JPEG/PNG/WebP) per campionare i colori reali della stanza." },
    en: { title: "Upload Slot Photo", desc: "Select a local room photo (JPEG/PNG/WebP) to sample real surface colors." },
  },
  photo_clear: {
    it: { title: "Rimuovi Foto Slot", desc: "Cancella la foto caricata nello slot selezionato." },
    en: { title: "Clear Slot Photo", desc: "Removes the photo loaded in the current slot." },
  },
  pres_toggle: {
    it: { title: "Rilevamento Presenza Spaziale (3-Nodi)", desc: "Sostituisce SpaceSense di WiZ combinando attività PC/media, radar smartphone Wi-Fi e triangolazione RSSI (PC + Lampadina SX + Lampadina DX).", badge: "Solo Rete Locale" },
    en: { title: "3-Node Spatial Presence Sense", desc: "Replaces WiZ SpaceSense by combining PC/media lock, smartphone Wi-Fi radar, and 3-node RSSI variance (PC + Left + Right bulbs).", badge: "Local Only" },
  },
  pres_media_lock: {
    it: { title: "Blocco Media (Zero Spegnimenti)", desc: "Rileva input tastiera/mouse, app a schermo intero e riproduzione audio per impedire spegnimenti mentre guardi film o lavori." },
    en: { title: "Media Lock (Zero False Offs)", desc: "Monitors keyboard/mouse idle, fullscreen apps, and audio playback so lights never turn off while watching movies or gaming." },
  },
  pres_nodes: {
    it: { title: "Triangolo Wi-Fi 3-Nodi", desc: "Mostra la potenza segnale in dBm rilevata da PC Wi-Fi, Lampadina Sinistra e Lampadina Destra per individuare variazioni da movimento." },
    en: { title: "3-Node Wi-Fi Triangle", desc: "Displays real-time dBm signal strength from your PC Wi-Fi, Left Bulb, and Right Bulb to detect room movement spikes." },
  },
  pres_phone_radar: {
    it: { title: "Radar Arrivo / Partenza Smartphone", desc: "Esegue probe locali ARP/ICMP leggeri per accendere la scena di benvenuto quando rientri sul Wi-Fi di casa." },
    en: { title: "Smartphone Arrival / Departure Radar", desc: "Uses lightweight local ARP/ICMP probes to trigger your welcome scene when your phone rejoins home Wi-Fi." },
  },
  pres_motion_badge: {
    it: { title: "Movimento Rilevato SX / DX", desc: "Si illumina quando un picco di varianza RSSI attraversa il percorso radio sinistro o destro della stanza." },
    en: { title: "Motion Detected L / R", desc: "Pulses when an RSSI variance spike crosses the left or right radio path inside the room." },
  },
  pres_phone_ip: {
    it: { title: "IP Smartphone Locale", desc: "Salvato esclusivamente in config.json locale (mai inviato all'esterno né tracciato in git)." },
    en: { title: "Local Smartphone IP", desc: "Stored strictly in local config.json (never sent externally or tracked in git)." },
  },
  pres_phone_mac: {
    it: { title: "MAC Smartphone (Opzionale)", desc: "Utile se il router assegna un IP dinamico al telefono; abbinato tramite tabella ARP locale." },
    en: { title: "Smartphone MAC (Optional)", desc: "Helpful if your router assigns dynamic IPs; matched via the local OS ARP table." },
  },
  pres_scan: {
    it: { title: "Scansiona Dispositivi Wi-Fi", desc: "Legge la tabella ARP locale per scegliere rapidamente IP e MAC del tuo smartphone con un clic." },
    en: { title: "Scan Wi-Fi Devices", desc: "Reads the local OS ARP cache so you can pick your phone's IP and MAC in one click." },
  },
  pres_sens: {
    it: { title: "Sensibilità Movimento Wi-Fi", desc: "Valori più alti rilevano variazioni RSSI più piccole (soglia fino a 2 dB); valori bassi riducono falsi positivi." },
    en: { title: "Wi-Fi Motion Sensitivity", desc: "Higher values catch subtler RSSI shifts (down to 2 dB); lower values reduce false positives." },
  },
  pres_idle: {
    it: { title: "Timeout Inattività PC", desc: "Minuti senza input PC (5–60 min) prima che il sistema consideri la postazione inattiva." },
    en: { title: "PC Idle Timeout", desc: "Minutes without PC input (5–60 min) before considering the workstation idle." },
  },
  pres_welcome: {
    it: { title: "Azione Arrivo", desc: "Scena o luce normale attivata quando lo smartphone si riconnette al Wi-Fi." },
    en: { title: "Arrival Action", desc: "Scene or normal light triggered when your smartphone reconnects to Wi-Fi." },
  },
  pres_away: {
    it: { title: "Azione Assenza", desc: "Cosa fare quando sia il PC è inattivo sia lo smartphone è fuori dal Wi-Fi." },
    en: { title: "Away Action", desc: "Action taken when both the PC is idle and your phone has left Wi-Fi." },
  },
  pres_night_motion: {
    it: { title: "Luce Notturna su Movimento", desc: "Quando è notte e la stanza è inattiva/vuota, un movimento rilevato accende delicatamente la Luce Notturna 1%." },
    en: { title: "Night Motion Light", desc: "At night when idle/away, detected Wi-Fi motion gently activates the 1% nightlight." },
  },
  pres_sim: {
    it: { title: "Simula Movimento SX / DX", desc: "Inietta un picco RSSI simulato sul grafico live a 2.5 Hz per verificare il rilevamento direzionale Sinistra / Destra anche in Modalità Prova." },
    en: { title: "Simulate Motion L / R", desc: "Injects a simulated RSSI ripple into the live 2.5 Hz graph to test Left / Right motion detection even in Demo Mode." },
  },
  scr_anti_white_strength: {
    it: { title: "Vividezza Colori / Soglia Anti-Bianco", desc: "Controlla la soglia di saturazione HSV (0.25–0.65) prima del voto su 12 spicchi di tonalità. Forza c=0 e w=0 sui LED bianchi per impedire ogni riflesso bianco.", badge: "c=0 • w=0 • S≥65%" },
    en: { title: "Color Vibrancy / Anti-White Strength", desc: "Controls the HSV saturation gate (0.25–0.65) before 12-bin hue voting. Forces c=0 and w=0 on white LEDs so Screen Sync never emits white light.", badge: "c=0 • w=0 • S≥65%" },
  },
  scr_regia_mode: {
    it: { title: "Modalità Regia (Cinema Adattivo)", desc: "Stessa famiglia cromatica (ΔHue < 38°): scivola dolcemente (~900ms) senza flicker. Cambio drastico di atmosfera (ΔHue ≥ 38°): scatta istantaneamente (~90ms) sul taglio scena.", badge: "ΔHue < 38° / ≥ 38°" },
    en: { title: "Adaptive Regia (Cinema)", desc: "Same color family (ΔHue < 38°): ultra-smooth ~900ms glide with zero flicker. Drastic mood/scene cut (ΔHue ≥ 38°): instant ~90ms snap right on the edit.", badge: "ΔHue < 38° / ≥ 38°" },
  },
  scr_mood_badge: {
    it: { title: "Stato Regia Adattiva Live", desc: "Indica se la luce sta scivolando morbidamente nello stesso tono cromatico o se ha appena agganciato un cambio scena netto." },
    en: { title: "Live Adaptive Regia State", desc: "Shows whether lights are gliding smoothly within the same hue family or just snapped to a hard scene cut." },
  },
  pres_room_key: {
    it: { title: "Modalità Chiave Stanza (Prossimità)", desc: "Usa probe multi-protocollo anti-sleep (mDNS 5353/62078 + ARP + TCP SYN + ICMP) con isteresi di 3 cicli per distinguere se lo smartphone è davvero nella stanza o in un'altra stanza.", badge: "Anti-Sleep 5s" },
    en: { title: "Digital Room Key (Proximity)", desc: "Uses anti-sleep multi-protocol probes (mDNS 5353/62078 + ARP + TCP SYN + ICMP) with 3-miss hysteresis to distinguish in-room presence from another room.", badge: "Anti-Sleep 5s" },
  },
  pres_calibrate_room: {
    it: { title: "Calibra Posizione Stanza", desc: "Tenendo lo smartphone in questa stanza, registra la latenza di riferimento locale per riconoscere quando ti allontani." },
    en: { title: "Calibrate Room Position", desc: "Hold your phone inside this room and click to record the baseline RTT used to detect when you leave the room." },
  },
  pres_room_radius: {
    it: { title: "Raggio Stanza", desc: "Scorri verso Stanza Stretta per rilevamento preciso alla scrivania/letto, o verso Tutta la Casa per mantenere le luci attive finché sei sul Wi-Fi." },
    en: { title: "Room Proximity Radius", desc: "Slide toward Tight Room for close proximity tracking, or Whole House to keep lights active anywhere on home Wi-Fi." },
  },
  scr_phone_cam: {
    it: { title: "Usa Fotocamera per Sync TV", desc: "Apre la fotocamera posteriore dal browser dello smartphone (160×90 @ ~15 FPS via WebSocket LAN) e sincronizza i colori della TV senza app aggiuntive." },
    en: { title: "Use Camera for TV Sync", desc: "Streams the phone's rear camera from the LAN browser (160×90 @ ~15 FPS over WebSocket) to sync your TV with zero extra apps." },
  },
  scr_video_source: {
    it: { title: "Sorgente Video Live", desc: "Scegli tra Schermo PC (dxcam/mss), Webcam PC/USB (supporta anche DroidCam, Camo, Iriun) o Fotocamera Smartphone diretta via LAN." },
    en: { title: "Live Video Source", desc: "Switch between PC Monitor (dxcam/mss), PC/USB Webcam (including DroidCam, Camo, Iriun), or direct Phone Browser Camera over LAN." },
  },
  scr_cam_crop: {
    it: { title: "Ritaglio Cornice TV (0%–35%)", desc: "Ritaglia i margini attorno alla TV o proiettore per escludere il muro e campionare esclusivamente lo schermo." },
    en: { title: "TV Frame Crop (0%–35%)", desc: "Crops outer margins around a TV or projector so surrounding walls are ignored and only the screen area is sampled." },
  },
  bpm_pill: {
    it: { title: "Orologio BPM Predittivo (4/4)", desc: "Stima il tempo tramite autocorrelazione + comb-filter (65–185 BPM) e anticipa i battiti in base alla latenza Wi-Fi misurata." },
    en: { title: "Predictive BPM Clock (4/4)", desc: "Estimates tempo via autocorrelation + comb-filter (65–185 BPM) and fires beats early by each bulb's Wi-Fi latency." },
  },
  bpm_tap: {
    it: { title: "Tap Tempo Manuale", desc: "Clicca a ritmo per agganciare immediatamente il BPM desiderato con confidenza elevata." },
    en: { title: "Manual Tap Tempo", desc: "Tap in rhythm to immediately lock the BPM clock with high confidence." },
  },
  bpm_half: {
    it: { title: "Dimezza BPM (×½)", desc: "Passa alla metà del tempo (es. 140 → 70 BPM per brani half-time)." },
    en: { title: "Half-Time BPM (×½)", desc: "Divides the locked tempo in half (e.g. 140 → 70 BPM)." },
  },
  bpm_double: {
    it: { title: "Raddoppia BPM (×2)", desc: "Passa al doppio del tempo (es. 70 → 140 BPM)." },
    en: { title: "Double-Time BPM (×2)", desc: "Doubles the locked tempo (e.g. 70 → 140 BPM)." },
  },
  song_state_badge: {
    it: { title: "Stato Struttura Brano", desc: "Riconosce automaticamente Breakdown, Build-Up, DROP! e Cambio Ritmo per adattare atmosfera ed energia luminosa." },
    en: { title: "Song Section State", desc: "Automatically tracks Breakdown, Build-Up, DROP!, and Rhythm Shift to adapt atmosphere and impact." },
  },
  drop_sensitivity: {
    it: { title: "Sensibilità Drop (0%–100%)", desc: "Controlla la soglia di picco dei sub-bass (30–140 Hz) necessaria per scatenare il flash 100% e lo swap complementare a 180°." },
    en: { title: "Drop Sensitivity (0%–100%)", desc: "Controls how easily a sub-bass surge triggers the 100% impact flash and 180° complementary palette flip." },
  },
  lat_calibrate: {
    it: { title: "Calibra Latenza Ora", desc: "Esegue una raffica di 5 ping per lampadina per calcolare la mediana RTT su 15 campioni e impostare automaticamente l'anticipo della lampadina più lenta." },
    en: { title: "Calibrate Latency Now", desc: "Runs a 5-ping burst per bulb to compute the 15-sample median RTT and auto-align the slower bulb to fire first." },
  },
  lat_trim_l: {
    it: { title: "Trim Manuale Latenza SX (±50ms)", desc: "Regola finemente il ritardo stimato della lampadina sinistra se il firmware risponde leggermente in anticipo o ritardo." },
    en: { title: "Manual Latency Trim L (±50ms)", desc: "Fine-tunes estimated delay for the Left bulb if its firmware transitions slightly ahead or behind." },
  },
  lat_trim_r: {
    it: { title: "Trim Manuale Latenza DX (±50ms)", desc: "Regola finemente il ritardo stimato della lampadina destra se il firmware risponde leggermente in anticipo o ritardo." },
    en: { title: "Manual Latency Trim R (±50ms)", desc: "Fine-tunes estimated delay for the Right bulb if its firmware transitions slightly ahead or behind." },
  },
  pres_sim_key: {
    it: { title: "Simula Arrivo / Uscita Chiave", desc: "Alterna lo stato Chiave Stanza (Nella Stanza → In Casa → Assente) per testare la reazione luminosa in Modalità Prova." },
    en: { title: "Simulate Key Arrival / Away", desc: "Cycles the Digital Room Key state (In Room → In House → Away) to test lighting triggers in Demo Mode." },
  },
};
