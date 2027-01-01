// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React, { useEffect, useRef, useState } from "react";
import { ImagePlus, Pipette, Trash2 } from "lucide-react";
import type { GlassProfile, Lang } from "../types";

type SlotId = "front" | "left" | "right" | "ceiling";

type SurfaceTarget =
  | "tint_hex"
  | "ceiling_hex"
  | "front_wall_hex"
  | "wall_left_hex"
  | "furniture_left_hex"
  | "wall_right_hex"
  | "furniture_right_hex";

interface Props {
  lang: Lang;
  profile: GlassProfile;
  onApplyColor: (patch: Partial<GlassProfile>) => void;
}

const SLOTS: { id: SlotId; it: string; en: string; defaultTarget: SurfaceTarget }[] = [
  { id: "front", it: "Vista Frontale", en: "Front View", defaultTarget: "front_wall_hex" },
  { id: "left", it: "Lato Sinistro", en: "Left Side", defaultTarget: "wall_left_hex" },
  { id: "right", it: "Lato Destro", en: "Right Side", defaultTarget: "wall_right_hex" },
  { id: "ceiling", it: "Dettaglio Plafoniera", en: "Fixture Close-Up", defaultTarget: "tint_hex" },
];

const TARGETS: { key: SurfaceTarget; it: string; en: string }[] = [
  { key: "tint_hex", it: "Copertura Plafoniera", en: "Fixture Cover" },
  { key: "ceiling_hex", it: "Colore Soffitto", en: "Ceiling Color" },
  { key: "front_wall_hex", it: "Parete Frontale", en: "Front Wall" },
  { key: "wall_left_hex", it: "Parete Sinistra", en: "Left Wall" },
  { key: "furniture_left_hex", it: "Arredamento SX", en: "Left Furniture" },
  { key: "wall_right_hex", it: "Parete Destra", en: "Right Wall" },
  { key: "furniture_right_hex", it: "Arredamento DX", en: "Right Furniture" },
];

function toHex(r: number, g: number, b: number): string {
  return `#${[r, g, b].map((v) => Math.max(0, Math.min(255, v)).toString(16).padStart(2, "0")).join("")}`.toUpperCase();
}

