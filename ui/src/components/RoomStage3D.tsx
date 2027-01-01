// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { Component, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { Bloom, EffectComposer } from "@react-three/postprocessing";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";
import * as THREE from "three";
import { X } from "lucide-react";
import type { GlassProfile, Lang, LiveState } from "../types";

export type CameraAngle = "front" | "left" | "right" | "ceiling";

type SurfaceId =
  | "shade"
  | "ceiling"
  | "front_wall"
  | "left_wall"
  | "right_wall"
  | "furniture_left"
  | "furniture_right";

interface Props {
  live: LiveState | null;
  lang: Lang;
  profile: GlassProfile | null;
  cameraAngle: CameraAngle;
  pureView: boolean;
  onPatchProfile: (patch: Partial<GlassProfile>) => void;
}

// Angled so the entire ceiling plafoniera sits vertically centered in the open band
// between the top header bar (~11%) and the camera pills above the bottom dock (~50%).
const CAMERA_PRESETS: Record<CameraAngle, { pos: [number, number, number]; target: [number, number, number]; pureTarget: [number, number, number] }> = {
  front: { pos: [0, -0.35, 5.95], target: [0, 1.18, -1.0], pureTarget: [0, 0.72, -1.8] },
  left: { pos: [-4.4, -0.15, 4.55], target: [0.5, 0.85, -2.1], pureTarget: [0.5, 0.45, -2.4] },
  right: { pos: [4.4, -0.15, 4.55], target: [-0.5, 0.85, -2.1], pureTarget: [-0.5, 0.45, -2.4] },
  ceiling: { pos: [0, -0.55, 4.15], target: [0, 1.72, -1.0], pureTarget: [0, 2.55, -1.0] },
};

const SURFACE_META: Record<SurfaceId, { field: keyof GlassProfile; it: string; en: string }> = {
  shade: { field: "tint_hex", it: "Copertura Plafoniera", en: "Fixture Cover" },
  ceiling: { field: "ceiling_hex", it: "Colore Soffitto", en: "Ceiling Color" },
  front_wall: { field: "front_wall_hex", it: "Parete Frontale", en: "Front Wall" },
  left_wall: { field: "wall_left_hex", it: "Parete Sinistra", en: "Left Wall" },
  right_wall: { field: "wall_right_hex", it: "Parete Destra", en: "Right Wall" },
  furniture_left: { field: "furniture_left_hex", it: "Divano SX", en: "Left Sofa" },
  furniture_right: { field: "furniture_right_hex", it: "Scrivania PC DX", en: "Right PC Desk" },
};

/** Generate a crisp high-res procedural "WiZ" logo texture for the A60 thermal neck collar. */
function makeWizLogoTexture(flip180 = false): THREE.CanvasTexture {
  const cvs = document.createElement("canvas");
  cvs.width = 512;
  cvs.height = 192;
  const ctx = cvs.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#F8FAFC";
    ctx.fillRect(0, 0, cvs.width, cvs.height);
    if (flip180) {
      ctx.translate(cvs.width, cvs.height);
      ctx.rotate(Math.PI);
    }
    ctx.fillStyle = "#2563EB";
    ctx.font = "800 84px Inter, Segoe UI, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("WiZ", 128, 98);
    ctx.fillText("WiZ", 384, 98);
  }
  const tex = new THREE.CanvasTexture(cvs);
  tex.wrapS = THREE.RepeatWrapping;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

