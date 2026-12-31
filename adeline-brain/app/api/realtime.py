"""
Real-Time WebSocket API

Two channel types:
  /monitor/{student_id}/ticket — authenticated one-use monitoring ticket
  /ws/monitor/{student_id}     — authorized read-only monitoring feed
  /ws/session/{session_id}     — retired legacy interaction socket (closed)

Events emitted to connected clients:
  cognitive_update   — Cognitive Twin state changed
  block_generated    — New lesson block ready
  agent_thinking     — Agent processing in progress (streaming status)
  zpd_shift          — Student ZPD zone changed
  safety_flag        — Content safety issue detected (parent-visible)
  session_start      — Session opened
  session_end        — Session closed
  twin_snapshot      — Full twin state snapshot (on connect)

Connection management:
  ConnectionManager  — Tracks active WebSocket connections per channel
  Automatically cleans up on disconnect.
"""
from __future__ import annotations

import asyncio
import json
import logging
import hashlib
import secrets
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.websockets import WebSocketState

from app.agents.cognitive_twin import get_twin, recommend_intervention
from app.api.middleware import verify_student_access, verify_student_access_for_user
from app.api.consent_boundary import _account_state, account_access_denial
from app.connections.redis_client import redis_client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["realtime"])


# ── Connection Manager ────────────────────────────────────────────────────────

class ConnectionManager:
    """
    Manages active WebSocket connections.
    Supports multiple connections per channel (e.g. parent + teacher watching same student).
    """

    def __init__(self) -> None:
        # channel_key → list of active WebSocket connections
        self._connections: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, channel_key: str, ws: WebSocket, subprotocol: str | None = None) -> None:
        await ws.accept(subprotocol=subprotocol)
        self._connections[channel_key].append(ws)
        logger.info(f"[WS] Connected: channel={channel_key} total={len(self._connections[channel_key])}")

    def disconnect(self, channel_key: str, ws: WebSocket) -> None:
        conns = self._connections.get(channel_key, [])
        if ws in conns:
            conns.remove(ws)
        if not conns:
            self._connections.pop(channel_key, None)
        logger.info(f"[WS] Disconnected: channel={channel_key} remaining={len(conns)}")

    async def emit(self, channel_key: str, event_type: str, payload: dict) -> None:
        """Broadcast an event to all connections on a channel."""
        conns = list(self._connections.get(channel_key, []))
        if not conns:
            return

        message = json.dumps({
            "event": event_type,
            "payload": payload,
            "ts": datetime.now(timezone.utc).isoformat(),
        })

        dead: list[WebSocket] = []
        for ws in conns:
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(message)
            except Exception as e:
                logger.debug(f"[WS] Send failed on {channel_key}: {e}")
                dead.append(ws)

        for ws in dead:
            self.disconnect(channel_key, ws)

    async def emit_to_student_channels(self, student_id: str, event_type: str, payload: dict) -> None:
        """Emit to both monitor and all session channels for a student."""
        await self.emit(f"monitor:{student_id}", event_type, payload)

    def monitor_channel(self, student_id: str) -> str:
        return f"monitor:{student_id}"

    def session_channel(self, session_id: str) -> str:
        return f"session:{session_id}"

    def active_monitor_count(self, student_id: str) -> int:
        return len(self._connections.get(f"monitor:{student_id}", []))


# Global singleton — shared across all routes
connection_manager = ConnectionManager()


def make_emitter(student_id: str):
    """
    Returns an async emit function scoped to a student's monitor channel.
    Inject this into ManagerAgent.generate() for real-time streaming.
    """
    async def _emit(event_type: str, payload: dict) -> None:
        await connection_manager.emit_to_student_channels(student_id, event_type, payload)
    return _emit


# ── Monitor channel (parent/teacher — read-only) ─────────────────────────────

def _ticket_key(ticket: str) -> str:
    return "adeline:monitor-ticket:" + hashlib.sha256(ticket.encode()).hexdigest()


@router.post("/monitor/{student_id}/ticket")
async def create_monitor_ticket(student_id: str, response: Response,
                                caller: str = Depends(verify_student_access)):
    """Issue a one-use, short-lived credential after durable account authorization."""
    response.headers["Cache-Control"] = "private, no-store"
    ticket = secrets.token_urlsafe(32)
    try:
        await redis_client.set(_ticket_key(ticket), json.dumps({"caller": caller, "student": student_id}), ex=45)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Monitoring temporarily unavailable") from exc
    return {"ticket": ticket, "expires_in": 45}


