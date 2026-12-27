import { useEffect, useRef, useState } from 'react';
import { getAuthToken } from './auth';

/**
 * DishLook realtime client for `/ws/{restaurantId}`.
 *
 * Resilience features required by Phase 4:
 *  - automatic reconnect with exponential backoff + jitter
 *  - queued outbound actions while offline, flushed on reconnect
 *  - optimistic updates with rollback when the server rejects/times out
 *  - heartbeat ping/pong and channel subscription
 */

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || '';

function wsUrl(restaurantId, token) {
  let base = BACKEND_URL || window.location.origin;
  base = base.replace(/^http/, 'ws').replace(/\/$/, '');
  const query = token ? `?token=${encodeURIComponent(token)}` : '';
  return `${base}/ws/${restaurantId}${query}`;
}

export class RealtimeClient {
  constructor(restaurantId, { channels = [], onStatus } = {}) {
    this.restaurantId = restaurantId;
    this.channels = channels;
    this.onStatus = onStatus || (() => {});
    this.socket = null;
    this.status = 'idle';
    this.attempt = 0;
    this.closedByUser = false;
    this.queue = [];
    this.handlers = new Map(); // event type (or '*') -> Set<fn>
    this.pending = new Map(); // optimistic key -> { revert, timer }
    this.reconnectTimer = null;
    this.heartbeatTimer = null;
    this.pongTimer = null;
  }

  connect() {
    this.closedByUser = false;
    this._open();
  }

  _setStatus(status) {
    this.status = status;
    this.onStatus(status);
  }

  _open() {
    if (this.closedByUser) return;
    this._setStatus('connecting');
    let socket;
    try {
      socket = new WebSocket(wsUrl(this.restaurantId, getAuthToken()));
    } catch (err) {
      this._scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.onopen = () => {
      this.attempt = 0;
      this._setStatus('open');
      if (this.channels.length) this._rawSend({ type: 'subscribe', channels: this.channels });
      this._flushQueue();
      this._startHeartbeat();
    };

    socket.onmessage = (event) => {
      let message;
      try {
        message = JSON.parse(event.data);
      } catch (err) {
        return;
      }
      if (message.type === 'pong') {
        clearTimeout(this.pongTimer);
        return;
      }
      this._dispatch(message);
    };

    socket.onclose = () => {
      this._stopHeartbeat();
      this.socket = null;
      if (this.closedByUser) {
        this._setStatus('closed');
        return;
      }
      this._revertAllPending('connection lost');
      this._scheduleReconnect();
    };

    socket.onerror = () => {
      try {
        socket.close();
      } catch (err) {
        /* noop */
      }
    };
  }

  _scheduleReconnect() {
    if (this.closedByUser) return;
    this._setStatus('reconnecting');
    const backoff = Math.min(30000, 800 * 2 ** this.attempt);
    const delay = backoff + Math.floor(Math.random() * 400);
    this.attempt += 1;
    clearTimeout(this.reconnectTimer);
    this.reconnectTimer = setTimeout(() => this._open(), delay);
  }

  _startHeartbeat() {
    this._stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      if (this.status !== 'open') return;
      this._rawSend({ type: 'ping' });
      clearTimeout(this.pongTimer);
      this.pongTimer = setTimeout(() => {
        // No pong: consider the link dead and force a reconnect.
        try {
          this.socket && this.socket.close();
        } catch (err) {
          /* noop */
        }
      }, 10000);
    }, 25000);
  }

  _stopHeartbeat() {
    clearInterval(this.heartbeatTimer);
    clearTimeout(this.pongTimer);
    this.heartbeatTimer = null;
    this.pongTimer = null;
  }

  _rawSend(payload) {
    if (this.socket && this.socket.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }

  /** Send a message, queuing it while the socket is not open. */
  send(payload) {
    if (this._rawSend(payload)) return true;
    this.queue.push(payload);
    return false;
  }

  _flushQueue() {
    const pending = this.queue;
    this.queue = [];
    pending.forEach((payload) => this._rawSend(payload));
  }

  _dispatch(message) {
    const handlers = this.handlers.get(message.type);
    if (handlers) handlers.forEach((fn) => fn(message));
    const wildcard = this.handlers.get('*');
    if (wildcard) wildcard.forEach((fn) => fn(message));
  }

  on(eventType, handler) {
    if (!this.handlers.has(eventType)) this.handlers.set(eventType, new Set());
    this.handlers.get(eventType).add(handler);
    return () => this.handlers.get(eventType)?.delete(handler);
  }

  /**
   * Apply an optimistic change immediately and roll it back if the server does
   * not confirm it (via `settle(key)`) within `timeout` ms, or if the link drops.
   */
  optimistic(key, { apply, revert, timeout = 8000 } = {}) {
    if (typeof apply === 'function') apply();
    if (this.pending.has(key)) {
      clearTimeout(this.pending.get(key).timer);
    }
    const timer = setTimeout(() => {
      this.pending.delete(key);
      if (typeof revert === 'function') revert();
    }, timeout);
    this.pending.set(key, { revert, timer });
    return key;
  }

  settle(key) {
    const entry = this.pending.get(key);
    if (!entry) return;
    clearTimeout(entry.timer);
    this.pending.delete(key);
  }

  _revertAllPending(reason) {
    this.pending.forEach((entry) => {
      clearTimeout(entry.timer);
      if (typeof entry.revert === 'function') entry.revert(reason);
    });
    this.pending.clear();
  }

  disconnect() {
    this.closedByUser = true;
    clearTimeout(this.reconnectTimer);
    this._stopHeartbeat();
    this._revertAllPending('disconnected');
    try {
      this.socket && this.socket.close();
    } catch (err) {
      /* noop */
    }
    this.socket = null;
    this._setStatus('closed');
  }
}

/** React hook wrapping RealtimeClient for a restaurant room. */
export function useRealtime(restaurantId, { channels = [], enabled = true, onEvent } = {}) {
  const [status, setStatus] = useState('idle');
  const clientRef = useRef(null);
  const handlerRef = useRef(onEvent);
  const channelKey = channels.join(',');

  useEffect(() => {
    handlerRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!enabled || !restaurantId) return undefined;
    const client = new RealtimeClient(restaurantId, {
      channels: channelKey ? channelKey.split(',') : [],
      onStatus: setStatus,
    });
    clientRef.current = client;
    client.on('*', (message) => {
      if (handlerRef.current) handlerRef.current(message);
    });
    client.connect();
    return () => {
      client.disconnect();
      clientRef.current = null;
    };
  }, [restaurantId, enabled, channelKey]);

  return { status, client: clientRef.current };
}