/** Smooth Gaussian radial sprite texture (eliminates blocky square particles). */
function makeSoftRadialTexture(): THREE.CanvasTexture {
  const size = 64;
  const cvs = document.createElement("canvas");
  cvs.width = size;
  cvs.height = size;
  const ctx = cvs.getContext("2d");
  if (ctx) {
    const grad = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    grad.addColorStop(0.0, "rgba(255,255,255,1.0)");
    grad.addColorStop(0.32, "rgba(255,255,255,0.68)");
    grad.addColorStop(0.68, "rgba(255,255,255,0.16)");
    grad.addColorStop(1.0, "rgba(255,255,255,0.0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);
  }
  const tex = new THREE.CanvasTexture(cvs);
  tex.needsUpdate = true;
  return tex;
}

/** Soft multi-lobe wispy cloud sprite texture (replaces flat overlapping gray ovals). */
function makeCloudTexture(): THREE.CanvasTexture {
  const w = 256;
  const h = 128;
  const cvs = document.createElement("canvas");
  cvs.width = w;
  cvs.height = h;
  const ctx = cvs.getContext("2d");
  if (ctx) {
    const puffs: [number, number, number, number][] = [
      [78, 72, 48, 0.36],
      [126, 56, 58, 0.45],
      [178, 74, 46, 0.34],
      [104, 80, 40, 0.28],
      [152, 78, 42, 0.28],
    ];
    for (const [cx, cy, r, alpha] of puffs) {
      const g = ctx.createRadialGradient(cx, cy, r * 0.08, cx, cy, r);
      g.addColorStop(0, `rgba(255,255,255,${alpha})`);
      g.addColorStop(0.55, `rgba(235,242,255,${alpha * 0.48})`);
      g.addColorStop(1, "rgba(220,232,250,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  const tex = new THREE.CanvasTexture(cvs);
  tex.needsUpdate = true;
  return tex;
}

/** Subtle procedural lunar mare/crater texture for the Moon sphere. */
function makeMoonTexture(): THREE.CanvasTexture {
  const size = 256;
  const cvs = document.createElement("canvas");
  cvs.width = size;
  cvs.height = size;
  const ctx = cvs.getContext("2d");
  if (ctx) {
    ctx.fillStyle = "#DCE2EB";
    ctx.fillRect(0, 0, size, size);
    // Soft darker maria regions
    const maria: [number, number, number, number][] = [
      [88, 92, 42, 0.22],
      [135, 118, 36, 0.18],
      [108, 152, 28, 0.16],
      [165, 86, 26, 0.15],
      [62, 138, 22, 0.14],
    ];
    for (const [cx, cy, r, a] of maria) {
      const g = ctx.createRadialGradient(cx, cy, r * 0.1, cx, cy, r);
      g.addColorStop(0, `rgba(100,112,130,${a})`);
      g.addColorStop(1, "rgba(100,112,130,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
    }
    // Fine subtle craters
    for (let i = 0; i < 28; i++) {
      const cx = ((i * 73) % 220) + 18;
      const cy = ((i * 47) % 200) + 28;
      const r = 4 + (i % 7) * 1.9;
      ctx.fillStyle = `rgba(92,102,118,${0.12 + (i % 3) * 0.04})`;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "rgba(255,255,255,0.18)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.arc(cx - 1, cy - 1, r, 0, Math.PI * 2);
      ctx.stroke();
    }
  }
  const tex = new THREE.CanvasTexture(cvs);
  tex.needsUpdate = true;
  return tex;
}

/** Smooth Atmospheric Gradient Sky Shader behind the panoramic window. */
function makeSkyShaderMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTopColor: { value: new THREE.Color("#0B132B") },
      uMidColor: { value: new THREE.Color("#1E3A5F") },
      uBotColor: { value: new THREE.Color("#2D4669") },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uTopColor;
      uniform vec3 uMidColor;
      uniform vec3 uBotColor;
      varying vec2 vUv;
      void main() {
        vec3 col = mix(uBotColor, uMidColor, smoothstep(0.0, 0.48, vUv.y));
        col = mix(col, uTopColor, smoothstep(0.45, 1.0, vUv.y));
        gl_FragColor = vec4(col, 1.0);
      }
    `,
    depthWrite: false,
  });
}

/** Realistic 64-segment WiZ Smart LED A60 E27 Bulb with centered globe emission. */
const WizA60Bulb: React.FC<{
  position: [number, number, number];
  rotation: [number, number, number];
  color: THREE.Color;
  emissiveBoost: number;
  lightIntensity: number;
  on: boolean;
  logoTex: THREE.CanvasTexture;
}> = ({ position, rotation, color, emissiveBoost, lightIntensity, on, logoTex }) => {
  const globeGeo = useMemo(() => {
    const pts = [
      new THREE.Vector2(0.0, 0.0),
      new THREE.Vector2(0.11, 0.0),
      new THREE.Vector2(0.145, 0.08),
      new THREE.Vector2(0.205, 0.18),
      new THREE.Vector2(0.22, 0.28),
      new THREE.Vector2(0.198, 0.38),
      new THREE.Vector2(0.135, 0.455),
      new THREE.Vector2(0.055, 0.495),
      new THREE.Vector2(0.0, 0.505),
    ];
    return new THREE.LatheGeometry(pts, 64);
  }, []);

  return (
    <group position={position} rotation={rotation}>
      {/* E27 Metallic Edison Screw Base (64 radial segments) */}
      <mesh position={[0, -0.17, 0]}>
        <cylinderGeometry args={[0.084, 0.072, 0.15, 64]} />
        <meshStandardMaterial color="#CBD5E1" roughness={0.22} metalness={0.94} />
      </mesh>
      <mesh position={[0, -0.25, 0]}>
        <cylinderGeometry args={[0.045, 0.025, 0.028, 32]} />
        <meshStandardMaterial color="#334155" roughness={0.4} metalness={0.82} />
      </mesh>

      {/* White Polycarbonate Thermal Collar / Heatsink Neck with upright "WiZ" Logo */}
      <mesh position={[0, -0.04, 0]}>
        <cylinderGeometry args={[0.125, 0.088, 0.135, 64]} />
        <meshStandardMaterial map={logoTex} roughness={0.34} metalness={0.04} />
      </mesh>

      {/* Pear-shaped A60 glass globe glowing directly from within (no stray secondary flares) */}
      <mesh geometry={globeGeo} position={[0, 0.015, 0]}>
        <meshStandardMaterial
          color={on ? color : "#CBD5E1"}
          emissive={on ? color : "#000000"}
          emissiveIntensity={emissiveBoost}
          roughness={0.28}
          metalness={0.0}
          side={THREE.DoubleSide}
          toneMapped={false}
        />
      </mesh>

      {/* Real PointLight anchored strictly at the exact geometric center of the A60 pear globe */}
      <pointLight
        position={[0, 0.268, 0]}
        color={color}
        intensity={on ? lightIntensity : 0}
        distance={14}
        decay={1.65}
      />
    </group>
  );
};

/** Smooth animated camera transitions with strict room interior boundary clamping. */
const CameraRig: React.FC<{ angle: CameraAngle; pureView: boolean }> = ({ angle, pureView }) => {
  const controlsRef = useRef<OrbitControlsImpl | null>(null);
  const { camera } = useThree();
  const goalPos = useRef(new THREE.Vector3(...CAMERA_PRESETS.front.pos));
  const goalTarget = useRef(new THREE.Vector3(...CAMERA_PRESETS.front.target));
  const transitioning = useRef(false);

  useEffect(() => {
    const p = CAMERA_PRESETS[angle];
    goalPos.current.set(...p.pos);
    goalTarget.current.set(...(pureView ? p.pureTarget : p.target));
    transitioning.current = true;
  }, [angle, pureView]);

  useFrame(() => {
    if (transitioning.current && controlsRef.current) {
      camera.position.lerp(goalPos.current, 0.085);
      controlsRef.current.target.lerp(goalTarget.current, 0.085);
      controlsRef.current.update();
      if (
        camera.position.distanceTo(goalPos.current) < 0.03 &&
        controlsRef.current.target.distanceTo(goalTarget.current) < 0.03
      ) {
        transitioning.current = false;
      }
    }
    camera.position.x = Math.max(-6.2, Math.min(6.2, camera.position.x));
    camera.position.y = Math.max(-1.85, Math.min(2.55, camera.position.y));
    camera.position.z = Math.max(-4.6, Math.min(5.95, camera.position.z));
  });

  return (
    <OrbitControls
      ref={controlsRef}
      enableDamping
      dampingFactor={0.07}
      enablePan={false}
      minDistance={2.5}
      maxDistance={7.4}
      minPolarAngle={0.48}
      maxPolarAngle={Math.PI * 0.68}
      minAzimuthAngle={-0.82}
      maxAzimuthAngle={0.82}
      onStart={() => {
        transitioning.current = false;
      }}
    />
  );
};

/** Atmospheric Exterior Sky Gradient, Wispy Clouds & Elongated Rain Streaks outside the panoramic window. */
const ExteriorWindowWeather: React.FC<{ live: LiveState | null; softTex: THREE.CanvasTexture; cloudTex: THREE.CanvasTexture }> = ({
  live,
  softTex,
  cloudTex,
}) => {
  const mode = live?.mode ?? "normal";
  const sceneId = live?.active_scene ?? "";
  const simRadar = sceneId === "live_radar" ? live?.weather.sim_radar_mmh : null;
  const rainRate =
    simRadar !== null && simRadar !== undefined ? simRadar : (live?.weather.rain ?? 0);
  const weatherCode = live?.weather.weather_code ?? 0;
  const cond = live?.weather.cond_key ?? "wx_clear";
  const cloudPct = live?.weather.cloud ?? 0;
  const solarElev = live?.astro.solar_elev ?? 22;
  const isDay =
    live?.weather.is_day !== undefined ? live.weather.is_day === 1 : solarElev > -2;

  const isLiveWxScene =
    mode === "scene" &&
    (sceneId === "live_weather" || sceneId === "live_radar" || sceneId === "combined_env");
  const isRain =
    mode === "scene" &&
    (sceneId === "rain_tokyo" ||
      sceneId === "thunderstorm" ||
      (isLiveWxScene && rainRate > 0.05));
  const isStorm =
    mode === "scene" &&
    (sceneId === "thunderstorm" ||
      (isLiveWxScene &&
        rainRate > 0.05 &&
        (rainRate > 15.0 || (weatherCode >= 95 && weatherCode <= 99))));
  const isSnow =
    mode === "scene" && sceneId === "live_weather" && cond === "wx_snow" && rainRate <= 0.05;
  const isNight =
    isLiveWxScene
      ? !isDay
      : solarElev < -2 || sceneId === "lunar_cycle" || sceneId === "thunderstorm";
  const isCloudy =
    isStorm ||
    isRain ||
    (isLiveWxScene
      ? cloudPct >= 25
      : cond === "wx_overcast" || cond === "wx_partly_cloudy" || cond === "wx_fog" || cloudPct >= 25);
  const isSunny = !isNight && !isStorm && !isRain && cloudPct < 25;

  const rainStreakColor =
    isStorm || rainRate > 15.0
      ? "#D946EF"
      : rainRate >= 8.0
        ? "#EF4444"
        : rainRate >= 3.5
          ? "#F97316"
          : rainRate >= 1.0
            ? "#EAB308"
            : "#10B981";

  const skyMat = useMemo(() => makeSkyShaderMaterial(), []);
  const moonTex = useMemo(() => makeMoonTexture(), []);

  useEffect(() => {
    if (isStorm) {
      skyMat.uniforms.uTopColor.value.set("#0A0F1F");
      skyMat.uniforms.uMidColor.value.set("#15223B");
      skyMat.uniforms.uBotColor.value.set("#23334E");
    } else if (isNight) {
      skyMat.uniforms.uTopColor.value.set("#050B1C");
      skyMat.uniforms.uMidColor.value.set("#0D1B3E");
      skyMat.uniforms.uBotColor.value.set("#1B2D55");
    } else if (solarElev < 12) {
      // Golden/Twilight gradient
      skyMat.uniforms.uTopColor.value.set("#1C254A");
      skyMat.uniforms.uMidColor.value.set("#5B3A66");
      skyMat.uniforms.uBotColor.value.set("#D97A4E");
    } else if (isRain || cond === "wx_overcast") {
      skyMat.uniforms.uTopColor.value.set("#1E293B");
      skyMat.uniforms.uMidColor.value.set("#334155");
      skyMat.uniforms.uBotColor.value.set("#475569");
    } else {
      skyMat.uniforms.uTopColor.value.set("#0D47A1");
      skyMat.uniforms.uMidColor.value.set("#1E88E5");
      skyMat.uniforms.uBotColor.value.set("#7EC8F2");
    }
  }, [skyMat, isStorm, isNight, solarElev, isRain, cond]);

  // Subtle clear-sky starfield visible through window on dry cloudless nights
  const starPos = useMemo(() => {
    const count = 80;
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      arr[i * 3] = -4.6 + Math.random() * 9.2;
      arr[i * 3 + 1] = -0.3 + Math.random() * 2.9;
      arr[i * 3 + 2] = -8.15;
    }
    return arr;
  }, []);

  // Elongated angled rain streak LineSegments (zero square pixels!)
  const maxDrops = 170;
  const dropCount = isStorm ? 165 : Math.max(24, Math.min(maxDrops, Math.round(24 + rainRate * 16)));
  const rainSpeed = isStorm ? 2.1 : Math.min(2.4, 0.78 + rainRate * 0.16);

  const rainSeeds = useMemo(
    () =>
      Array.from({ length: maxDrops }, () => ({
        x: -4.4 + Math.random() * 8.8,
        y: -2.0 + Math.random() * 4.8,
        z: -5.65 - Math.random() * 1.95,
        len: 0.28 + Math.random() * 0.22,
        spd: 3.8 + Math.random() * 2.2,
      })),
    []
  );
  const rainGeo = useMemo(() => {
    const arr = new Float32Array(maxDrops * 2 * 3);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(arr, 3));
    return g;
  }, []);

  // Soft feathery snow sprites
  const snowCount = 95;
  const snowPos = useMemo(() => {
    const arr = new Float32Array(snowCount * 3);
    for (let i = 0; i < snowCount; i++) {
      arr[i * 3] = -4.4 + Math.random() * 8.8;
      arr[i * 3 + 1] = -2.0 + Math.random() * 4.6;
      arr[i * 3 + 2] = -5.65 - Math.random() * 1.95;
    }
    return arr;
  }, []);

  const rainLinesRef = useRef<THREE.LineSegments | null>(null);
  const snowRef = useRef<THREE.Points | null>(null);
  const cloudsRef = useRef<THREE.Group | null>(null);
  const boltRef = useRef<THREE.Line | null>(null);
  const flashLightRef = useRef<THREE.PointLight | null>(null);
  const orbRef = useRef<THREE.Mesh | null>(null);

  const boltGeo = useMemo(() => {
    const pts = [
      new THREE.Vector3(-0.2, 2.4, -7.2),
      new THREE.Vector3(0.15, 1.35, -7.2),
      new THREE.Vector3(-0.55, 0.65, -7.2),
      new THREE.Vector3(0.1, -0.35, -7.2),
      new THREE.Vector3(-0.4, -1.8, -7.2),
    ];
    return new THREE.BufferGeometry().setFromPoints(pts);
  }, []);
  const boltMat = useMemo(() => new THREE.LineBasicMaterial({ color: "#E0F2FE", transparent: true, opacity: 0 }), []);
  const boltObj = useMemo(() => new THREE.Line(boltGeo, boltMat), [boltGeo, boltMat]);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const dt = Math.min(0.05, delta);

    if (rainLinesRef.current && isRain) {
      rainGeo.setDrawRange(0, dropCount * 2);
      const pos = rainGeo.attributes.position as THREE.BufferAttribute;
      const arr = pos.array as Float32Array;
      for (let i = 0; i < dropCount; i++) {
        const d = rainSeeds[i];
        d.y -= dt * d.spd * rainSpeed;
        d.x -= dt * 0.45 * rainSpeed; // realistic angled breeze
        if (d.y < -2.25) {
          d.y = 2.65;
          d.x = -4.2 + Math.random() * 9.0;
        }
        const bi = i * 6;
        arr[bi] = d.x;
        arr[bi + 1] = d.y;
        arr[bi + 2] = d.z;
        arr[bi + 3] = d.x + 0.045;
        arr[bi + 4] = d.y + d.len;
        arr[bi + 5] = d.z;
      }
      pos.needsUpdate = true;
    }

    if (snowRef.current && isSnow) {
      const pos = snowRef.current.geometry.attributes.position as THREE.BufferAttribute;
      const arr = pos.array as Float32Array;
      for (let i = 0; i < snowCount; i++) {
        const idx = i * 3;
        arr[idx + 1] -= dt * (0.55 + (i % 4) * 0.14);
        arr[idx] += Math.sin(t * 1.1 + i) * dt * 0.22;
        if (arr[idx + 1] < -2.1) {
          arr[idx + 1] = 2.55;
          arr[idx] = -4.4 + Math.random() * 8.8;
        }
      }
      pos.needsUpdate = true;
    }

    if (cloudsRef.current && isCloudy) {
      cloudsRef.current.position.x = Math.sin(t * 0.09) * 0.9;
    }

    if (isStorm && boltRef.current && flashLightRef.current) {
      const flash = Math.sin(t * 1.4) > 0.972 || Math.sin(t * 2.9 + 1.1) > 0.986;
      boltMat.opacity = flash ? 1.0 : Math.max(0, boltMat.opacity - dt * 4.2);
      flashLightRef.current.intensity = boltMat.opacity * 44;
      if (flash) boltRef.current.position.x = Math.sin(t * 7.0) > 0 ? -1.4 : 1.8;
    } else if (flashLightRef.current) {
      boltMat.opacity = 0;
      flashLightRef.current.intensity = 0;
    }

    if (orbRef.current) {
      if (isNight) {
        // Raised high into the upper-left / upper-center third of the panoramic window
        orbRef.current.position.set(-1.65, 1.48, -7.85);
      } else {
        const norm = Math.max(0.0, Math.min(1.0, (solarElev + 10) / 70));
        orbRef.current.position.set(-2.6 + norm * 5.2, 0.95 + Math.sin(norm * Math.PI) * 0.95, -7.85);
      }
    }
  });

  return (
    <>
      {/* Smooth Atmospheric Gradient Sky Backdrop */}
      <mesh position={[0, 0.25, -8.35]} material={skyMat}>
        <planeGeometry args={[12.0, 6.4]} />
      </mesh>

      {/* Clear Starry Night Sky (strictly dry & low cloud cover) */}
      {isNight && !isCloudy && !isRain && !isStorm && (
        <points>
          <bufferGeometry>
            <bufferAttribute attach="attributes-position" count={80} array={starPos} itemSize={3} />
          </bufferGeometry>
          <pointsMaterial color="#E2E8F0" size={0.045} transparent opacity={0.85} depthWrite={false} />
        </points>
      )}

      {/* High-res Moon (subtle lunar maria/craters + soft halo) or Sun raised high in window */}
      <group ref={orbRef as any}>
        <mesh>
          <sphereGeometry args={[isNight ? 0.44 : 0.38, 64, 64]} />
          {isNight ? (
            <meshStandardMaterial
              map={moonTex}
              bumpMap={moonTex}
              bumpScale={0.035}
              color="#E2E8F0"
              emissive="#CBD5E1"
              emissiveMap={moonTex}
              emissiveIntensity={0.95}
              roughness={0.9}
              toneMapped={false}
            />
          ) : (
            <meshBasicMaterial color="#FEF08A" toneMapped={false} />
          )}
        </mesh>
        {/* Gentle atmospheric halo around Moon/Sun */}
        <mesh position={[0, 0, -0.05]}>
          <planeGeometry args={[isNight ? 2.4 : 2.1, isNight ? 2.4 : 2.1]} />
          <meshBasicMaterial
            map={softTex}
            color={isNight ? "#CBD5E1" : "#FDE68A"}
            transparent
            opacity={isNight ? 0.28 : 0.32}
            blending={THREE.AdditiveBlending}
            depthWrite={false}
          />
        </mesh>
      </group>

      {/* Soft Layered Wispy Cloud Sprites (replaces flat overlapping gray ovals) */}
      {isCloudy && (
        <group ref={cloudsRef} position={[0, 1.45, -7.3]}>
          {[
            [-2.9, 0.05, 0.0, 4.2, 2.0],
            [-0.7, 0.28, -0.25, 5.2, 2.3],
            [1.9, -0.05, 0.1, 4.6, 2.1],
            [3.2, 0.22, -0.2, 3.8, 1.8],
          ].map(([x, y, z, w, h], i) => (
            <mesh key={i} position={[x, y, z]}>
              <planeGeometry args={[w, h]} />
              <meshBasicMaterial
                map={cloudTex}
                color={isStorm ? "#64748B" : isNight ? "#94A3B8" : "#F1F5F9"}
                transparent
                opacity={isStorm ? 0.55 : isNight ? 0.34 : 0.48}
                depthWrite={false}
              />
            </mesh>
          ))}
        </group>
      )}

      {/* Elongated Angled Rain Streak Lines (strictly disabled when dry <= 0.05 mm/h) */}
      {isRain && (
        <lineSegments ref={rainLinesRef} geometry={rainGeo}>
          <lineBasicMaterial color={rainStreakColor} transparent opacity={isStorm ? 0.72 : 0.58} depthWrite={false} />
        </lineSegments>
      )}

      {/* Soft Feathery Radial Snowflakes */}
      {isSnow && (
        <points ref={snowRef}>
          <bufferGeometry>
            <bufferAttribute attach="attributes-position" count={snowCount} array={snowPos} itemSize={3} />
          </bufferGeometry>
          <pointsMaterial
            map={softTex}
            color="#F8FAFC"
            size={0.14}
            transparent
            opacity={0.85}
            depthWrite={false}
            alphaTest={0.01}
          />
        </points>
      )}

      <primitive ref={boltRef} object={boltObj} visible={isStorm} />
      <pointLight ref={flashLightRef} position={[0, 0.8, -4.4]} color="#DBEAFE" intensity={0} distance={20} decay={1.5} />

      {(isSunny || isNight) && !isRain && (
        <spotLight
          position={[0, 1.9, -5.6]}
          angle={0.78}
          penumbra={1}
          intensity={isSunny ? 26 : 10}
          distance={16}
          decay={1.45}
          color={isSunny ? "#FDE68A" : "#93C5FD"}
        />
      )}
    </>
  );
};

/** Subtle indoor-only floor rings (y=-2.195, open floor space, zero clipping!) & soft radial motes. */
const IndoorEffects3D: React.FC<{ live: LiveState | null; lColor: THREE.Color; rColor: THREE.Color; softTex: THREE.CanvasTexture }> = ({
  live,
  lColor,
  rColor,
  softTex,
}) => {
  const mode = live?.mode ?? "normal";
  const sceneId = live?.active_scene ?? "";
  const isAudio = mode === "audio" || mode === "video_audio";
  const isEmber = mode === "scene" && ["campfire", "antique_candle", "solar_flare"].includes(sceneId);
  const isAuroraMote = mode === "scene" && ["aurora", "cyberpunk", "deep_nebula", "oklab_rainbow"].includes(sceneId);

  const ringLRef = useRef<THREE.Mesh | null>(null);
  const ringRRef = useRef<THREE.Mesh | null>(null);
  const moteRef = useRef<THREE.Points | null>(null);

  const motePos = useMemo(() => {
    const arr = new Float32Array(42 * 3);
    for (let i = 0; i < 42; i++) {
      arr[i * 3] = (Math.random() - 0.5) * 7.2;
      arr[i * 3 + 1] = -1.6 + Math.random() * 3.6;
      arr[i * 3 + 2] = -3.6 + Math.random() * 3.2;
    }
    return arr;
  }, []);

  useFrame((state, delta) => {
    const t = state.clock.elapsedTime;
    const dt = Math.min(0.05, delta);

    if (ringLRef.current && ringRRef.current) {
      const bass = (live?.left_bands?.[1] ?? 0) + (live?.left_bands?.[2] ?? 0);
      const treble = (live?.right_bands?.[12] ?? 0) + (live?.right_bands?.[16] ?? 0);
      const damp = live?.backlight_immersivo ? 0.3 : 1.0;
      const sL = isAudio ? Math.min(1.12, 0.72 + bass * 0.32 * damp) : 0.001;
      const sR = isAudio ? Math.min(1.12, 0.72 + treble * 0.36 * damp) : 0.001;
      ringLRef.current.scale.set(sL, sL, 1);
      ringRRef.current.scale.set(sR, sR, 1);
    }

    if (moteRef.current && (isEmber || isAuroraMote)) {
      const pos = moteRef.current.geometry.attributes.position as THREE.BufferAttribute;
      const arr = pos.array as Float32Array;
      for (let i = 0; i < 42; i++) {
        const idx = i * 3;
        if (isEmber) {
          arr[idx + 1] += dt * (0.65 + (i % 3) * 0.2);
          if (arr[idx + 1] > 2.2) arr[idx + 1] = -1.8;
        } else {
          arr[idx + 1] += Math.sin(t * 0.6 + i) * dt * 0.14;
        }
      }
      pos.needsUpdate = true;
    }
  });

  return (
    <>
      <mesh ref={ringLRef} position={[-1.05, -2.195, -1.25]} rotation={[-Math.PI / 2, 0, 0]} visible={isAudio}>
        <ringGeometry args={[0.34, 0.39, 64]} />
        <meshBasicMaterial color={lColor} transparent opacity={0.55} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} toneMapped={false} />
      </mesh>
      <mesh ref={ringRRef} position={[1.05, -2.195, -1.25]} rotation={[-Math.PI / 2, 0, 0]} visible={isAudio}>
        <ringGeometry args={[0.34, 0.39, 64]} />
        <meshBasicMaterial color={rColor} transparent opacity={0.55} side={THREE.DoubleSide} blending={THREE.AdditiveBlending} toneMapped={false} />
      </mesh>

      {(isEmber || isAuroraMote) && (
        <points ref={moteRef}>
          <bufferGeometry>
            <bufferAttribute attach="attributes-position" count={42} array={motePos} itemSize={3} />
          </bufferGeometry>
          <pointsMaterial
            map={softTex}
            color={isEmber ? "#FBBF24" : lColor.clone().lerp(rColor, 0.5)}
            size={isEmber ? 0.14 : 0.11}
            transparent
            opacity={0.62}
            depthWrite={false}
            alphaTest={0.01}
            blending={THREE.AdditiveBlending}
          />
        </points>
      )}
    </>
  );
};

interface InnerSceneProps {
  live: LiveState | null;
  hovered: SurfaceId | null;
  cameraAngle: CameraAngle;
  pureView: boolean;
  onHover: (id: SurfaceId | null) => void;
  onSelect: (id: SurfaceId) => void;
}

const RectangularRoomScene: React.FC<InnerSceneProps> = ({ live, hovered, cameraAngle, pureView, onHover, onSelect }) => {
  const on = live?.power_on ?? true;
  const lr = live?.left_rgb ?? [251, 191, 36];
  const rr = live?.right_rgb ?? [56, 189, 248];
  const ld = on ? (live?.left_dim ?? 85) : 0;
  const rd = on ? (live?.right_dim ?? 85) : 0;
  const backlightSoft = Boolean(live?.backlight_immersivo && ["screen", "audio", "video_audio"].includes(live?.mode ?? ""));

  const lColor = useMemo(() => new THREE.Color(lr[0] / 255, lr[1] / 255, lr[2] / 255), [lr[0], lr[1], lr[2]]);
  const rColor = useMemo(() => new THREE.Color(rr[0] / 255, rr[1] / 255, rr[2] / 255), [rr[0], rr[1], rr[2]]);
  const logoTexLeft = useMemo(() => makeWizLogoTexture(false), []);
  const logoTexRight = useMemo(() => makeWizLogoTexture(true), []);
  const softTex = useMemo(() => makeSoftRadialTexture(), []);
  const cloudTex = useMemo(() => makeCloudTexture(), []);

  const lSpotRef = useRef<THREE.SpotLight | null>(null);
  const rSpotRef = useRef<THREE.SpotLight | null>(null);
  const lTarget = useMemo(() => new THREE.Object3D(), []);
  const rTarget = useMemo(() => new THREE.Object3D(), []);

  useEffect(() => {
    lTarget.position.set(-4.2, -1.2, -2.6);
    rTarget.position.set(4.2, -1.2, -2.6);
  }, [lTarget, rTarget]);

  useFrame(() => {
    const cineScale = backlightSoft ? 0.65 : 1.0;
    if (lSpotRef.current) {
      lSpotRef.current.color.lerp(lColor, 0.2);
      lSpotRef.current.intensity = on ? (16 + (ld / 100) * 86) * cineScale : 1.0;
    }
    if (rSpotRef.current) {
      rSpotRef.current.color.lerp(rColor, 0.2);
      rSpotRef.current.intensity = on ? (16 + (rd / 100) * 86) * cineScale : 1.0;
    }
  });

  const surfaceHandlers = (id: SurfaceId) => ({
    onPointerOver: (e: ThreeEvent<PointerEvent>) => {
      e.stopPropagation();
      onHover(id);
      document.body.style.cursor = "pointer";
    },
    onPointerOut: () => {
      onHover(null);
      document.body.style.cursor = "default";
    },
    onClick: (e: ThreeEvent<MouseEvent>) => {
      e.stopPropagation();
      onSelect(id);
    },
  });

  const emissiveOf = (id: SurfaceId) => (hovered === id ? "#3B82F6" : "#000000");
  const emInt = (id: SurfaceId) => (hovered === id ? 0.16 : 0);

  const shadeHex = live?.shade_hex ?? "#E0B836";
  const ceilingHex = live?.ceiling_hex ?? "#1E2636";
  const frontHex = live?.front_wall_hex ?? "#232D42";
  const leftHex = live?.wall_left_hex ?? "#263148";
  const rightHex = live?.wall_right_hex ?? "#263148";
  const furnLHex = live?.furniture_left_hex ?? live?.furniture_hex ?? "#3A4458";
  const furnRHex = live?.furniture_right_hex ?? live?.furniture_hex ?? "#2A3242";
  const trimHex = "#111827";

  const cineScale = backlightSoft ? 0.65 : 1.0;
  // Bright direct emissive on pear-shaped A60 globes (2.6 at full dimming)
  const lEmissiveBoost = on ? 2.6 * (0.35 + (ld / 100) * 0.65) * cineScale : 0.0;
  const rEmissiveBoost = on ? 2.6 * (0.35 + (rd / 100) * 0.65) * cineScale : 0.0;
  const lPointInt = (4.5 + (ld / 100) * 16) * cineScale;
  const rPointInt = (4.5 + (rd / 100) * 16) * cineScale;
  const avgShadeGlow = useMemo(() => lColor.clone().lerp(rColor, 0.5), [lColor, rColor]);
  const domeScatter = on ? (0.18 + ((ld + rd) / 200) * 0.34) * cineScale : 0.0;
  const monGlow = avgShadeGlow;

  return (
    <>
      <color attach="background" args={["#070B14"]} />
      <fog attach="fog" args={["#070B14", 14, 27]} />

      <hemisphereLight args={["#475569", "#0F172A", 0.65]} />
      <ambientLight intensity={0.22} color="#CBD5E1" />

      <primitive object={lTarget} />
      <primitive object={rTarget} />

      {/* SpotLights positioned at exact geometric centers of Left & Right WiZ A60 globes */}
      <spotLight
        ref={lSpotRef}
        position={[-0.598, 2.59, -1.0]}
        target={lTarget}
        angle={0.96}
        penumbra={1}
        distance={22}
        decay={1.6}
        intensity={on ? 65 : 1}
        color={lColor}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-bias={-0.0005}
      />
      <spotLight
        ref={rSpotRef}
        position={[0.598, 2.59, -1.0]}
        target={rTarget}
        angle={0.96}
        penumbra={1}
        distance={22}
        decay={1.6}
        intensity={on ? 65 : 1}
        color={rColor}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-bias={-0.0005}
      />

      {/* Back Wall with Panoramic 3-Bay Balcony Window (8.2 wide) */}
      <mesh position={[-5.45, 0.35, -5.2]} receiveShadow {...surfaceHandlers("front_wall")}>
        <planeGeometry args={[2.7, 5.1]} />
        <meshStandardMaterial color={frontHex} roughness={0.82} metalness={0.04} emissive={emissiveOf("front_wall")} emissiveIntensity={emInt("front_wall")} />
      </mesh>
      <mesh position={[5.45, 0.35, -5.2]} receiveShadow {...surfaceHandlers("front_wall")}>
        <planeGeometry args={[2.7, 5.1]} />
        <meshStandardMaterial color={frontHex} roughness={0.82} metalness={0.04} emissive={emissiveOf("front_wall")} emissiveIntensity={emInt("front_wall")} />
      </mesh>
      <mesh position={[0, 2.71, -5.2]} receiveShadow {...surfaceHandlers("front_wall")}>
        <planeGeometry args={[8.2, 0.38]} />
        <meshStandardMaterial color={frontHex} roughness={0.82} metalness={0.04} emissive={emissiveOf("front_wall")} emissiveIntensity={emInt("front_wall")} />
      </mesh>
      <mesh position={[0, -2.16, -5.2]} receiveShadow>
        <planeGeometry args={[8.2, 0.08]} />
        <meshStandardMaterial color={trimHex} roughness={0.5} />
      </mesh>

      {/* Slim Anodized Aluminum Panoramic Balcony Window Frame (3 bays, subtle clear glass) */}
      <group position={[0, 0.2, -5.21]}>
        <mesh position={[-4.1, 0, 0]}><boxGeometry args={[0.09, 4.66, 0.14]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[4.1, 0, 0]}><boxGeometry args={[0.09, 4.66, 0.14]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[0, 2.31, 0]}><boxGeometry args={[8.28, 0.09, 0.14]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[0, -2.31, 0]}><boxGeometry args={[8.28, 0.09, 0.18]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[-1.37, 0, 0]}><boxGeometry args={[0.055, 4.58, 0.09]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[1.37, 0, 0]}><boxGeometry args={[0.055, 4.58, 0.09]} /><meshStandardMaterial color="#1E293B" metalness={0.82} roughness={0.28} /></mesh>
        <mesh position={[0, 0, -0.02]}>
          <planeGeometry args={[8.12, 4.54]} />
          <meshBasicMaterial color="#CBD5E1" transparent opacity={0.035} depthWrite={false} />
        </mesh>
      </group>

      {/* Side Walls, Flat Ceiling, Floor */}
      <mesh position={[-6.8, 0.35, -0.9]} rotation={[0, Math.PI / 2, 0]} receiveShadow {...surfaceHandlers("left_wall")}>
        <planeGeometry args={[8.6, 5.1]} />
        <meshStandardMaterial color={leftHex} roughness={0.82} metalness={0.04} emissive={emissiveOf("left_wall")} emissiveIntensity={emInt("left_wall")} />
      </mesh>
      <mesh position={[6.8, 0.35, -0.9]} rotation={[0, -Math.PI / 2, 0]} receiveShadow {...surfaceHandlers("right_wall")}>
        <planeGeometry args={[8.6, 5.1]} />
        <meshStandardMaterial color={rightHex} roughness={0.82} metalness={0.04} emissive={emissiveOf("right_wall")} emissiveIntensity={emInt("right_wall")} />
      </mesh>
      <mesh position={[0, 2.9, -0.9]} rotation={[Math.PI / 2, 0, 0]} receiveShadow {...surfaceHandlers("ceiling")}>
        <planeGeometry args={[13.6, 8.6]} />
        <meshStandardMaterial color={ceilingHex} roughness={0.86} metalness={0.03} emissive={emissiveOf("ceiling")} emissiveIntensity={emInt("ceiling")} />
      </mesh>
      <mesh position={[0, -2.2, -0.9]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <planeGeometry args={[13.6, 8.6]} />
        <meshStandardMaterial color="#141923" roughness={0.55} metalness={0.14} />
      </mesh>

      {/* Baseboards / Skirting & Crown Molding */}
      <mesh position={[-5.45, -2.09, -5.16]}><boxGeometry args={[2.7, 0.22, 0.08]} /><meshStandardMaterial color={trimHex} roughness={0.6} /></mesh>
      <mesh position={[5.45, -2.09, -5.16]}><boxGeometry args={[2.7, 0.22, 0.08]} /><meshStandardMaterial color={trimHex} roughness={0.6} /></mesh>
      <mesh position={[-6.76, -2.09, -0.9]}><boxGeometry args={[0.08, 0.22, 8.6]} /><meshStandardMaterial color={trimHex} roughness={0.6} /></mesh>
      <mesh position={[6.76, -2.09, -0.9]}><boxGeometry args={[0.08, 0.22, 8.6]} /><meshStandardMaterial color={trimHex} roughness={0.6} /></mesh>
      <mesh position={[0, 2.83, -5.13]}><boxGeometry args={[13.6, 0.14, 0.14]} /><meshStandardMaterial color="#182030" roughness={0.7} /></mesh>
      <mesh position={[-6.73, 2.83, -0.9]}><boxGeometry args={[0.14, 0.14, 8.6]} /><meshStandardMaterial color="#182030" roughness={0.7} /></mesh>
      <mesh position={[6.73, 2.83, -0.9]}><boxGeometry args={[0.14, 0.14, 8.6]} /><meshStandardMaterial color="#182030" roughness={0.7} /></mesh>

      {/* ── Flush Satinated Ceiling Plafoniera (contoured internal baffle + frosted diffuser) ── */}
      <group position={[0, 2.88, -1.0]} {...surfaceHandlers("shade")}>
        {/* Solid opaque matte ceiling mounting base plate (roughness=0.95 prevents bright hotspot pools) */}
        <mesh position={[0, -0.02, 0]}>
          <cylinderGeometry args={[1.32, 1.32, 0.04, 64]} />
          <meshStandardMaterial color="#E2E8F0" roughness={0.95} metalness={0.0} />
        </mesh>

        {/* Central brushed-chrome dual E27 socket block */}
        <mesh position={[0, -0.27, 0]}>
          <boxGeometry args={[0.16, 0.22, 0.3]} />
          <meshStandardMaterial color="#CBD5E1" roughness={0.35} metalness={0.85} />
        </mesh>

        {/* Contoured semi-circular internal divider baffle (radius <= 0.88 * domeRadius, 100% INSIDE dome!) */}
        <mesh
          position={[0, -0.045, 0]}
          rotation={[0, 0, Math.PI / 2]}
          scale={[0.42, 1.0, 0.86]}
        >
          <cylinderGeometry args={[1.14, 1.14, 0.035, 48, 1, false, Math.PI / 2, Math.PI]} />
          <meshStandardMaterial color="#94A3B8" roughness={0.42} metalness={0.72} />
        </mesh>

        <WizA60Bulb
          position={[-0.33, -0.29, 0]}
          rotation={[0, 0, Math.PI / 2]}
          color={lColor}
          emissiveBoost={lEmissiveBoost}
          lightIntensity={lPointInt}
          on={on}
          logoTex={logoTexLeft}
        />
        <WizA60Bulb
          position={[0.33, -0.29, 0]}
          rotation={[0, 0, -Math.PI / 2]}
          color={rColor}
          emissiveBoost={rEmissiveBoost}
          lightIntensity={rPointInt}
          on={on}
          logoTex={logoTexRight}
        />

        {/* Realistic frosted satinated glass diffuser bowl */}
        <mesh position={[0, -0.02, 0]} scale={[1.0, 0.5, 1.0]}>
          <sphereGeometry args={[1.32, 64, 48, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2]} />
          <meshPhysicalMaterial
            color={shadeHex}
            opacity={0.76}
            transparent
            roughness={0.82}
            metalness={0.0}
            transmission={0.08}
            ior={1.48}
            thickness={0.22}
            depthWrite={false}
            emissive={hovered === "shade" ? "#3B82F6" : avgShadeGlow}
            emissiveIntensity={hovered === "shade" ? 0.22 : domeScatter}
            side={THREE.FrontSide}
          />
        </mesh>
      </group>

      {/* Modern Lounge Sofa (Left) */}
      <group position={[-4.25, -2.2, -3.25]} rotation={[0, 0.28, 0]} {...surfaceHandlers("furniture_left")}>
        {[[-1.2, 0.14, 0.52], [1.2, 0.14, 0.52], [-1.2, 0.14, -0.52], [1.2, 0.14, -0.52]].map(([x, y, z], i) => (
          <mesh key={i} position={[x, y, z]} castShadow>
            <cylinderGeometry args={[0.055, 0.04, 0.28, 24]} />
            <meshStandardMaterial color="#6B4F3B" roughness={0.65} />
          </mesh>
        ))}
        <mesh position={[0, 0.36, 0]} castShadow receiveShadow><boxGeometry args={[2.75, 0.24, 1.32]} /><meshStandardMaterial color="#273042" roughness={0.78} /></mesh>
        <mesh position={[-0.62, 0.62, 0.06]} castShadow receiveShadow><boxGeometry args={[1.18, 0.26, 1.12]} /><meshStandardMaterial color={furnLHex} roughness={0.85} emissive={emissiveOf("furniture_left")} emissiveIntensity={emInt("furniture_left")} /></mesh>
        <mesh position={[0.62, 0.62, 0.06]} castShadow receiveShadow><boxGeometry args={[1.18, 0.26, 1.12]} /><meshStandardMaterial color={furnLHex} roughness={0.85} emissive={emissiveOf("furniture_left")} emissiveIntensity={emInt("furniture_left")} /></mesh>
        <mesh position={[0, 1.04, -0.48]} castShadow receiveShadow><boxGeometry args={[2.72, 0.9, 0.34]} /><meshStandardMaterial color={furnLHex} roughness={0.86} emissive={emissiveOf("furniture_left")} emissiveIntensity={emInt("furniture_left")} /></mesh>
        <mesh position={[-1.28, 0.78, 0]} castShadow receiveShadow><boxGeometry args={[0.24, 0.6, 1.26]} /><meshStandardMaterial color={furnLHex} roughness={0.84} emissive={emissiveOf("furniture_left")} emissiveIntensity={emInt("furniture_left")} /></mesh>
        <mesh position={[1.28, 0.78, 0]} castShadow receiveShadow><boxGeometry args={[0.24, 0.6, 1.26]} /><meshStandardMaterial color={furnLHex} roughness={0.84} emissive={emissiveOf("furniture_left")} emissiveIntensity={emInt("furniture_left")} /></mesh>
      </group>

      {/* Stylized PC Desk & Workstation (Right) */}
      <group position={[3.4, -2.2, -3.45]} rotation={[0, -0.22, 0]} {...surfaceHandlers("furniture_right")}>
        {[[-1.5, 0.72, 0.56], [1.5, 0.72, 0.56], [-1.5, 0.72, -0.56], [1.5, 0.72, -0.56]].map(([x, y, z], i) => (
          <mesh key={i} position={[x, y, z]} castShadow>
            <boxGeometry args={[0.09, 1.44, 0.09]} />
            <meshStandardMaterial color="#1F2937" roughness={0.35} metalness={0.78} />
          </mesh>
        ))}
        {/* Desk top surface sits at exact local Y = 1.48 + 0.05 = 1.53 */}
        <mesh position={[0, 1.48, 0]} castShadow receiveShadow><boxGeometry args={[3.4, 0.1, 1.42]} /><meshStandardMaterial color={furnRHex} roughness={0.55} metalness={0.12} emissive={emissiveOf("furniture_right")} emissiveIntensity={emInt("furniture_right")} /></mesh>

        {/* Monitor stand base flush on deskTopY (1.53 + 0.02 = 1.55) */}
        <mesh position={[-0.25, 1.55, -0.44]} castShadow receiveShadow><boxGeometry args={[0.55, 0.04, 0.34]} /><meshStandardMaterial color="#1E293B" roughness={0.35} metalness={0.75} /></mesh>
        <mesh position={[-0.25, 1.81, -0.47]} castShadow><boxGeometry args={[0.1, 0.52, 0.08]} /><meshStandardMaterial color="#334155" roughness={0.3} metalness={0.8} /></mesh>
        <mesh position={[-0.25, 2.13, -0.42]} castShadow><boxGeometry args={[2.06, 1.0, 0.07]} /><meshStandardMaterial color="#0F172A" roughness={0.25} metalness={0.6} /></mesh>
        <mesh position={[-0.25, 2.13, -0.38]}>
          <planeGeometry args={[1.94, 0.88]} />
          <meshStandardMaterial color="#1E293B" emissive={monGlow} emissiveIntensity={on ? (backlightSoft ? 0.16 : 0.28) : 0.02} roughness={0.45} metalness={0.05} />
        </mesh>

        {/* PC tower flush on deskTopY (1.53 + 0.44 = 1.97) */}
        <mesh position={[1.24, 1.97, -0.18]} castShadow receiveShadow><boxGeometry args={[0.46, 0.88, 0.9]} /><meshStandardMaterial color="#181F2E" roughness={0.42} metalness={0.55} /></mesh>
        <mesh position={[1.24, 1.97, 0.28]}><boxGeometry args={[0.04, 0.62, 0.02]} /><meshStandardMaterial color={rColor} emissive={rColor} emissiveIntensity={on ? 1.4 : 0.05} toneMapped={false} /></mesh>

        {/* Mousepad flush on deskTopY (1.53 + 0.0075 = 1.5375 -> top 1.545), keyboard & mouse flush on mousepad */}
        <mesh position={[-0.25, 1.5375, 0.2]} receiveShadow><boxGeometry args={[1.34, 0.015, 0.5]} /><meshStandardMaterial color="#111827" roughness={0.88} /></mesh>
        <mesh position={[-0.36, 1.56, 0.16]} castShadow><boxGeometry args={[0.76, 0.03, 0.24]} /><meshStandardMaterial color="#273244" roughness={0.5} /></mesh>
        <mesh position={[0.24, 1.5625, 0.16]} castShadow><boxGeometry args={[0.14, 0.035, 0.2]} /><meshStandardMaterial color="#334155" roughness={0.45} /></mesh>

        <group position={[-0.25, 0, 1.1]} rotation={[0, 0.1, 0]}>
          <mesh position={[0, 0.06, 0]}><cylinderGeometry args={[0.42, 0.5, 0.055, 5]} /><meshStandardMaterial color="#1F2937" roughness={0.4} metalness={0.75} /></mesh>
          <mesh position={[0, 0.46, 0]}><cylinderGeometry args={[0.06, 0.06, 0.78, 24]} /><meshStandardMaterial color="#334155" roughness={0.3} metalness={0.85} /></mesh>
          <mesh position={[0, 0.9, 0]} castShadow receiveShadow><boxGeometry args={[0.84, 0.14, 0.8]} /><meshStandardMaterial color="#232E42" roughness={0.8} /></mesh>
          <mesh position={[0, 1.46, 0.34]} castShadow receiveShadow><boxGeometry args={[0.76, 1.0, 0.14]} /><meshStandardMaterial color="#232E42" roughness={0.8} /></mesh>
        </group>
      </group>

      <ExteriorWindowWeather live={live} softTex={softTex} cloudTex={cloudTex} />
      <IndoorEffects3D live={live} lColor={lColor} rColor={rColor} softTex={softTex} />
      <CameraRig angle={cameraAngle} pureView={pureView} />

      <EffectComposer multisampling={4}>
        <Bloom mipmapBlur luminanceThreshold={0.95} intensity={0.4} radius={0.62} />
      </EffectComposer>
    </>
  );
};

class WebGLErrorBoundary extends Component<{ children: React.ReactNode; fallback: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

export const RoomStage3D: React.FC<Props> = ({ live, lang, profile, cameraAngle, pureView, onPatchProfile }) => {
  const [hovered, setHovered] = useState<SurfaceId | null>(null);
  const [selected, setSelected] = useState<SurfaceId | null>(null);
  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth < 768 : false
  );

  useEffect(() => {
    const onResize = () => setIsMobile(window.innerWidth < 768);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const on = live?.power_on ?? true;
  const lr = live?.left_rgb ?? [251, 191, 36];
  const rr = live?.right_rgb ?? [56, 189, 248];

  // Battery-friendly dual-aura backdrop on mobile portrait viewports (< 768px)
  if (isMobile) {
    return (
      <div
        className="fixed inset-0 z-0"
        style={{
          background: `radial-gradient(ellipse 85% 65% at 15% 10%, rgba(${lr[0]},${lr[1]},${lr[2]},${on ? 0.34 : 0.05}), transparent 70%),
                       radial-gradient(ellipse 85% 65% at 85% 10%, rgba(${rr[0]},${rr[1]},${rr[2]},${on ? 0.34 : 0.05}), transparent 70%), #070B14`,
        }}
      />
    );
  }
  const selectedMeta = selected ? SURFACE_META[selected] : null;
  const currentHex =
    selectedMeta && profile
      ? String(profile[selectedMeta.field] ?? profile.furniture_hex ?? "#FFFFFF")
      : "#FFFFFF";

  const cssFallback = (
    <div
      className="fixed inset-0 -z-10"
      style={{
        background: `radial-gradient(ellipse 65% 85% at 30% 10%, rgba(${lr[0]},${lr[1]},${lr[2]},${on ? 0.35 : 0.05}), transparent 68%),
                     radial-gradient(ellipse 65% 85% at 70% 10%, rgba(${rr[0]},${rr[1]},${rr[2]},${on ? 0.35 : 0.05}), transparent 68%), #070B14`,
      }}
    />
  );

  return (
    <>
      <div className="fixed inset-0 z-0">
        <WebGLErrorBoundary fallback={cssFallback}>
          <Canvas
            shadows="soft"
            dpr={[1, 2]}
            onPointerMissed={() => setSelected(null)}
            camera={{ position: CAMERA_PRESETS.front.pos, fov: 48, near: 0.1, far: 50 }}
            gl={{
              antialias: true,
              powerPreference: "high-performance",
              toneMapping: THREE.ACESFilmicToneMapping,
              toneMappingExposure: 1.1,
            }}
          >
            <RectangularRoomScene
              live={live}
              hovered={hovered}
              cameraAngle={cameraAngle}
              pureView={pureView}
              onHover={setHovered}
              onSelect={setSelected}
            />
          </Canvas>
        </WebGLErrorBoundary>
      </div>

      {hovered && !selected && (
        <div className="pointer-events-none fixed left-1/2 top-[132px] z-30 -translate-x-1/2 rounded-full bg-slate-950/75 px-4 py-1.5 text-[11px] font-semibold text-slate-100 shadow-xl backdrop-blur-xl">
          {lang === "it" ? `Clicca per calibrare: ${SURFACE_META[hovered].it}` : `Click to calibrate: ${SURFACE_META[hovered].en}`}
        </div>
      )}

      {/* Positioned cleanly in middle open viewport (top-[136px]) well below header pill */}
      {selected && selectedMeta && (
        <div
          onClick={(e) => e.stopPropagation()}
          onPointerDown={(e) => e.stopPropagation()}
          className="pointer-events-auto fixed left-1/2 top-[136px] z-50 flex -translate-x-1/2 items-center gap-3 rounded-full bg-slate-900/95 px-4 py-2.5 shadow-[0_20px_48px_rgba(0,0,0,0.72)] ring-1 ring-white/20 backdrop-blur-2xl"
        >
          <span className="text-xs font-bold text-slate-100">
            {lang === "it" ? selectedMeta.it : selectedMeta.en}
          </span>
          <input
            type="color"
            value={currentHex}
            onChange={(e) => {
              const hex = e.target.value;
              if (selected === "shade") {
                onPatchProfile({ tint_hex: hex, preset: "Custom" });
              } else {
                onPatchProfile({ [selectedMeta.field]: hex } as Partial<GlassProfile>);
              }
            }}
          />
          <span className="font-mono text-[11px] text-slate-300">{currentHex.toUpperCase()}</span>
          <button
            type="button"
            aria-label="Close"
            onClick={(e) => {
              e.stopPropagation();
              setSelected(null);
            }}
            className="pointer-events-auto flex h-7 w-7 cursor-pointer items-center justify-center rounded-full bg-white/15 text-slate-100 transition hover:bg-rose-500/80"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}
    </>
  );
};