export const RoomPhotoEyedropper: React.FC<Props> = ({ lang, profile, onApplyColor }) => {
  const [photos, setPhotos] = useState<Partial<Record<SlotId, string>>>({});
  const [activeSlot, setActiveSlot] = useState<SlotId>("front");
  const [target, setTarget] = useState<SurfaceTarget>("front_wall_hex");
  const [picked, setPicked] = useState<string | null>(null);
  const [loupe, setLoupe] = useState<{ x: number; y: number; hex: string } | null>(null);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const loupeRef = useRef<HTMLCanvasElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const activeDataUrl = photos[activeSlot] ?? null;

  // Redraw active photo onto the sampling canvas when switching thumbnails
  useEffect(() => {
    const cvs = canvasRef.current;
    if (!cvs || !activeDataUrl) return;
    const img = new Image();
    img.onload = () => {
      const maxW = 640;
      const scale = Math.min(1, maxW / img.width);
      cvs.width = Math.max(1, Math.round(img.width * scale));
      cvs.height = Math.max(1, Math.round(img.height * scale));
      const ctx = cvs.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(img, 0, 0, cvs.width, cvs.height);
    };
    img.src = activeDataUrl;
  }, [activeDataUrl]);

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const url = String(reader.result);
      setPhotos((prev) => ({ ...prev, [activeSlot]: url }));
      setPicked(null);
    };
    reader.readAsDataURL(file);
    e.target.value = "";
  };

  const sampleAt = (clientX: number, clientY: number) => {
    const cvs = canvasRef.current;
    if (!cvs || !activeDataUrl) return null;
    const rect = cvs.getBoundingClientRect();
    const cx = Math.max(0, Math.min(cvs.width - 1, Math.floor(((clientX - rect.left) / rect.width) * cvs.width)));
    const cy = Math.max(0, Math.min(cvs.height - 1, Math.floor(((clientY - rect.top) / rect.height) * cvs.height)));
    const ctx = cvs.getContext("2d");
    if (!ctx) return null;
    const data = ctx.getImageData(Math.max(0, cx - 1), Math.max(0, cy - 1), 3, 3).data;
    let r = 0, g = 0, b = 0, n = 0;
    for (let i = 0; i < data.length; i += 4) {
      r += data[i];
      g += data[i + 1];
      b += data[i + 2];
      n++;
    }
    const hex = n > 0 ? toHex(Math.round(r / n), Math.round(g / n), Math.round(b / n)) : "#FFFFFF";
    return { cx, cy, relX: clientX - rect.left, relY: clientY - rect.top, hex };
  };

  const handlePointerMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const s = sampleAt(e.clientX, e.clientY);
    const src = canvasRef.current;
    const lCvs = loupeRef.current;
    if (!s || !src) return;
    setLoupe({ x: s.relX, y: s.relY, hex: s.hex });
    if (lCvs) {
      const lCtx = lCvs.getContext("2d");
      if (lCtx) {
        const size = lCvs.width;
        const patch = 22; // 4× magnified view
        lCtx.imageSmoothingEnabled = false;
        lCtx.clearRect(0, 0, size, size);
        lCtx.drawImage(src, s.cx - patch / 2, s.cy - patch / 2, patch, patch, 0, 0, size, size);
        // Subtle center reticle
        lCtx.strokeStyle = "rgba(255,255,255,0.9)";
        lCtx.lineWidth = 1.5;
        lCtx.strokeRect(size / 2 - 4, size / 2 - 4, 8, 8);
      }
    }
  };

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const s = sampleAt(e.clientX, e.clientY);
    if (!s) return;
    setPicked(s.hex);
    if (target === "tint_hex") {
      onApplyColor({ tint_hex: s.hex, preset: "Custom" });
    } else {
      onApplyColor({ [target]: s.hex } as Partial<GlassProfile>);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-bold text-slate-100">
          <Pipette className="h-4 w-4 text-sky-400" />
          {lang === "it" ? "Calibrazione Multi-Angolo da Foto Stanza (4 Slot + Lente)" : "Multi-Angle Room Photo Calibration (4 Slots + Loupe)"}
        </div>
        <div className="flex items-center gap-2">
          <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={handleFile} />
          <button data-tip="photo_upload" onClick={() => fileRef.current?.click()} className="studio-btn !py-1.5">
            <ImagePlus className="h-3.5 w-3.5" />
            {lang === "it" ? "Carica Foto Slot" : "Upload Slot Photo"}
          </button>
          {activeDataUrl && (
            <button
              data-tip="photo_clear"
              onClick={() => {
                setPhotos((prev) => {
                  const next = { ...prev };
                  delete next[activeSlot];
                  return next;
                });
                setLoupe(null);
              }}
              className="studio-btn !px-2.5 !py-1.5 text-rose-200"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      {/* 4-Slot Multi-Angle Thumbnail Switcher */}
      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
        {SLOTS.map((slot) => {
          const thumb = photos[slot.id];
          const active = activeSlot === slot.id;
          return (
            <button
              key={slot.id}
              data-tip-title={lang === "it" ? slot.it : slot.en}
              data-tip-desc={lang === "it" ? "Seleziona questo angolo fotografico per caricare o campionare le superfici della stanza." : "Select this photo angle slot to upload or sample room surfaces."}
              onClick={() => {
                setActiveSlot(slot.id);
                setTarget(slot.defaultTarget);
                setLoupe(null);
              }}
              className={`group relative flex h-20 flex-col items-center justify-center overflow-hidden rounded-2xl transition-all ${
                active
                  ? "bg-white/[0.12] ring-2 ring-blue-400/80 shadow-[0_0_20px_rgba(59,130,246,0.28)]"
                  : "bg-white/[0.04] hover:bg-white/[0.08]"
              }`}
            >
              {thumb ? (
                <img src={thumb} alt={slot.it} className="absolute inset-0 h-full w-full object-cover opacity-80 transition group-hover:opacity-100" />
              ) : (
                <ImagePlus className="mb-1 h-4 w-4 text-slate-400" />
              )}
              <span className="relative z-10 rounded-full bg-slate-950/65 px-2 py-0.5 text-[10px] font-semibold text-slate-100 backdrop-blur-md">
                {lang === "it" ? slot.it : slot.en}
              </span>
            </button>
          );
        })}
      </div>

      {/* Surface Target Pills */}
      <div className="flex flex-wrap gap-1.5">
        {TARGETS.map((item) => {
          const active = target === item.key;
          const swatch = String(profile[item.key] ?? profile.furniture_hex ?? "#94A3B8");
          return (
            <button
              key={item.key}
              data-tip-title={lang === "it" ? item.it : item.en}
              data-tip-desc={lang === "it" ? "Scegli quale superficie verrà aggiornata al clic sulla foto con la lente 4×." : "Choose which room surface updates when clicking pixels with the 4× loupe."}
              onClick={() => setTarget(item.key)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold transition ${
                active
                  ? "bg-blue-500/30 text-white ring-1 ring-blue-400/80 shadow-[0_0_12px_rgba(59,130,246,0.3)]"
                  : "bg-white/[0.05] text-slate-300 hover:bg-white/[0.1]"
              }`}
            >
              <span className="h-2.5 w-2.5 rounded-full ring-1 ring-white/65" style={{ backgroundColor: swatch }} />
              {lang === "it" ? item.it : item.en}
            </button>
          );
        })}
      </div>

      {/* Interactive Sampling Canvas + Magnified Loupe Lens */}
      <div className={activeDataUrl ? "relative overflow-hidden rounded-[24px] bg-slate-950/60" : "hidden"}>
        <canvas
          ref={canvasRef}
          onMouseMove={handlePointerMove}
          onMouseLeave={() => setLoupe(null)}
          onClick={handleCanvasClick}
          className="block max-h-64 w-full cursor-crosshair object-contain"
        />
        {loupe && (
          <div
            className="pointer-events-none absolute z-20 flex flex-col items-center gap-1"
            style={{ left: Math.max(48, loupe.x), top: Math.max(54, loupe.y - 68), transform: "translate(-50%, -50%)" }}
          >
            <canvas
              ref={loupeRef}
              width={88}
              height={88}
              className="rounded-full shadow-[0_12px_30px_rgba(0,0,0,0.75)] ring-2 ring-white/90"
            />
            <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-950/85 px-2 py-0.5 font-mono text-[10px] font-bold text-white backdrop-blur-md">
              <span className="h-2.5 w-2.5 rounded-full ring-1 ring-white/70" style={{ backgroundColor: loupe.hex }} />
              {loupe.hex}
            </span>
          </div>
        )}
        {picked && (
          <div className="absolute bottom-2.5 right-2.5 inline-flex items-center gap-2 rounded-full bg-slate-950/85 px-3 py-1 text-[11px] font-bold text-slate-100 backdrop-blur-md">
            <span className="h-3 w-3 rounded-full ring-1 ring-white/75" style={{ backgroundColor: picked }} />
            {picked}
          </div>
        )}
      </div>

      {!activeDataUrl && (
        <button
          onClick={() => fileRef.current?.click()}
          className="flex h-24 w-full flex-col items-center justify-center gap-1.5 rounded-[24px] bg-white/[0.03] text-xs text-slate-300 transition hover:bg-white/[0.07]"
        >
          <ImagePlus className="h-5 w-5 text-slate-400" />
          <span>
            {lang === "it"
              ? `Carica una foto per "${SLOTS.find((s) => s.id === activeSlot)?.it}" e usa la lente contagocce per campionare i colori`
              : `Upload a photo for "${SLOTS.find((s) => s.id === activeSlot)?.en}" and use the loupe eyedropper to sample colors`}
          </span>
        </button>
      )}
    </div>
  );
};
