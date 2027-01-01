// SPDX-License-Identifier: GPL-2.0-only
// Copyright (C) 2027 WiZ Studio Contributors

import React from "react";

interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: React.ReactNode;
  accent?: "blue" | "emerald";
  dataTip?: string;
  className?: string;
}

/** Custom animated pill toggle switch (zero native browser checkboxes). */
export const ToggleSwitch: React.FC<Props> = ({
  checked,
  onChange,
  label,
  accent = "blue",
  dataTip,
  className = "",
}) => {
  const activeTrack =
    accent === "emerald"
      ? "border-emerald-300/60 bg-emerald-500 shadow-[0_0_12px_rgba(16,185,129,0.55)]"
      : "border-blue-300/60 bg-blue-500 shadow-[0_0_12px_rgba(59,130,246,0.55)]";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      data-tip={dataTip}
      onClick={() => onChange(!checked)}
      className={`inline-flex cursor-pointer select-none items-center gap-2.5 text-left text-xs text-slate-200 transition hover:text-white ${className}`}
    >
      <span
        className={`relative flex h-5 w-9 shrink-0 items-center rounded-full border transition-all duration-200 ${
          checked ? activeTrack : "border-white/20 bg-slate-800/90"
        }`}
      >
        <span
          className={`h-3.5 w-3.5 rounded-full bg-white shadow transition-transform duration-200 ${
            checked ? "translate-x-[18px]" : "translate-x-[2px]"
          }`}
        />
      </span>
      {label !== undefined && <span className="leading-snug">{label}</span>}
    </button>
  );
};
