# ---------------------------------------------------------------
# routes/export.py — CSV export endpoints
# ---------------------------------------------------------------
from flask import Blueprint, request, Response
from backend.db import query
import csv, io

export_bp = Blueprint("export", __name__)


@export_bp.route("/api/export/meals.csv")
def export_meals_csv():
    from_date = request.args.get("from", "2000-01-01")
    to_date   = request.args.get("to",   "2099-12-31")
    meal_type = request.args.get("meal_type")

    where  = "meal_date BETWEEN %s AND %s"
    params = [from_date, to_date]
    if meal_type:
        where += " AND meal_type = %s"
        params.append(meal_type)

    rows = query(
        f"""SELECT meal_id, meal_date, meal_type, total_served_kg,
                   total_waste_kg, waste_percent_of_served,
                   estimated_events, waste_g_per_event, source
            FROM v_meal_summary WHERE {where}
            ORDER BY meal_date, sort_order""",
        params
    )

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "meal_id","meal_date","meal_type","total_served_kg",
        "total_waste_kg","waste_percent_of_served",
        "estimated_events","waste_g_per_event","source"
    ])
    writer.writeheader()
    for r in rows:
        r["meal_date"] = str(r["meal_date"])
        for k in ("total_served_kg","total_waste_kg","waste_percent_of_served","waste_g_per_event"):
            if r[k] is not None:
                r[k] = float(r[k])
        writer.writerow(r)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=meals_export.csv"}
    )
