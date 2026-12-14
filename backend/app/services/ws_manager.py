import logging
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WebSocketManager:
    """Manages active WebSocket subscriptions for machine telemetry and alert feeds."""

    def __init__(self) -> None:
        self._machine_channels: dict[int, set[WebSocket]] = defaultdict(set)
        self._alert_channel: set[WebSocket] = set()

    async def connect_machine(self, machine_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._machine_channels[machine_id].add(websocket)

    def disconnect_machine(self, machine_id: int, websocket: WebSocket) -> None:
        self._machine_channels[machine_id].discard(websocket)
        if not self._machine_channels[machine_id]:
            self._machine_channels.pop(machine_id, None)

    async def connect_alerts(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._alert_channel.add(websocket)

    def disconnect_alerts(self, websocket: WebSocket) -> None:
        self._alert_channel.discard(websocket)

    async def broadcast_machine_update(
        self, machine_id: int, payload: dict[str, Any]
    ) -> None:
        sockets = list(self._machine_channels.get(machine_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                logger.debug("Removing stale machine WS client for machine=%s", machine_id)
                self.disconnect_machine(machine_id, ws)

    async def broadcast_alert(self, payload: dict[str, Any]) -> None:
        sockets = list(self._alert_channel)
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                logger.debug("Removing stale alert WS client")
                self.disconnect_alerts(ws)


ws_manager = WebSocketManager()
