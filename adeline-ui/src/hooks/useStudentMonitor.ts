"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { accountFetch, accountGeneration } from "@/lib/account-session";

// ── Event types mirroring adeline-brain/app/api/realtime.py ──────────────────

export type ZPDZone = "FRUSTRATED" | "IN_ZPD" | "BORED";
export type Intervention = "CONTINUE" | "SCAFFOLD" | "ELEVATE" | "BREAK";

export interface CognitiveTwinSnapshot {
  student_id: string;
  zpd_zone: ZPDZone;
  working_memory_load: number;
  engagement_level: number;
  frustration_score: number;
  session_block_count: number;
  consecutive_struggles: number;
  consecutive_successes: number;
  current_track: string | null;
  interaction_velocity: number;
  intervention: Intervention;
  active_monitors?: number;
}

export interface SafetyFlagEvent {
  student_id: string;
  block_type: string;
  flags: string[];
  warnings: string[];
  severity?: "block" | "warning";
}

export interface BlockGeneratedEvent {
  student_id: string;
  block_type: string;
  lesson_id: string;
}

export interface ZPDShiftEvent {
  student_id: string;
  zone: ZPDZone;
  consecutive_struggles?: number;
}

export interface SpaceInsightEvent {
  kind: "credited" | "encountered";
  track: string;
  concept_names: string[];
  context: string | null;
}

export type MonitorEvent =
  | { event: "twin_snapshot"; payload: CognitiveTwinSnapshot }
  | { event: "cognitive_update"; payload: CognitiveTwinSnapshot }
  | { event: "block_generated"; payload: BlockGeneratedEvent }
  | { event: "safety_flag"; payload: SafetyFlagEvent }
  | { event: "zpd_shift"; payload: ZPDShiftEvent }
  | { event: "space_insight"; payload: SpaceInsightEvent }
  | { event: "agent_thinking"; payload: { student_id: string; message: string; track: string } }
  | { event: "session_start"; payload: { session_id: string; student_id: string } }
  | { event: "session_end"; payload: { session_id: string; student_id: string } }
  | { event: "keepalive" | "pong"; payload?: undefined };

export type ConnectionStatus = "connecting" | "connected" | "disconnected" | "error";

export interface UseStudentMonitorOptions {
  studentId: string;
  /** Auto-reconnect on disconnect. Default: true */
  autoReconnect?: boolean;
  /** Max reconnect attempts. Default: 5 */
  maxRetries?: number;
  /** Event handler called on every received event */
  onEvent?: (event: MonitorEvent) => void;
  /** Called when twin state updates */
  onTwinUpdate?: (twin: CognitiveTwinSnapshot) => void;
  /** Called when a safety flag fires */
  onSafetyFlag?: (event: SafetyFlagEvent) => void;
}

export interface UseStudentMonitorReturn {
  status: ConnectionStatus;
  twin: CognitiveTwinSnapshot | null;
  events: MonitorEvent[];
  safetyFlags: SafetyFlagEvent[];
  connect: () => void;
  disconnect: () => void;
}

const BRAIN_URL = process.env.NEXT_PUBLIC_BRAIN_URL ?? "https://dearadeline-withlove-production.up.railway.app";
const WS_URL = BRAIN_URL.replace(/^https?/, (m) => (m === "https" ? "wss" : "ws"));

