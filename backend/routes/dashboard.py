# ---------------------------------------------------------------
# routes/dashboard.py — Dashboard summary API
# GET /api/dashboard/summary?from=YYYY-MM-DD&to=YYYY-MM-DD&meal_type=
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import query

dashboard_bp = Blueprint("dashboard", __name__)


def _parse_filters(args):
    """Extract and validate date/meal_type filters from query string."""
    from_date  = args.get("from", "2000-01-01")
    to_date    = args.get("to",   "2099-12-31")
    meal_type  = args.get("meal_type", None)   # None = all types
    return from_date, to_date, meal_type


@dashboard_bp.route("/api/dashboard/summary")
def dashboard_summary():
    """
    Returns KPI cards for the selected period:
    - total served, total waste, waste %, estimated events,
      waste per event, and trend vs previous equal-length period.
    """
    from_date, to_date, meal_type = _parse_filters(request.args)

    # Build optional meal_type filter
    mt_filter = ""
    params = [from_date, to_date]
    if meal_type:
        mt_filter = "AND meal_type = %s"
        params.append(meal_type)

    # --- Current period summary ---
    sql_current = f"""
        SELECT
            COUNT(*)                        AS meal_count,
            COALESCE(SUM(total_served_kg),0) AS total_served_kg,
            COALESCE(SUM(total_waste_kg),0)  AS total_waste_kg,
            COALESCE(SUM(estimated_events),0) AS total_events
        FROM v_meal_summary
        WHERE meal_date BETWEEN %s AND %s {mt_filter}
    """
    current = query(sql_current, params, fetch="one")

    served = float(current["total_served_kg"] or 0)
    waste  = float(current["total_waste_kg"]  or 0)
    events = int(current["total_events"]      or 0)

    waste_pct      = round(waste / served * 100, 2) if served > 0 else None
    waste_per_event = round(waste * 1000 / events, 1) if events > 0 else None

    # --- Previous period (same length) for trend comparison ---
    from datetime import date, timedelta
    try:
        d_from = date.fromisoformat(from_date)
        d_to   = date.fromisoformat(to_date)
        delta  = (d_to - d_from).days + 1
        prev_from = (d_from - timedelta(days=delta)).isoformat()
        prev_to   = (d_from - timedelta(days=1)).isoformat()
    except ValueError:
        prev_from = prev_to = None

    trend = None
    if prev_from:
        params_prev = [prev_from, prev_to]
        if meal_type:
            params_prev.append(meal_type)
        prev = query(sql_current, params_prev, fetch="one")
        prev_waste = float(prev["total_waste_kg"] or 0)
        if prev_waste > 0:
            pct_change = round((waste - prev_waste) / prev_waste * 100, 1)
            trend = {
                "direction": "up" if pct_change > 0 else "down",
                "pct_change": abs(pct_change),
                "prev_waste_kg": prev_waste
            }

    # --- Daily waste for line chart (last 30 days max) ---
    sql_daily = f"""
        SELECT
            meal_date,
            ROUND(SUM(total_waste_kg), 3)   AS daily_waste_kg,
            ROUND(SUM(total_served_kg), 3)  AS daily_served_kg
        FROM v_meal_summary
        WHERE meal_date BETWEEN %s AND %s {mt_filter}
        GROUP BY meal_date
        ORDER BY meal_date
    """
    daily = query(sql_daily, params)
    for row in daily:
        row["meal_date"] = str(row["meal_date"])

    # --- Recent 10 meals ---
    sql_recent = f"""
        SELECT meal_id, meal_date, meal_type, total_served_kg,
               total_waste_kg, waste_percent_of_served,
               estimated_events, waste_g_per_event, source
        FROM v_meal_summary
        WHERE meal_date BETWEEN %s AND %s {mt_filter}
        ORDER BY meal_date DESC, sort_order DESC
        LIMIT 10
    """
    recent = query(sql_recent, params)
    for row in recent:
        row["meal_date"] = str(row["meal_date"])
        # Convert Decimal to float for JSON serialisation
        for k in ("total_served_kg","total_waste_kg","waste_percent_of_served","waste_g_per_event"):
            if row[k] is not None:
                row[k] = float(row[k])

    # --- Unresolved alerts ---
    alerts = query(
        "SELECT alert_id, meal_id, alert_type, message, created_at FROM Alert WHERE is_resolved=0 ORDER BY created_at DESC LIMIT 5"
    )
    for a in alerts:
        a["created_at"] = str(a["created_at"])

    return jsonify({
        "period": {"from": from_date, "to": to_date, "meal_type": meal_type},
        "summary": {
            "meal_count":       int(current["meal_count"] or 0),
            "total_served_kg":  round(served, 3),
            "total_waste_kg":   round(waste, 3),
            "waste_pct":        waste_pct,
            "total_events":     events,
            "waste_per_event_g": waste_per_event,
            "trend":            trend
        },
        "daily_series": daily,
        "recent_meals":  recent,
        "alerts":        alerts,
        "honesty_notes": [
            "Estimated plate-dumping events are derived from load-cell weight jumps, not an exact headcount.",
            "All plate waste is mixed in one bin. Menu comparisons show associations, not proof of cause."
        ]
    })
