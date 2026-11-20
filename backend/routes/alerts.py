# ---------------------------------------------------------------
# routes/alerts.py — Alert management
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import query, execute

alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.route("/api/alerts", methods=["GET"])
def list_alerts():
    status    = request.args.get("status", "all")   # open | resolved | all
    page      = max(1, int(request.args.get("page", 1)))
    per_page  = min(100, int(request.args.get("per_page", 20)))
    offset    = (page - 1) * per_page

    where = "1=1"
    params = []
    if status == "open":
        where = "is_resolved = 0"
    elif status == "resolved":
        where = "is_resolved = 1"

    total = query(f"SELECT COUNT(*) AS c FROM Alert WHERE {where}", params, fetch="one")["c"]
    rows  = query(
        f"""SELECT a.alert_id, a.meal_id, a.alert_type, a.message,
                   a.created_at, a.is_resolved,
                   m.meal_date, mt.name AS meal_type
            FROM Alert a
            LEFT JOIN Meal m ON a.meal_id = m.meal_id
            LEFT JOIN MealType mt ON m.meal_type_id = mt.meal_type_id
            WHERE {where}
            ORDER BY a.created_at DESC
            LIMIT %s OFFSET %s""",
        params + [per_page, offset]
    )
    for r in rows:
        r["created_at"] = str(r["created_at"])
        if r["meal_date"]:
            r["meal_date"] = str(r["meal_date"])

    return jsonify({"alerts": rows, "total": total})


@alerts_bp.route("/api/alerts/<int:alert_id>/resolve", methods=["POST"])
def resolve_alert(alert_id):
    existing = query("SELECT alert_id FROM Alert WHERE alert_id=%s", (alert_id,), fetch="one")
    if not existing:
        return jsonify({"error": "Alert not found"}), 404
    execute("UPDATE Alert SET is_resolved=1 WHERE alert_id=%s", (alert_id,))
    return jsonify({"status": "resolved"})


@alerts_bp.route("/api/alerts", methods=["POST"])
def create_alert():
    """Manually create a data-quality alert."""
    d = request.get_json(silent=True) or {}
    if not d.get("message"):
        return jsonify({"error": "message is required"}), 400
    aid = execute(
        "INSERT INTO Alert (meal_id, alert_type, message) VALUES (%s,%s,%s)",
        (d.get("meal_id"), d.get("alert_type","data_quality"), d["message"])
    )
    return jsonify({"alert_id": aid}), 201
