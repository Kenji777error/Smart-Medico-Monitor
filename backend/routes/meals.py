# ---------------------------------------------------------------
# routes/meals.py — CRUD for Meals, MealTypes, Dishes
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify
from backend.db import query, execute, execute_transaction

meals_bp = Blueprint("meals", __name__)


# ================================================================
# MEAL TYPES
# ================================================================

@meals_bp.route("/api/meal-types", methods=["GET"])
def get_meal_types():
    rows = query("SELECT * FROM MealType ORDER BY sort_order, meal_type_id")
    return jsonify(rows)


@meals_bp.route("/api/meal-types", methods=["POST"])
def create_meal_type():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()
    if not name:
        return jsonify({"error": "name is required"}), 400
    try:
        mid = execute(
            "INSERT INTO MealType (name, typical_start_time, sort_order) VALUES (%s, %s, %s)",
            (name, d.get("typical_start_time"), d.get("sort_order", 0))
        )
        return jsonify({"meal_type_id": mid, "name": name}), 201
    except Exception as e:
        if "Duplicate" in str(e):
            return jsonify({"error": f"Meal type '{name}' already exists"}), 409
        raise


@meals_bp.route("/api/meal-types/<int:mid>", methods=["PUT"])
def update_meal_type(mid):
    d = request.get_json(silent=True) or {}
    fields, vals = [], []
    for col in ("name", "typical_start_time", "sort_order", "is_active"):
        if col in d:
            fields.append(f"{col}=%s")
            vals.append(d[col])
    if not fields:
        return jsonify({"error": "Nothing to update"}), 400
    vals.append(mid)
    execute(f"UPDATE MealType SET {', '.join(fields)} WHERE meal_type_id=%s", vals)
    return jsonify({"status": "updated"})


@meals_bp.route("/api/meal-types/<int:mid>", methods=["DELETE"])
def delete_meal_type(mid):
    in_use = query("SELECT COUNT(*) AS c FROM Meal WHERE meal_type_id=%s", (mid,), fetch="one")
    if in_use["c"] > 0:
        return jsonify({"error": "Cannot delete: meal type is used by existing meals"}), 409
    execute("DELETE FROM MealType WHERE meal_type_id=%s", (mid,))
    return jsonify({"status": "deleted"})


# ================================================================
# DISHES
# ================================================================

@meals_bp.route("/api/dishes", methods=["GET"])
def get_dishes():
    rows = query("SELECT * FROM Dish ORDER BY dish_name")
    return jsonify(rows)


@meals_bp.route("/api/dishes", methods=["POST"])
def create_dish():
    d = request.get_json(silent=True) or {}
    name = (d.get("dish_name") or "").strip()
    if not name:
        return jsonify({"error": "dish_name is required"}), 400
    try:
        did = execute(
            "INSERT INTO Dish (dish_name, category) VALUES (%s, %s)",
            (name, d.get("category", ""))
        )
        return jsonify({"dish_id": did, "dish_name": name}), 201
    except Exception as e:
        if "Duplicate" in str(e):
            return jsonify({"error": f"Dish '{name}' already exists"}), 409
        raise


# ================================================================
# MEALS — list, create, read, update, delete
# ================================================================

@meals_bp.route("/api/meals", methods=["GET"])
def list_meals():
    from_date  = request.args.get("from", "2000-01-01")
    to_date    = request.args.get("to",   "2099-12-31")
    meal_type  = request.args.get("meal_type")
    page       = max(1, int(request.args.get("page", 1)))
    per_page   = min(100, int(request.args.get("per_page", 20)))
    offset     = (page - 1) * per_page

    where  = "meal_date BETWEEN %s AND %s"
    params = [from_date, to_date]
    if meal_type:
        where += " AND meal_type = %s"
        params.append(meal_type)

    total = query(
        f"SELECT COUNT(*) AS c FROM v_meal_summary WHERE {where}", params, fetch="one"
    )["c"]

    rows = query(
        f"""SELECT meal_id, meal_date, meal_type, total_served_kg,
                   total_waste_kg, waste_percent_of_served,
                   estimated_events, waste_g_per_event, source
            FROM v_meal_summary WHERE {where}
            ORDER BY meal_date DESC, sort_order
            LIMIT %s OFFSET %s""",
        params + [per_page, offset]
    )
    for r in rows:
        r["meal_date"] = str(r["meal_date"])
        for k in ("total_served_kg","total_waste_kg","waste_percent_of_served","waste_g_per_event"):
            if r[k] is not None:
                r[k] = float(r[k])

    return jsonify({"meals": rows, "total": total, "page": page, "per_page": per_page})


@meals_bp.route("/api/meals/<int:meal_id>", methods=["GET"])
def get_meal(meal_id):
    meal = query(
        "SELECT * FROM v_meal_summary WHERE meal_id=%s", (meal_id,), fetch="one"
    )
    if not meal:
        return jsonify({"error": "Meal not found"}), 404
    meal["meal_date"] = str(meal["meal_date"])
    for k in ("total_served_kg","total_waste_kg","waste_percent_of_served","waste_g_per_event"):
        if meal[k] is not None:
            meal[k] = float(meal[k])

    # Menu items
    menu = query(
        """SELECT d.dish_name, d.category, mm.served_weight_kg,
                  dl.leftover_kg
           FROM MealMenu mm
           JOIN Dish d ON mm.dish_id = d.dish_id
           LEFT JOIN DishLeftover dl ON dl.meal_id=mm.meal_id AND dl.dish_id=mm.dish_id
           WHERE mm.meal_id=%s""",
        (meal_id,)
    )
    for m in menu:
        m["served_weight_kg"] = float(m["served_weight_kg"] or 0)
        if m["leftover_kg"] is not None:
            m["leftover_kg"] = float(m["leftover_kg"])

    # Alerts for this meal
    alerts = query(
        "SELECT * FROM Alert WHERE meal_id=%s ORDER BY created_at DESC", (meal_id,)
    )
    for a in alerts:
        a["created_at"] = str(a["created_at"])

    meal["menu"]   = menu
    meal["alerts"] = alerts
    return jsonify(meal)