export function useStudentMonitor({
  studentId,
  autoReconnect = true,
  maxRetries = 5,
  onEvent,
  onTwinUpdate,
  onSafetyFlag,
}: UseStudentMonitorOptions): UseStudentMonitorReturn {
  const [status, setStatus] = useState<ConnectionStatus>("disconnected");
  const [twin, setTwin] = useState<CognitiveTwinSnapshot | null>(null);
  const [events, setEvents] = useState<MonitorEvent[]>([]);
  const [safetyFlags, setSafetyFlags] = useState<SafetyFlagEvent[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const retriesRef = useRef(0);
  const lifecycle = useRef(0);
  const reconnect = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pingIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const opening = useRef(false);

  const clearTimers = () => {
    if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
    if (reconnect.current) clearTimeout(reconnect.current);
    pingIntervalRef.current = null;
    reconnect.current = null;
  };

  const handleMessage = useCallback(
    (raw: string) => {
      let parsed: MonitorEvent;
      try {
        parsed = JSON.parse(raw);
      } catch {
        return;
      }

      setEvents((prev) => [...prev.slice(-99), parsed]);
      onEvent?.(parsed);

      if (parsed.event === "twin_snapshot" || parsed.event === "cognitive_update") {
        setTwin(parsed.payload as CognitiveTwinSnapshot);
        onTwinUpdate?.(parsed.payload as CognitiveTwinSnapshot);
      }

      if (parsed.event === "safety_flag") {
        const flag = parsed.payload as SafetyFlagEvent;
        setSafetyFlags((prev) => [...prev.slice(-49), flag]);
        onSafetyFlag?.(flag);
      }
    },
    [onEvent, onTwinUpdate, onSafetyFlag]
  );

  const openSocket = useCallback(async () => {
    if (!studentId || opening.current || wsRef.current) return;
    const current = lifecycle.current;
    const identity = accountGeneration();
    const valid = () => current === lifecycle.current && identity === accountGeneration();
    opening.current = true;
    setStatus("connecting");
    const retry = () => {
      if (!valid() || !autoReconnect || retriesRef.current >= maxRetries) return;
      retriesRef.current += 1;
      reconnect.current = setTimeout(() => { void openSocket(); }, Math.min(1000 * 2 ** retriesRef.current, 30_000));
    };
    try {
      const response = await accountFetch(`/brain/monitor/${encodeURIComponent(studentId)}/ticket`, { method: "POST" });
      if (!response.ok) {
        if (!valid()) return;
        setStatus("error");
        if (![401,403,409].includes(response.status)) retry();
        return;
      }
      const { ticket } = await response.json();
      if (!valid()) return;
      if (typeof ticket !== "string" || !ticket) throw Error("Monitor ticket unavailable");
      const ws = new WebSocket(`${WS_URL}/ws/monitor/${encodeURIComponent(studentId)}`, ["adeline-monitor", ticket]);
      wsRef.current = ws;
      ws.onopen = () => {
        if (!valid()) { ws.close(); return; }
        setStatus("connected");
        retriesRef.current = 0;
        pingIntervalRef.current = setInterval(() => {
          if (!valid()) { ws.close(); return; }
          if (ws.readyState === WebSocket.OPEN) ws.send("ping");
        }, 25_000);
      };
      ws.onmessage = e => { if (valid()) handleMessage(e.data); };
      ws.onerror = () => { if (valid()) setStatus("error"); };
      ws.onclose = () => {
        if (wsRef.current !== ws) return;
        wsRef.current = null;
        clearTimers();
        if (!valid()) return;
        setStatus("disconnected");
        retry();
      };
    } catch {
      if (valid()) { setStatus("error"); retry(); }
    } finally {
      if (current === lifecycle.current) opening.current = false;
    }
  }, [studentId, autoReconnect, maxRetries, handleMessage]);

  const disconnect = useCallback(() => {
    lifecycle.current++;
    clearTimers();
    opening.current = false;
    wsRef.current?.close();
    wsRef.current = null;
    setStatus("disconnected");
    setTwin(null);
    setEvents([]);
    setSafetyFlags([]);
  }, []);

  useEffect(() => {
    disconnect();
    retriesRef.current = 0;
    void openSocket();
    return disconnect;
    // Callback props may change while the read-only socket is open; identity is
    // checked on every event and the effect is scoped to the selected learner.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [studentId]);

  return {
    status,
    twin,
    events,
    safetyFlags,
    connect: openSocket,
    disconnect,
  };
}
