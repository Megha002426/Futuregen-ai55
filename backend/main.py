from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import asyncio
import json
import os

from backend.detector import SecurityDetector
from backend.iot_simulator import IoTSimulator
from backend.alert_system import (
    compute_threat_level, should_fire, log_incident, get_incidents, clear_incidents
)

# ── Shared state ──────────────────────────────────────────────
detector = SecurityDetector()
iot = IoTSimulator()
clients: list[WebSocket] = []
camera_running = False


# ── Background broadcast ──────────────────────────────────────
async def broadcast(payload: dict):
    dead = []
    for ws in clients:
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        if ws in clients:
            clients.remove(ws)


async def camera_loop():
    global camera_running
    while True:
        if camera_running and clients:
            result = await asyncio.to_thread(detector.process_frame)
            if result:
                fired = []
                for ev in result.get("events", []):
                    if should_fire(ev["type"], cooldown_secs=8):
                        log_incident(ev)
                        fired.append(ev)
                await broadcast({
                    "type":         "CAMERA_FRAME",
                    "frame":        result["frame_b64"],
                    "faces":        result["faces"],
                    "motion_score": result["motion_score"],
                    "threat_level": compute_threat_level(fired),
                    "events":       fired,
                })
        await asyncio.sleep(0.08)


async def sensor_loop():
    while True:
        if clients:
            data  = iot.get_sensor_data()
            fired = []
            for ev in data.pop("events", []):
                if should_fire(ev["type"], cooldown_secs=20):
                    log_incident(ev)
                    fired.append(ev)
            await broadcast({
                "type":         "SENSOR_UPDATE",
                "sensors":      data,
                "events":       fired,
                "threat_level": compute_threat_level(fired),
            })
        await asyncio.sleep(2)


# ── Lifespan ──────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(camera_loop())
    asyncio.create_task(sensor_loop())
    print("[INFO] GuardianAI started.")
    yield
    detector.stop_camera()
    print("[INFO] GuardianAI stopped.")


# ── App setup ─────────────────────────────────────────────────
app = FastAPI(title="GuardianAI Security System", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "frontend")
)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))


# ── Alert settings (volatile for demo) ────────────────────────
alert_config = {
    "sms_enabled": False,
    "face_recog": True,
    "archive": False
}

def trigger_alert_notification(event):
    """Handles logic for sending SMS/Push if enabled."""
    if alert_config["sms_enabled"]:
        # Simulate Twilio/SMS call
        print(f"[SMS ALERT] Sending to +1XXXXXX: {event['message']}")
        # Log to file to prove it worked
        with open("alert_notifications.log", "a") as f:
            f.write(f"{datetime.now()}: SMS sent - {event['message']}\n")

# ─────────────────────────────────────────────────────────────
# WebSocket endpoint
# ─────────────────────────────────────────────────────────────
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    global camera_running
    await ws.accept()
    clients.append(ws)
    print(f"[WS] Connected — total: {len(clients)}")
    try:
        while True:
            try:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=30)
                msg = json.loads(raw)
                action = msg.get("action")
                
                if action == "start_camera":
                    detector.start_camera()
                    camera_running = True
                elif action == "stop_camera":
                    detector.stop_camera()
                    camera_running = False
                elif action == "trigger_panic":
                    ev = {
                        "type": "PANIC_ALERT",
                        "severity": "CRITICAL",
                        "message": "🚨 MANUAL PANIC ALERT TRIGGERED!"
                    }
                    log_incident(ev)
                    trigger_alert_notification(ev)
                    await broadcast({
                        "type": "PANIC_EVENT",
                        "event": ev,
                        "threat_level": "CRITICAL"
                    })
                elif action == "update_setting":
                    key = msg.get("key")
                    val = msg.get("value")
                    if key in alert_config:
                        alert_config[key] = val
                        print(f"[SETTING] {key} -> {val}")

            except asyncio.TimeoutError:
                await ws.send_json({"type": "PING"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"[WS] Error: {e}")
    finally:
        if ws in clients:
            clients.remove(ws)
        print(f"[WS] Disconnected — total: {len(clients)}")


# ── REST ──────────────────────────────────────────────────────
@app.post("/api/panic")
async def api_panic():
    ev = {
        "type": "PANIC_ALERT",
        "severity": "CRITICAL",
        "message": "🚨 REMOTE PANIC ALERT TRIGGERED!"
    }
    log_incident(ev)
    trigger_alert_notification(ev)
    await broadcast({
        "type": "PANIC_EVENT",
        "event": ev,
        "threat_level": "CRITICAL"
    })
    return {"status": "triggered"}


@app.delete("/api/incidents")
def api_clear():
    clear_incidents()
    return {"status": "cleared"}


@app.post("/api/authorize-face")
async def api_authorize_face(name: str = Form(...), file: UploadFile = File(...)):
    data    = await file.read()
    success = detector.add_known_face(name, data)
    if success:
        return {"status": "ok",    "message": f"Face registered for {name}"}
    return  {"status": "error", "message": "No face detected in the image"}


@app.get("/api/sensors")
def api_sensors():
    data = iot.get_sensor_data()
    data.pop("events", None)
    return data


@app.get("/api/status")
def api_status():
    return {
        "camera_active":     camera_running,
        "known_faces":       detector.known_names,
        "clients_connected": len(clients),
    }
