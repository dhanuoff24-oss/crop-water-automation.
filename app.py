"""Crop Water Automation - Flask backend with AUTO / MANUAL pump control.
ESP32 POSTs sensor data to /api/data and gets the pump command back.
Dashboard (static/) reads /api/latest, /api/history, /api/events, /api/control.
"""
import os
from collections import deque
from datetime import datetime

from flask import Flask, jsonify, request

app = Flask(__name__, static_folder="static", static_url_path="")

# ---- Settings (change to match your hardware) ----
TANK_DEPTH_CM = 20.0            # sensor-to-bottom distance when tank is empty
PLANT_SENSOR_HEIGHT_CM = 100.0  # plant-height ultrasonic mounted this high above ground
LOW_TANK_PERCENT = 10           # pump forced OFF below this
CONTROL_PIN = os.environ.get("CONTROL_PIN", "")  # optional: set on Render to protect the switch

latest = {}
history = deque(maxlen=200)
events = deque(maxlen=50)
state = {"pump": None}
control = {"mode": "auto", "manual": "OFF"}  # mode: auto | manual


def clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, v))


def decide_pump(rain, tank_pct):
    """Returns (pump, reason).
    AUTO  : rain OR tank < 10%  -> OFF, otherwise ON.
    MANUAL: follows the website switch, but tank < 10% always forces OFF (dry-run protection)."""
    low = tank_pct < LOW_TANK_PERCENT
    if control["mode"] == "manual":
        if control["manual"] == "OFF":
            return "OFF", "Manual OFF"
        if low:
            return "OFF", f"Manual ON blocked: tank below {LOW_TANK_PERCENT}%"
        return "ON", "Manual ON"
    reasons = []
    if rain:
        reasons.append("Rain detected")
    if low:
        reasons.append(f"Tank below {LOW_TANK_PERCENT}%")
    if reasons:
        return "OFF", " + ".join(reasons)
    return "ON", "No rain and tank level OK"


def apply_pump(pump, reason):
    latest["pump"], latest["reason"] = pump, reason
    if state["pump"] != pump:
        events.appendleft({"time": datetime.now().strftime("%H:%M:%S"), "pump": pump, "reason": reason})
        state["pump"] = pump


@app.post("/api/data")
def receive_data():
    d = request.get_json(force=True, silent=True) or {}
    try:
        tank_dist = float(d["tank_distance_cm"])
        rain = bool(int(d.get("rain", 0)))
        soil = float(d.get("soil_percent", 0))
        temp = float(d.get("temperature", 0))
        hum = float(d.get("humidity", 0))
        ldr = float(d.get("ldr_percent", 0))
        plant_dist = float(d.get("plant_distance_cm", PLANT_SENSOR_HEIGHT_CM))
    except (KeyError, ValueError, TypeError) as e:
        return jsonify(error=f"bad payload: {e}"), 400

    tank_pct = round(clamp((TANK_DEPTH_CM - tank_dist) / TANK_DEPTH_CM * 100), 1)
    plant_h = round(clamp(PLANT_SENSOR_HEIGHT_CM - plant_dist, 0, PLANT_SENSOR_HEIGHT_CM), 1)
    pump, reason = decide_pump(rain, tank_pct)

    latest.clear()
    latest.update(
        time=datetime.now().isoformat(timespec="seconds"), tank_percent=tank_pct,
        soil_percent=round(soil, 1), rain=rain, temperature=temp, humidity=hum,
        ldr_percent=round(ldr, 1), plant_height_cm=plant_h,
    )
    apply_pump(pump, reason)
    history.append({k: latest[k] for k in ("time", "tank_percent", "soil_percent", "temperature", "humidity")})
    return jsonify(pump=pump, tank_percent=tank_pct)  # ESP32 drives the relay from "pump"


@app.get("/api/control")
def get_control():
    return jsonify(control)


@app.post("/api/control")
def set_control():
    if CONTROL_PIN and request.headers.get("X-Pin", "") != CONTROL_PIN:
        return jsonify(error="wrong PIN"), 403
    d = request.get_json(force=True, silent=True) or {}
    if d.get("mode") in ("auto", "manual"):
        control["mode"] = d["mode"]
    if d.get("manual") in ("ON", "OFF"):
        control["manual"] = d["manual"]
    if latest:  # update dashboard immediately, ESP32 picks it up on its next POST
        pump, reason = decide_pump(latest["rain"], latest["tank_percent"])
        apply_pump(pump, reason)
    return jsonify(control)


@app.get("/api/latest")
def get_latest():
    return jsonify(latest or {"empty": True})


@app.get("/api/history")
def get_history():
    return jsonify(list(history))


@app.get("/api/events")
def get_events():
    return jsonify(list(events))


@app.get("/")
def index():
    return app.send_static_file("index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
