// SPDX-License-Identifier: GPL-2.0-only
import type { BootstrapData, LiveState } from "./types";

function detectEndpoints(): { base: string; ws: string } {
  if (typeof window !== "undefined") {
    const { protocol, hostname, port, origin } = window.location;
    // Served directly by FastAPI on LAN or localhost:8765 (phone/tablet remote)
    if ((protocol === "http:" || protocol === "https:") && port === "8765") {
      const wsProto = protocol === "https:" ? "wss:" : "ws:";
      return { base: origin, ws: `${wsProto}//${hostname}:8765/ws` };
    }
  }
  // Tauri v2 desktop shell or Vite dev server
  return { base: "http://127.0.0.1:8765", ws: "ws://127.0.0.1:8765/ws" };
}

const { base: BASE, ws: WS_URL } = detectEndpoints();
export const PHONE_CAM_WS_URL = WS_URL.replace(/\/ws$/, "/ws/phone_cam");

export async function fetchBootstrap(): Promise<BootstrapData> {
  const res = await fetch(`${BASE}/api/bootstrap`);
  if (!res.ok) throw new Error(`Bootstrap failed: ${res.status}`);
  return res.json();
}

export async function fetchLanInfo(): Promise<{ ip: string; port: number; url: string; enabled: boolean }> {
  const res = await fetch(`${BASE}/api/lan_info`);
  if (!res.ok) throw new Error(`LAN info failed: ${res.status}`);
  return res.json();
}

export async function callApi<T = any>(method: string, ...args: any[]): Promise<T> {
  const res = await fetch(`${BASE}/api/call/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ args }),
  });
  if (!res.ok) throw new Error(`API ${method} failed: ${res.status}`);
  const data = await res.json();
  return data.result as T;
}

export function subscribeLive(onData: (state: LiveState) => void): () => void {
  let ws: WebSocket | null = null;
  let closed = false;
  let retryTimer: number | null = null;

  const connect = () => {
    if (closed) return;
    ws = new WebSocket(WS_URL);
    ws.onmessage = (evt) => {
      try {
        onData(JSON.parse(evt.data));
      } catch {
        // ignore malformed frame
      }
    };
    ws.onclose = () => {
      if (!closed) retryTimer = window.setTimeout(connect, 900);
    };
    ws.onerror = () => ws?.close();
  };

  connect();
  return () => {
    closed = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    ws?.close();
  };
}
