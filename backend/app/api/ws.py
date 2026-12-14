from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/machines/{machine_id}")
async def machine_telemetry_ws(websocket: WebSocket, machine_id: int):
    await ws_manager.connect_machine(machine_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_machine(machine_id, websocket)


@router.websocket("/ws/alerts")
async def alerts_feed_ws(websocket: WebSocket):
    await ws_manager.connect_alerts(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect_alerts(websocket)
