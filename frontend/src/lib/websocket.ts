/**
 * WebSocket client for real-time dashboard updates.
 * Connects to Django Channels and pushes updates without page refresh.
 */

import { WSMessage } from "@/types";

type MessageHandler = (message: WSMessage) => void;

class DashboardWebSocket {
  private ws: WebSocket | null = null;
  private url: string;
  private handlers: Set<MessageHandler> = new Set();
  private reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay = 1000;
  private maxReconnectDelay = 30000;
  private shouldReconnect = true;
  private pingInterval: ReturnType<typeof setInterval> | null = null;

  constructor() {
    const wsUrl = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
    this.url = `${wsUrl}/ws/dashboard/`;
  }

  connect() {
    if (this.ws?.readyState === WebSocket.OPEN) return;
    if (typeof window === "undefined") return;

    try {
      this.ws = new WebSocket(this.url);

      this.ws.onopen = () => {
        console.log("[PCC] WebSocket connected");
        this.reconnectDelay = 1000;
        this._startPing();
      };

      this.ws.onmessage = (event) => {
        try {
          const message: WSMessage = JSON.parse(event.data);
          this.handlers.forEach((handler) => handler(message));
        } catch (e) {
          console.error("[PCC] WebSocket message parse error:", e);
        }
      };

      this.ws.onerror = (error) => {
        console.error("[PCC] WebSocket error:", error);
      };

      this.ws.onclose = () => {
        console.log("[PCC] WebSocket disconnected");
        this._stopPing();
        if (this.shouldReconnect) {
          this._scheduleReconnect();
        }
      };
    } catch (e) {
      console.error("[PCC] WebSocket connection failed:", e);
      this._scheduleReconnect();
    }
  }

  disconnect() {
    this.shouldReconnect = false;
    this._stopPing();
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
    }
    this.ws?.close();
    this.ws = null;
  }

  addHandler(handler: MessageHandler) {
    this.handlers.add(handler);
    return () => this.handlers.delete(handler);
  }

  get isConnected() {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  private _scheduleReconnect() {
    if (this.reconnectTimeout) clearTimeout(this.reconnectTimeout);
    this.reconnectTimeout = setTimeout(() => {
      this.reconnectDelay = Math.min(
        this.reconnectDelay * 2,
        this.maxReconnectDelay
      );
      this.connect();
    }, this.reconnectDelay);
  }

  private _startPing() {
    this.pingInterval = setInterval(() => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "ping" }));
      }
    }, 30000);
  }

  private _stopPing() {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }
}

// Singleton instance
let dashboardWS: DashboardWebSocket | null = null;

export function getDashboardWebSocket(): DashboardWebSocket {
  if (!dashboardWS) {
    dashboardWS = new DashboardWebSocket();
  }
  return dashboardWS;
}
