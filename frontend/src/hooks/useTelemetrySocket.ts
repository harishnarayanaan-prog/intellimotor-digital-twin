import { useEffect, useRef, useState } from 'react';
import type { ConnectionState, TelemetryFrame } from '../types/telemetry';

export const WS_BASE_URL =
  import.meta.env.VITE_WS_BASE_URL ?? 'ws://127.0.0.1:8000';

const STALE_THRESHOLD_MS = 2000;
const MAX_HISTORY = 120;
const BASE_BACKOFF_MS = 1000;
const MAX_BACKOFF_MS = 15000;

export interface TelemetrySocketResult {
  frame: TelemetryFrame | null;
  history: TelemetryFrame[];
  connectionState: ConnectionState;
  isStale: boolean;
  errorMessage: string | null;
  reconnectAttempt: number;
}

export function useTelemetrySocket(
  wsUrl: string = `${WS_BASE_URL}/ws/telemetry`
): TelemetrySocketResult {
  const [frame, setFrame] = useState<TelemetryFrame | null>(null);
  const [history, setHistory] = useState<TelemetryFrame[]>([]);
  const [connectionState, setConnectionState] =
    useState<ConnectionState>('loading');
  const [isStale, setIsStale] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [reconnectAttempt, setReconnectAttempt] = useState<number>(0);

  const lastMessageAtRef = useRef<number | null>(null);
  const retryCountRef = useRef<number>(0);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (disposed) return;
      setConnectionState('connecting');

      try {
        socket = new WebSocket(wsUrl);
      } catch (err) {
        setConnectionState('error');
        setErrorMessage(
          err instanceof Error ? err.message : 'Failed to open WebSocket'
        );
        scheduleReconnect();
        return;
      }

      socket.onopen = () => {
        if (disposed) return;
        retryCountRef.current = 0;
        setReconnectAttempt(0);
        setConnectionState('connected');
        setErrorMessage(null);
      };

      socket.onmessage = (event: MessageEvent<string>) => {
        if (disposed) return;
        try {
          const parsed = JSON.parse(event.data) as TelemetryFrame;
          lastMessageAtRef.current = Date.now();
          setIsStale(false);
          setFrame(parsed);
          setHistory((prev) => {
            const next = [...prev, parsed];
            return next.length > MAX_HISTORY
              ? next.slice(next.length - MAX_HISTORY)
              : next;
          });
        } catch {
          setConnectionState('error');
          setErrorMessage('Received malformed telemetry JSON frame.');
        }
      };

      socket.onerror = () => {
        if (disposed) return;
        setConnectionState('error');
        setErrorMessage('WebSocket transport error.');
      };

      socket.onclose = () => {
        if (disposed) return;
        setConnectionState('disconnected');
        scheduleReconnect();
      };
    };

    const scheduleReconnect = () => {
      if (disposed) return;
      const attempt = retryCountRef.current + 1;
      retryCountRef.current = attempt;
      setReconnectAttempt(attempt);
      const delayMs = Math.min(
        MAX_BACKOFF_MS,
        BASE_BACKOFF_MS * Math.pow(2, attempt - 1)
      );
      reconnectTimer = setTimeout(() => {
        connect();
      }, delayMs);
    };

    connect();

    const staleInterval = setInterval(() => {
      if (lastMessageAtRef.current === null) return;
      const ageMs = Date.now() - lastMessageAtRef.current;
      setIsStale(ageMs > STALE_THRESHOLD_MS);
    }, 250);

    return () => {
      disposed = true;
      clearInterval(staleInterval);
      if (reconnectTimer !== null) {
        clearTimeout(reconnectTimer);
      }
      if (socket !== null) {
        socket.close();
      }
    };
  }, [wsUrl]);

  return {
    frame,
    history,
    connectionState,
    isStale,
    errorMessage,
    reconnectAttempt,
  };
}
