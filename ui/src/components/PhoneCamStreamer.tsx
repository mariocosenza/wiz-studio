// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useEffect, useRef, useState } from "react";
import { Camera, CameraOff } from "lucide-react";
import { callApi, PHONE_CAM_WS_URL } from "../api";
import type { Lang } from "../types";

interface Props {
  lang: Lang;
  activeRemote?: boolean;
}

/** Streams rear smartphone camera (160x90 JPEG @ ~15 FPS) over WebSocket to screen_sync.py. */
export const PhoneCamStreamer: React.FC<Props> = ({ lang, activeRemote }) => {
  const isIt = lang === "it";
  const [streaming, setStreaming] = useState(false);
  const [fps, setFps] = useState(0);
  const [err, setErr] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<number | null>(null);
  const framesSent = useRef(0);

  const stop = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        // ignore
      }
      wsRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (videoRef.current) videoRef.current.srcObject = null;
    setStreaming(false);
    setFps(0);
  };

  useEffect(() => () => stop(), []);

  useEffect(() => {
    if (!streaming) return;
    const iv = window.setInterval(() => {
      setFps(framesSent.current);
      framesSent.current = 0;
    }, 1000);
    return () => window.clearInterval(iv);
  }, [streaming]);

  const start = async () => {
    setErr("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setErr(
        isIt
          ? "Fotocamera browser non disponibile (usa HTTPS/localhost o app LAN compatibile)."
          : "Browser camera API unavailable (requires HTTPS/localhost or compatible LAN context)."
      );
      return;
    }
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 320 }, height: { ideal: 180 } },
        audio: false,
      });
      streamRef.current = media;
      if (videoRef.current) {
        videoRef.current.srcObject = media;
        await videoRef.current.play();
      }
      await callApi("set_screen_options", { video_source: "phone_cam" });
      const ws = new WebSocket(PHONE_CAM_WS_URL);
      wsRef.current = ws;
      setStreaming(true);

      timerRef.current = window.setInterval(() => {
        const v = videoRef.current;
        const c = canvasRef.current;
        if (!v || !c || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
        const ctx = c.getContext("2d");
        if (!ctx || v.readyState < 2) return;
        ctx.drawImage(v, 0, 0, 160, 90);
        c.toBlob(
          (blob) => {
            if (blob && wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
              wsRef.current.send(blob);
              framesSent.current += 1;
            }
          },
          "image/jpeg",
          0.65
        );
      }, 66);
    } catch (e: any) {
      stop();
      setErr(e?.message || (isIt ? "Accesso fotocamera negato." : "Camera permission denied."));
    }
  };

  return (
    <div className="glass-tile flex flex-wrap items-center justify-between gap-3 p-2.5 text-xs">
      <div className="flex items-center gap-2.5">
        <canvas ref={canvasRef} width={160} height={90} className="hidden" />
        <video
          ref={videoRef}
          playsInline
          muted
          className={`h-11 w-20 rounded-lg border border-white/15 bg-slate-950 object-cover ${streaming ? "block" : "hidden"}`}
        />
        <div className="flex flex-col gap-0.5">
          <span className="font-bold text-slate-100">
            {isIt ? "Fotocamera Smartphone Diretta (160×90 • ~15 FPS)" : "Direct Phone Camera (160×90 • ~15 FPS)"}
          </span>
          <span className="text-[10.5px] text-slate-300">
            {err
              ? err
              : streaming
                ? isIt
                  ? `Streaming attivo • ${fps} FPS verso PC`
                  : `Streaming active • ${fps} FPS to PC`
                : activeRemote
                  ? isIt
                    ? "Ricezione feed live dallo smartphone attiva"
                    : "Receiving live feed from smartphone"
                  : isIt
                    ? "Apri l'interfaccia LAN dallo smartphone e punta la fotocamera alla TV."
                    : "Open the LAN UI on your phone and point the rear camera at the TV."}
          </span>
        </div>
      </div>

      <button
        type="button"
        data-tip="scr_phone_cam"
        onClick={() => (streaming ? stop() : start())}
        className={
          streaming
            ? "inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-rose-500 to-red-600 px-3.5 py-1.5 text-[11px] font-bold text-white shadow"
            : "studio-btn-primary !px-3.5 !py-1.5 !text-[11px]"
        }
      >
        {streaming ? <CameraOff className="h-3.5 w-3.5" /> : <Camera className="h-3.5 w-3.5" />}
        {streaming
          ? isIt
            ? "Ferma Fotocamera TV"
            : "Stop TV Camera"
          : isIt
            ? "Usa Fotocamera per Sync TV"
            : "Use Camera for TV Sync"}
      </button>
    </div>
  );
};
