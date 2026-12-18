import { useSyncExternalStore } from "react";
import rawLiveFrame from "../../../fixtures/live_frame.json";
import type { ActionItem, AlertItem, LiveFrame } from "../three/types";

export type ConnectionStatus = "connecting" | "connected" | "reconnecting";

export interface ActiveFault {
  id: string;
  type: string;
  target: string;
  magnitude: number | string;
  start_tick: number;
  end_tick: number;
}

export interface LiveStoreState {
  frame: LiveFrame;
  alerts: AlertItem[];
  actions: ActionItem[];
  activeFaults: ActiveFault[];
  paused: boolean;
  status: ConnectionStatus;
  lastMessageAt: number;
}

interface StateApiResponse extends LiveFrame {
  paused?: boolean;
  active_faults?: ActiveFault[];
}

const initialFrame: LiveFrame = {
  ...(rawLiveFrame as LiveFrame),
  new_alerts: [],
  new_actions: [],
};

let state: LiveStoreState = {
  frame: initialFrame,
  alerts: [],
  actions: [],
  activeFaults: [],
  paused: false,
  status: "connecting",
  lastMessageAt: 0,
};

const listeners = new Set<() => void>();
let socket: WebSocket | null = null;
let reconnectTimer: number | null = null;
let started = false;

function emit() {
  for (const listener of listeners) {
    listener();
  }
}

function mergeAlerts(existing: AlertItem[], incoming: AlertItem[]): AlertItem[] {
  if (incoming.length === 0) return existing;
  const byId = new Map<string, AlertItem>(existing.map((a) => [a.id, a]));
  for (const alert of incoming) {
    byId.set(alert.id, alert);
  }
  return Array.from(byId.values()).sort((a, b) => b.start.localeCompare(a.start));
}

function getWsUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/live`;
}

export async function refreshFromStateApi(): Promise<void> {
  try {
    const [stateRes, alertsRes] = await Promise.all([
      fetch("/api/state"),
      fetch("/api/alerts"),
    ]);
    if (stateRes.ok) {
      const snap = (await stateRes.json()) as StateApiResponse;
      state = {
        ...state,
        frame: snap,
        paused: snap.paused ?? state.paused,
        activeFaults: snap.active_faults ?? state.activeFaults,
      };
    }
    if (alertsRes.ok) {
      const body = (await alertsRes.json()) as { alerts: AlertItem[] };
      state = {
        ...state,
        alerts: body.alerts,
      };
    }
    emit();
  } catch {
    // Keep last frame rendered; WebSocket reconnect handles recovery.
  }
}

export function setStoreActiveFaults(faults: ActiveFault[]): void {
  state = { ...state, activeFaults: faults };
  emit();
}

export function setStoreSimClock(simTime: string, speed: number, paused: boolean): void {
  state = {
    ...state,
    paused,
    frame: { ...state.frame, sim_time: simTime, speed },
  };
  emit();
}

export function resetStoreClean(simTime: string, speed: number, paused: boolean): void {
  state = {
    ...state,
    alerts: [],
    actions: [],
    activeFaults: [],
    paused,
    frame: {
      ...state.frame,
      sim_time: simTime,
      speed,
      new_alerts: [],
      new_actions: [],
    },
  };
  emit();
}

function openSocket(): void {
  if (socket && (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING)) {
    return;
  }

  try {
    socket = new WebSocket(getWsUrl());
  } catch {
    scheduleReconnect();
    return;
  }

  socket.onopen = () => {
    state = { ...state, status: "connected" };
    emit();
    void refreshFromStateApi();
  };

  socket.onmessage = (event: MessageEvent<string>) => {
    try {
      const frame = JSON.parse(event.data) as LiveFrame;
      const nextAlerts = mergeAlerts(state.alerts, frame.new_alerts ?? []);
      const nextActions =
        frame.new_actions && frame.new_actions.length > 0
          ? [...frame.new_actions, ...state.actions].slice(0, 100)
          : state.actions;

      const didReset =
        state.lastMessageAt > 0 &&
        frame.sim_time < state.frame.sim_time &&
        frame.new_alerts.length === 0;

      state = {
        ...state,
        frame,
        alerts: didReset ? [] : nextAlerts,
        actions: didReset ? [] : nextActions,
        activeFaults: didReset ? [] : state.activeFaults,
        status: "connected",
        lastMessageAt: performance.now(),
      };
      emit();
    } catch {
      // Ignore malformed frame without crashing UI
    }
  };

  socket.onerror = () => {
    if (socket) {
      socket.close();
    }
  };

  socket.onclose = () => {
    socket = null;
    if (state.status !== "reconnecting") {
      state = { ...state, status: "reconnecting" };
      emit();
    }
    scheduleReconnect();
  };
}

function scheduleReconnect(): void {
  if (reconnectTimer !== null) return;
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null;
    openSocket();
  }, 1500);
}

export function startLiveConnection(): void {
  if (started) return;
  started = true;
  void refreshFromStateApi();
  openSocket();
}

export function getLiveState(): LiveStoreState {
  return state;
}

export function subscribeLiveStore(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useLiveSelector<T>(selector: (s: LiveStoreState) => T): T {
  return useSyncExternalStore(
    subscribeLiveStore,
    () => selector(state),
    () => selector(state)
  );
}
