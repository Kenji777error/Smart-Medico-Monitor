# ---------------------------------------------------------------
# routes/settings.py — AlertSetting CRUD
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import query, execute

settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/api/settings", methods=["GET"])
def get_settings():
    rows = query("SELECT setting_key, setting_value FROM AlertSetting ORDER BY setting_key")
    return jsonify({r["setting_key"]: r["setting_value"] for r in rows})


@settings_bp.route("/api/settings", methods=["PUT"])
def update_settings():
    """
    Body: { "high_waste_pct_threshold": "35", "cost_per_kg": "90" }
    Updates only the keys provided.
    """
    d = request.get_json(silent=True) or {}
    if not d:
        return jsonify({"error": "No settings provided"}), 400

    for key, value in d.items():
        execute(
            "INSERT INTO AlertSetting (setting_key, setting_value) VALUES (%s,%s) "
            "ON DUPLICATE KEY UPDATE setting_value=%s",
            (key, str(value), str(value))
        )
    return jsonify({"status": "updated", "keys": list(d.keys())})