async def _verify_monitor_caller(caller: str, student_id: str) -> str:
    # HTTP middleware protects ticket issuance; re-check durable consent at
    # ticket redemption and periodic reauthorization for WebSocket connections.
    denial = account_access_denial(await _account_state(caller))
    if denial:
        raise HTTPException(status_code=403, detail=denial)
    return await verify_student_access_for_user(caller, student_id)


async def _authorize_monitor(ws: WebSocket, student_id: str) -> str | None:
    # WebSocket subprotocols avoid putting credentials into URL/query logs.
    protocols = [part.strip() for part in ws.headers.get("sec-websocket-protocol", "").split(",")]
    if len(protocols) != 2 or protocols[0] != "adeline-monitor" or not (40 <= len(protocols[1]) <= 64):
        return None
    try:
        raw = await redis_client.getdel(_ticket_key(protocols[1]))
        record = json.loads(raw) if raw else {}
        if record.get("student") != student_id or not record.get("caller"):
            return None
        return await _verify_monitor_caller(record["caller"], student_id)
    except Exception:
        return None


@router.websocket("/ws/monitor/{student_id}")
async def monitor_ws(ws: WebSocket, student_id: str):
    """
    Parent/teacher monitoring channel for a specific student.
    Read-only: events flow from server to client.
    Emits a twin_snapshot immediately on connect.
    """
    caller = await _authorize_monitor(ws, student_id)
    if not caller:
        await ws.close(code=1008)
        return
    channel = connection_manager.monitor_channel(student_id)
    await connection_manager.connect(channel, ws, subprotocol='adeline-monitor')

    try:
        # Send current twin snapshot on connect
        twin = await get_twin(student_id)
        await ws.send_text(json.dumps({
            "event": "twin_snapshot",
            "payload": {
                **twin.to_dict(),
                "intervention": recommend_intervention(twin),
                "active_monitors": connection_manager.active_monitor_count(student_id),
            },
            "ts": datetime.now(timezone.utc).isoformat(),
        }))

        # Renew authorization regularly rather than retaining a revoked household
        # connection indefinitely. A client gets a new one-use ticket to reconnect.
        deadline = asyncio.get_running_loop().time() + 300
        while asyncio.get_running_loop().time() < deadline:
            await _verify_monitor_caller(caller, student_id)
            try:
                # Accept pings from client to keep connection alive
                data = await asyncio.wait_for(ws.receive_text(), timeout=min(30.0, max(0.1, deadline - asyncio.get_running_loop().time())))
                if data == "ping":
                    await ws.send_text(json.dumps({
                        "event": "pong",
                        "ts": datetime.now(timezone.utc).isoformat(),
                    }))
            except asyncio.TimeoutError:
                # Send keepalive ping to client
                try:
                    await ws.send_text(json.dumps({
                        "event": "keepalive",
                        "ts": datetime.now(timezone.utc).isoformat(),
                    }))
                except Exception:
                    break

    except WebSocketDisconnect:
        logger.info(f"[WS] Monitor disconnected: student={student_id}")
    except Exception as e:
        logger.error(f"[WS] Monitor error for {student_id}: {e}")
    finally:
        connection_manager.disconnect(channel, ws)
        try:
            await ws.close(code=1000)
        except RuntimeError:
            pass


# ── Session channel (active lesson — bidirectional) ───────────────────────────

@router.websocket("/ws/session/{session_id}")
async def session_ws(ws: WebSocket, session_id: str):
    """Retired pre-classroom interaction socket. Never accept self-reported grades."""
    await ws.close(code=1008)


# ── Snapshot REST endpoint (for initial page load, no WS needed) ─────────────

@router.get("/monitor/{student_id}/snapshot")
async def get_monitor_snapshot(student_id: str, response: Response, _caller: str = Depends(verify_student_access)):
    """
    Returns the current Cognitive Twin state as JSON.
    Used by CognitiveDashboard on initial load before WS connects.
    """
    response.headers['Cache-Control'] = 'private, no-store'
    twin = await get_twin(student_id)
    return {
        **twin.to_dict(),
        "intervention": recommend_intervention(twin),
        "active_monitors": connection_manager.active_monitor_count(student_id),
    }

