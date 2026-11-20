# ---------------------------------------------------------------
# routes/analytics.py — Trends and analytics endpoints
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import query
import math

analytics_bp = Blueprint("analytics", __name__)


def _filters(args):
    from_date = args.get("from", "2000-01-01")
    to_date   = args.get("to",   "2099-12-31")
    meal_type = args.get("meal_type", None)
    dish      = args.get("dish", None)
    return from_date, to_date, meal_type, dish


def _build_where(from_date, to_date, meal_type, alias="v"):
    """Build WHERE clause and params list for v_meal_summary filters."""
    where  = f"{alias}.meal_date BETWEEN %s AND %s"
    params = [from_date, to_date]
    if meal_type:
        where += f" AND {alias}.meal_type = %s"
        params.append(meal_type)
    return where, params


# ---------------------------------------------------------------
# GET /api/analytics/waste-trends
# Daily served vs wasted, waste %, waste per diner, 7-day MA,
# linear trend line with slope and R².
# ---------------------------------------------------------------
@analytics_bp.route("/api/analytics/waste-trends")
def waste_trends():
    from_date, to_date, meal_type, _ = _filters(request.args)
    where, params = _build_where(from_date, to_date, meal_type)

    sql = f"""
        SELECT
            meal_date,
            ROUND(SUM(total_served_kg), 3)  AS served_kg,
            ROUND(SUM(total_waste_kg),  3)  AS waste_kg,
            ROUND(
                CASE WHEN SUM(total_served_kg) > 0
                     THEN SUM(total_waste_kg) / SUM(total_served_kg) * 100
                     ELSE NULL END, 2)       AS waste_pct,
            SUM(estimated_events)           AS events
        FROM v_meal_summary
        WHERE {where}
        GROUP BY meal_date
        ORDER BY meal_date
    """
    rows = query(sql, params)

    # Convert Decimal/date to JSON-safe types
    series = []
    for r in rows:
        series.append({
            "date":      str(r["meal_date"]),
            "served_kg": float(r["served_kg"] or 0),
            "waste_kg":  float(r["waste_kg"]  or 0),
            "waste_pct": float(r["waste_pct"] or 0) if r["waste_pct"] else None,
            "events":    int(r["events"] or 0)
        })

    # --- 7-day moving average of waste_kg ---
    for i, row in enumerate(series):
        window = series[max(0, i-6): i+1]
        row["waste_kg_7ma"] = round(
            sum(w["waste_kg"] for w in window) / len(window), 3
        )

    # --- Waste per diner (g) ---
    for row in series:
        if row["events"] and row["events"] > 0:
            row["waste_g_per_event"] = round(row["waste_kg"] * 1000 / row["events"], 1)
        else:
            row["waste_g_per_event"] = None

    # --- Linear regression on waste_pct vs day index ---
    trend_info = _linear_trend([r["waste_pct"] for r in series])

    return jsonify({
        "series":     series,
        "trend":      trend_info,
        "honesty_notes": [
            "Estimated events are derived from load-cell weight jumps, not an exact headcount.",
            "Menu comparisons show associations, not proof of cause."
        ]
    })


def _linear_trend(values):
    """
    Simple linear regression: y = a + b*x where x is day index.
    Returns slope per week, R², and a plain-English label.
    """
    clean = [(i, v) for i, v in enumerate(values) if v is not None]
    n = len(clean)
    if n < 7:
        return {"label": "Not enough data (need at least 7 data points)", "n": n}

    xs = [p[0] for p in clean]
    ys = [p[1] for p in clean]
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n

    ss_xy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    ss_xx = sum((x - x_mean) ** 2 for x in xs)
    ss_yy = sum((y - y_mean) ** 2 for y in ys)

    if ss_xx == 0:
        return {"label": "No variation in dates", "n": n}

    slope_per_day  = ss_xy / ss_xx
    slope_per_week = round(slope_per_day * 7, 3)
    r_squared      = round((ss_xy ** 2) / (ss_xx * ss_yy), 3) if ss_yy > 0 else 0

    direction = "rising" if slope_per_week > 0 else "falling"
    label = (
        f"Waste is {direction} about "
        f"{abs(slope_per_week):.2f} percentage points per week "
        f"(R²={r_squared})"
    )
    return {
        "slope_per_week": slope_per_week,
        "r_squared":      r_squared,
        "label":          label,
        "n":              n
    }


