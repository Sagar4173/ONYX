"""
WebSocket Manager for ONYX Security Intelligence Platform
Handles real-time notifications and broadcast messages to connected clients
"""
import asyncio
import json
import logging
from contextlib import suppress
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set

from fastapi import WebSocket

from services.infrastructure.shared_state import get_redis, shared_key
from services.scanning.progress import clamp_progress

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections for real-time notifications.
    Supports broadcasting to all clients or specific users.

    When Redis is configured, notifications are published to a shared channel
    so every worker can deliver them to its own local connections. Without
    Redis, delivery stays entirely in-process.
    """

    def __init__(self, redis_client=None):
        # All active connections (WebSocket -> connection info)
        self.active_connections: Dict[WebSocket, Dict[str, Any]] = {}
        # User ID to WebSocket mapping for targeted messages
        self.user_connections: Dict[str, Set[WebSocket]] = {}
        # Lock for thread-safe operations
        self._lock = asyncio.Lock()
        # Optional shared fan-out state
        self._redis = redis_client
        self._channel = shared_key("ws")
        self._pubsub = None
        self._listener_task: Optional[asyncio.Task] = None

    async def start(self):
        """Subscribe to the shared notification channel, if Redis is enabled."""
        if self._listener_task is not None:
            return

        client = self._redis or await get_redis()
        if client is None:
            return

        self._redis = client
        self._pubsub = client.pubsub()
        try:
            await self._pubsub.subscribe(self._channel)
            self._listener_task = asyncio.create_task(self._listen())
        except Exception:
            self._redis = None
            try:
                await self._pubsub.aclose()
            finally:
                self._pubsub = None
            raise
        logger.info("WebSocket manager subscribed to shared channel")

    async def stop(self):
        """Stop the shared listener and close its pub/sub connection."""
        task = self._listener_task
        self._listener_task = None

        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

        pubsub = self._pubsub
        self._pubsub = None
        if pubsub is not None:
            try:
                await pubsub.aclose()
            except Exception as exc:
                logger.warning(
                    "WebSocket manager failed to close shared subscription: %s",
                    type(exc).__name__,
                )

        self._redis = None

    async def _listen(self):
        """Forward messages published by any worker to local connections."""
        while True:
            try:
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0,
                )
                if message is None:
                    # Fake/edge clients can return immediately; avoid a tight loop.
                    await asyncio.sleep(0.05)
                    continue

                payload = message.get("data")
                if payload is not None:
                    await self._dispatch_payload(payload)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "WebSocket shared listener error (%s); retrying",
                    type(exc).__name__,
                )
                await asyncio.sleep(1.0)
                try:
                    await self._pubsub.subscribe(self._channel)
                except Exception:
                    await asyncio.sleep(1.0)

    async def _dispatch_payload(self, payload):
        """Deliver one shared envelope to local connections."""
        try:
            envelope = json.loads(payload)
        except (TypeError, ValueError):
            logger.warning("Ignoring malformed shared WebSocket payload")
            return

        if not isinstance(envelope, dict):
            return

        message = envelope.get("message")
        if not isinstance(message, dict):
            return

        user_id = envelope.get("user_id")
        if user_id is not None and not isinstance(user_id, str):
            return

        await self._deliver(user_id, message)

    async def _deliver(self, user_id: Optional[str], message: dict):
        """Deliver a message to this worker's local connections."""
        if user_id:
            await self.send_to_user(user_id, message)
        else:
            await self.broadcast(message)

    async def _emit(self, user_id: Optional[str], message: dict):
        """Publish to the shared channel, or deliver locally as a fallback."""
        if self._redis is not None and self._listener_task is not None:
            try:
                await self._redis.publish(
                    self._channel,
                    json.dumps({"user_id": user_id, "message": message}),
                )
                return
            except Exception as exc:
                logger.warning(
                    "Shared WebSocket publish failed (%s); delivering locally",
                    type(exc).__name__,
                )

        await self._deliver(user_id, message)

    
    async def connect(self, websocket: WebSocket, user_id: Optional[str] = None):
        """Accept and register a new WebSocket connection"""
        await websocket.accept()
        
        async with self._lock:
            # Store connection with metadata
            self.active_connections[websocket] = {
                "user_id": user_id,
                "connected_at": datetime.now(timezone.utc),
                "client_host": websocket.client.host if websocket.client else "unknown"
            }
            
            # Map user to connection if authenticated
            if user_id:
                if user_id not in self.user_connections:
                    self.user_connections[user_id] = set()
                self.user_connections[user_id].add(websocket)
        
        client_host = websocket.client.host if websocket.client else "unknown"
        logger.info(f"WebSocket connected: {client_host} (user: {user_id or 'anonymous'})")
        
        # Send welcome message
        await self.send_personal(websocket, {
            "type": "connection",
            "data": {
                "message": "Connected to ONYX Platform",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "authenticated": user_id is not None
            }
        })
    
    async def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection"""
        async with self._lock:
            if websocket in self.active_connections:
                connection_info = self.active_connections[websocket]
                user_id = connection_info.get("user_id")
                
                # Remove from user mapping
                if user_id and user_id in self.user_connections:
                    self.user_connections[user_id].discard(websocket)
                    if not self.user_connections[user_id]:
                        del self.user_connections[user_id]
                
                # Remove from active connections
                del self.active_connections[websocket]
                
                client_host = connection_info.get("client_host", "unknown")
                logger.info(f"WebSocket disconnected: {client_host} (user: {user_id or 'anonymous'})")
    
    async def send_personal(self, websocket: WebSocket, message: dict):
        """Send message to a specific WebSocket connection"""
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.warning(f"Failed to send personal message: {e}")
            await self.disconnect(websocket)
    
    async def send_to_user(self, user_id: str, message: dict):
        """Send message to all connections of a specific user"""
        if user_id not in self.user_connections:
            return
        
        disconnected = []
        for websocket in self.user_connections[user_id]:
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to send to user {user_id}: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected sockets
        for ws in disconnected:
            await self.disconnect(ws)
    
    async def broadcast(self, message: dict, exclude: Optional[WebSocket] = None):
        """Broadcast message to all connected clients"""
        disconnected = []
        
        for websocket in list(self.active_connections.keys()):
            if websocket == exclude:
                continue
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to broadcast: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected sockets
        for ws in disconnected:
            await self.disconnect(ws)
    
    async def broadcast_to_authenticated(self, message: dict):
        """Broadcast message only to authenticated users"""
        disconnected = []
        
        for websocket, info in list(self.active_connections.items()):
            if not info.get("user_id"):
                continue
            try:
                await websocket.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to broadcast to authenticated: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected sockets
        for ws in disconnected:
            await self.disconnect(ws)
    
    def get_connection_count(self) -> int:
        """Get number of active connections"""
        return len(self.active_connections)
    
    def get_authenticated_count(self) -> int:
        """Get number of authenticated connections"""
        return sum(1 for info in self.active_connections.values() if info.get("user_id"))
    
    # ===== Notification Helper Methods =====
    
    async def notify_scan_started(
        self,
        scan_id: str,
        project_name: str,
        user_id: Optional[str] = None,
        progress: int = 5,
        scan_state: Optional[dict] = None,
    ):
        """Notify about scan start without lowering persisted progress."""
        data = {
            "scan_id": scan_id,
            "project_name": project_name,
            "status": "started",
            "message": f"Security scan started for {project_name}",
            "progress": clamp_progress(progress),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(scan_state, dict):
            data["scan_state"] = scan_state
        message = {"type": "scan_update", "data": data}
        await self._emit(user_id, message)

    async def notify_scan_progress(
        self,
        scan_id: str,
        project_name: str,
        progress: int,
        current_scanner: str,
        user_id: Optional[str] = None,
        scan_state: Optional[dict] = None,
    ):
        """Notify about scan progress"""
        data = {
            "scan_id": scan_id,
            "project_name": project_name,
            "status": "running",
            "progress": clamp_progress(progress),
            "current_scanner": current_scanner,
            "message": f"Scanning: {current_scanner}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(scan_state, dict):
            data["scan_state"] = scan_state
        message = {"type": "scan_update", "data": data}
        await self._emit(user_id, message)

    async def notify_scan_completed(
        self,
        scan_id: str,
        project_name: str,
        total_findings: int,
        findings_by_severity: dict,
        user_id: Optional[str] = None,
        status: str = "completed",
        scan_state: Optional[dict] = None,
        message: Optional[str] = None,
    ):
        """Notify about scan completion, including partial completions."""
        status = "partial" if status == "partial" else "completed"
        severity_counts = findings_by_severity or {}
        critical = severity_counts.get("critical", 0)
        high = severity_counts.get("high", 0)

        severity_text = ""
        if critical > 0:
            severity_text = f" - {critical} critical issues found!"
        elif high > 0:
            severity_text = f" - {high} high severity issues found"

        if not message:
            if status == "partial":
                message = (
                    f"Scan finished partially for {project_name}"
                    f"{severity_text or '; some scanners did not complete'}"
                )
            else:
                message = f"Scan completed for {project_name}{severity_text}"

        data = {
            "scan_id": scan_id,
            "project_name": project_name,
            "status": status,
            "progress": 100,
            "total_findings": total_findings,
            "findings_by_severity": findings_by_severity,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(scan_state, dict):
            data["scan_state"] = scan_state
        message_payload = {"type": "scan_update", "data": data}
        await self._emit(user_id, message_payload)

    async def notify_scan_failed(
        self,
        scan_id: str,
        project_name: str,
        error_message: str,
        user_id: Optional[str] = None,
        progress: int = 0,
        scan_state: Optional[dict] = None,
    ):
        """Notify about scan failure while preserving its last progress."""
        data = {
            "scan_id": scan_id,
            "project_name": project_name,
            "status": "failed",
            "progress": clamp_progress(progress),
            "error": error_message,
            "error_message": error_message,
            "message": f"Scan failed for {project_name}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(scan_state, dict):
            data["scan_state"] = scan_state
        message = {"type": "scan_update", "data": data}
        await self._emit(user_id, message)

    async def notify_scan_cancelled(
        self,
        scan_id: str,
        project_name: str,
        user_id: Optional[str] = None,
        progress: int = 0,
        scan_state: Optional[dict] = None,
        error_message: str = "Scan cancelled by user",
    ):
        """Notify about user cancellation without resetting progress."""
        data = {
            "scan_id": scan_id,
            "project_name": project_name,
            "status": "cancelled",
            "progress": clamp_progress(progress),
            "error_message": error_message,
            "message": f"Scan cancelled for {project_name}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        if isinstance(scan_state, dict):
            data["scan_state"] = scan_state
        message = {"type": "scan_update", "data": data}
        await self._emit(user_id, message)
    
    async def notify_critical_vulnerability(self, project_name: str, vulnerability_title: str,
                                             severity: str, user_id: Optional[str] = None):
        """Notify about critical/high vulnerability found"""
        message = {
            "type": "security_alert",
            "data": {
                "project_name": project_name,
                "alert_type": "vulnerability",
                "severity": severity,
                "title": vulnerability_title,
                "message": f"{severity.upper()} vulnerability found: {vulnerability_title}",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        }
        await self._emit(user_id, message)
    
    async def notify_login_alert(self, user_id: str, device: str, location: str, ip_address: str):
        """Notify user about new login"""
        message = {
            "type": "security_alert",
            "data": {
                "alert_type": "new_login",
                "device": device,
                "location": location,
                "ip_address": ip_address,
                "message": f"New login detected from {device}",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        }
        await self._emit(user_id, message)


# Global WebSocket manager instance
ws_manager = ConnectionManager()