@meals_bp.route("/api/meals", methods=["POST"])
def create_meal():
    """
    Create a meal with its menu, waste, headcount, and optional leftovers.
    Body:
    {
      "meal_date": "2024-03-15",
      "meal_type_id": 2,
      "source": "manual",
      "notes": "",
      "dishes": [
        {"dish_id": 1, "served_weight_kg": 10.5, "leftover_kg": 0.5},
        ...
      ],
      "total_waste_kg": 3.2,
      "estimated_events": 95,
      "count_method": "manual"
    }
    """
    d = request.get_json(silent=True) or {}

    # Validate required fields
    for f in ("meal_date", "meal_type_id"):
        if not d.get(f):
            return jsonify({"error": f"{f} is required"}), 400

    dishes = d.get("dishes", [])

    stmts = []

    # Insert Meal
    meal_id = execute(
        "INSERT INTO Meal (meal_date, meal_type_id, source, notes) VALUES (%s,%s,%s,%s)",
        (d["meal_date"], d["meal_type_id"], d.get("source","manual"), d.get("notes",""))
    )

    # Insert MealMenu rows
    for dish in dishes:
        execute(
            "INSERT IGNORE INTO MealMenu (meal_id, dish_id, served_weight_kg) VALUES (%s,%s,%s)",
            (meal_id, dish["dish_id"], dish.get("served_weight_kg", 0))
        )
        if dish.get("leftover_kg") is not None:
            execute(
                "INSERT IGNORE INTO DishLeftover (meal_id, dish_id, leftover_kg) VALUES (%s,%s,%s)",
                (meal_id, dish["dish_id"], dish["leftover_kg"])
            )

    # Insert PlateWaste
    if d.get("total_waste_kg") is not None:
        execute(
            "INSERT INTO PlateWaste (meal_id, total_waste_kg, source) VALUES (%s,%s,%s)",
            (meal_id, d["total_waste_kg"], d.get("source","manual"))
        )

    # Insert Headcount
    if d.get("estimated_events") is not None:
        execute(
            "INSERT INTO Headcount (meal_id, estimated_events, count_method) VALUES (%s,%s,%s)",
            (meal_id, d["estimated_events"], d.get("count_method","manual"))
        )

    # Fetch the created meal summary
    meal = query("SELECT * FROM v_meal_summary WHERE meal_id=%s", (meal_id,), fetch="one")
    meal["meal_date"] = str(meal["meal_date"])
    for k in ("total_served_kg","total_waste_kg","waste_percent_of_served","waste_g_per_event"):
        if meal[k] is not None:
            meal[k] = float(meal[k])

    # Compare against average for this meal type
    avg = query(
        """SELECT AVG(waste_percent_of_served) AS avg_pct
           FROM v_meal_summary
           WHERE meal_type=%s AND meal_id != %s""",
        (meal["meal_type"], meal_id), fetch="one"
    )
    comparison = None
    if avg and avg["avg_pct"] and meal["waste_percent_of_served"] is not None:
        diff = round(float(meal["waste_percent_of_served"]) - float(avg["avg_pct"]), 1)
        direction = "higher" if diff > 0 else "lower"
        comparison = f"{abs(diff)}% {direction} than your usual {meal['meal_type']}"

    return jsonify({"meal": meal, "comparison": comparison}), 201


@meals_bp.route("/api/meals/<int:meal_id>", methods=["PUT"])
def update_meal(meal_id):
    d = request.get_json(silent=True) or {}
    existing = query("SELECT meal_id FROM Meal WHERE meal_id=%s", (meal_id,), fetch="one")
    if not existing:
        return jsonify({"error": "Meal not found"}), 404

    fields, vals = [], []
    for col in ("meal_date","meal_type_id","source","notes"):
        if col in d:
            fields.append(f"{col}=%s")
            vals.append(d[col])
    if fields:
        vals.append(meal_id)
        execute(f"UPDATE Meal SET {', '.join(fields)} WHERE meal_id=%s", vals)

    if d.get("total_waste_kg") is not None:
        execute(
            "INSERT INTO PlateWaste (meal_id, total_waste_kg, source) VALUES (%s,%s,%s)",
            (meal_id, d["total_waste_kg"], d.get("source","manual"))
        )

    if d.get("estimated_events") is not None:
        existing_hc = query("SELECT meal_id FROM Headcount WHERE meal_id=%s", (meal_id,), fetch="one")
        if existing_hc:
            execute(
                "UPDATE Headcount SET estimated_events=%s, count_method=%s WHERE meal_id=%s",
                (d["estimated_events"], d.get("count_method","manual"), meal_id)
            )
        else:
            execute(
                "INSERT INTO Headcount (meal_id, estimated_events, count_method) VALUES (%s,%s,%s)",
                (meal_id, d["estimated_events"], d.get("count_method","manual"))
            )

    return jsonify({"status": "updated"})


@meals_bp.route("/api/meals/<int:meal_id>", methods=["DELETE"])
def delete_meal(meal_id):
    existing = query("SELECT meal_id FROM Meal WHERE meal_id=%s", (meal_id,), fetch="one")
    if not existing:
        return jsonify({"error": "Meal not found"}), 404
    execute("DELETE FROM Meal WHERE meal_id=%s", (meal_id,))
    return jsonify({"status": "deleted"})
