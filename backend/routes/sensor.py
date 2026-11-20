# ---------------------------------------------------------------
# routes/sensor.py — ESP32 sensor data endpoint
# POST /api/sensor/readings
# The ESP32 sends weight and estimated plate-dump events here.
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import execute, query
from datetime import datetime

sensor_bp = Blueprint("sensor", __name__)


@sensor_bp.route("/api/sensor/readings", methods=["POST"])
def receive_sensor_reading():
    """
    Accept a JSON payload from the ESP32 (or the simulation panel).
    Expected JSON:
    {
        "device_id": "ESP32-001",
        "timestamp": "2024-03-15T12:45:00",   // ISO 8601
        "total_weight_g": 4500,                // total bin weight in grams
        "estimated_events": 87,                // plate-dump count estimate
        "meal_id": 42                          // optional — link to a meal
    }
    """
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Invalid or missing JSON body"}), 400

    # --- Validate required fields ---
    required = ["device_id", "total_weight_g", "estimated_events"]
    missing = [f for f in required if f not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {missing}"}), 400

    weight_g = data["total_weight_g"]
    events   = data["estimated_events"]

    # --- Range checks (reject obviously bad sensor values) ---
    if not isinstance(weight_g, (int, float)) or weight_g < 0:
        return jsonify({"error": "total_weight_g must be a non-negative number"}), 422
    if weight_g > 500_000:  # 500 kg max — clearly a sensor error
        return jsonify({"error": "total_weight_g exceeds maximum (500 000 g)"}), 422
    if not isinstance(events, int) or events < 0:
        return jsonify({"error": "estimated_events must be a non-negative integer"}), 422
    if events > 10_000:
        return jsonify({"error": "estimated_events exceeds maximum (10 000)"}), 422

    meal_id = data.get("meal_id")  # optional

    # If meal_id provided, verify it exists
    if meal_id is not None:
        meal = query("SELECT meal_id FROM Meal WHERE meal_id = %s", (meal_id,), fetch="one")
        if not meal:
            return jsonify({"error": f"meal_id {meal_id} not found"}), 404

    total_waste_kg = round(weight_g / 1000, 3)

    # Insert PlateWaste record
    waste_id = execute(
        "INSERT INTO PlateWaste (meal_id, total_waste_kg, source) VALUES (%s, %s, 'sensor')",
        (meal_id, total_waste_kg)
    )

    # Upsert Headcount (INSERT or UPDATE if already exists)
    if meal_id is not None:
        existing = query(
            "SELECT meal_id FROM Headcount WHERE meal_id = %s", (meal_id,), fetch="one"
        )
        if existing:
            execute(
                "UPDATE Headcount SET estimated_events=%s, count_method='load_cell_jumps' WHERE meal_id=%s",
                (events, meal_id)
            )
        else:
            execute(
                "INSERT INTO Headcount (meal_id, estimated_events, count_method) VALUES (%s, %s, 'load_cell_jumps')",
                (meal_id, events)
            )

    return jsonify({
        "status": "ok",
        "waste_id": waste_id,
        "total_waste_kg": total_waste_kg,
        "estimated_events": events,
        "meal_id": meal_id,
        "note": "estimated_events is an estimate based on load-cell weight jumps, not an exact headcount."
    }), 201