# ---------------------------------------------------------------
# GET /api/analytics/weekday-heatmap
# Average waste % per (weekday × meal_type) cell
# ---------------------------------------------------------------
@analytics_bp.route("/api/analytics/weekday-heatmap")
def weekday_heatmap():
    from_date, to_date, meal_type, _ = _filters(request.args)
    where, params = _build_where(from_date, to_date, meal_type)

    sql = f"""
        SELECT
            DAYNAME(meal_date)              AS weekday,
            DAYOFWEEK(meal_date)            AS dow,   -- 1=Sun … 7=Sat
            meal_type,
            ROUND(AVG(waste_percent_of_served), 2) AS avg_waste_pct,
            COUNT(*)                        AS meal_count
        FROM v_meal_summary
        WHERE {where} AND waste_percent_of_served IS NOT NULL
        GROUP BY DAYNAME(meal_date), DAYOFWEEK(meal_date), meal_type
        ORDER BY dow, sort_order
    """
    rows = query(sql, params)
    for r in rows:
        r["avg_waste_pct"] = float(r["avg_waste_pct"] or 0)

    return jsonify({"heatmap": rows})


# ---------------------------------------------------------------
# GET /api/analytics/meal-type-comparison
# Average waste stats per meal type
# ---------------------------------------------------------------
@analytics_bp.route("/api/analytics/meal-type-comparison")
def meal_type_comparison():
    from_date, to_date, _, _ = _filters(request.args)
    sql = """
        SELECT
            meal_type,
            sort_order,
            COUNT(*)                                AS meal_count,
            ROUND(AVG(total_waste_kg), 3)           AS avg_waste_kg,
            ROUND(AVG(waste_percent_of_served), 2)  AS avg_waste_pct,
            ROUND(AVG(waste_g_per_event), 1)        AS avg_waste_g_per_event
        FROM v_meal_summary
        WHERE meal_date BETWEEN %s AND %s
        GROUP BY meal_type, sort_order
        ORDER BY sort_order
    """
    rows = query(sql, [from_date, to_date])
    for r in rows:
        for k in ("avg_waste_kg","avg_waste_pct","avg_waste_g_per_event"):
            if r[k] is not None:
                r[k] = float(r[k])
    return jsonify({"comparison": rows})


# ---------------------------------------------------------------
# GET /api/analytics/dish-insights
# Dish-level association analysis (vessel leftovers + association)
# ---------------------------------------------------------------
@analytics_bp.route("/api/analytics/dish-insights")
def dish_insights():
    from_date, to_date, _, _ = _filters(request.args)

    # Minimum sample size from settings
    setting = query(
        "SELECT setting_value FROM AlertSetting WHERE setting_key='dish_min_sample_size'",
        fetch="one"
    )
    min_n = int(setting["setting_value"]) if setting else 5

    # --- Vessel leftover ratio per dish ---
    sql_leftover = """
        SELECT
            d.dish_name,
            d.category,
            COUNT(*)                                        AS meal_count,
            ROUND(SUM(dl.leftover_kg), 3)                  AS total_leftover_kg,
            ROUND(SUM(mm.served_weight_kg), 3)             AS total_served_kg,
            ROUND(
                SUM(dl.leftover_kg) / NULLIF(SUM(mm.served_weight_kg),0) * 100,
            2)                                             AS leftover_pct
        FROM DishLeftover dl
        JOIN Dish d ON dl.dish_id = d.dish_id
        JOIN MealMenu mm ON dl.meal_id = mm.meal_id AND dl.dish_id = mm.dish_id
        JOIN Meal m ON dl.meal_id = m.meal_id
        WHERE m.meal_date BETWEEN %s AND %s
        GROUP BY d.dish_id, d.dish_name, d.category
        HAVING meal_count >= %s
        ORDER BY leftover_pct DESC
    """
    leftovers = query(sql_leftover, [from_date, to_date, min_n])
    for r in leftovers:
        for k in ("total_leftover_kg","total_served_kg","leftover_pct"):
            if r[k] is not None:
                r[k] = float(r[k])

    # --- Suggested serving adjustments (10% reduction for >15% leftover) ---
    suggestions = []
    for r in leftovers:
        if r["leftover_pct"] and r["leftover_pct"] > 15:
            suggestions.append({
                "dish_name":    r["dish_name"],
                "leftover_pct": r["leftover_pct"],
                "suggestion":   f"Consider reducing serving by ~10% (from vessel leftover data, {r['meal_count']} meals sampled).",
                "reasoning":    f"Vessel leftover averaged {r['leftover_pct']}% of served weight across {r['meal_count']} meals."
            })

    return jsonify({
        "dish_leftovers":  leftovers,
        "suggestions":     suggestions,
        "min_sample_size": min_n,
        "honesty_note":    "This shows association, not proof of cause. All plate waste is mixed in one bin."
    })
