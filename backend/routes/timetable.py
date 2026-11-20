# ---------------------------------------------------------------
# routes/timetable.py — CSV/XLSX timetable upload
# POST /api/timetable/preview   — validate, return preview
# POST /api/timetable/confirm   — actually import
# DELETE /api/timetable/batch/<id> — undo an upload
# GET  /api/timetable/template.csv
# ---------------------------------------------------------------
from flask import Blueprint, request, jsonify, Response
from backend.db import query, execute, execute_many
import io, csv
from datetime import datetime

timetable_bp = Blueprint("timetable", __name__)

TEMPLATE_HEADERS = ["date","meal_type","dish_name","served_weight_kg",
                    "total_waste_kg","estimated_events"]

TEMPLATE_SAMPLE = [
    ["2024-03-15","Breakfast","Idli",8.0,"",""],
    ["2024-03-15","Breakfast","Sambar",5.0,"",""],
    ["2024-03-15","Lunch","Rice",15.0,3.2,95],
    ["2024-03-15","Lunch","Dal",8.0,"",""],
]


@timetable_bp.route("/api/timetable/template.csv")
def download_template():
    """Return a sample CSV the user can fill in."""
    output = io.StringIO()
    w = csv.writer(output)
    w.writerow(TEMPLATE_HEADERS)
    w.writerows(TEMPLATE_SAMPLE)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=timetable_template.csv"}
    )


def _parse_upload(file_storage):
    """
    Parse uploaded CSV or XLSX into a list of dicts.
    Returns (rows, error_string).
    """
    filename = file_storage.filename.lower()
    rows = []

    if filename.endswith(".csv"):
        content = file_storage.read().decode("utf-8-sig", errors="replace")
        reader  = csv.DictReader(io.StringIO(content))
        for r in reader:
            rows.append({k.strip(): v.strip() for k, v in r.items()})

    elif filename.endswith(".xlsx"):
        try:
            import openpyxl
        except ImportError:
            return [], "openpyxl not installed. Run: pip install openpyxl"
        wb = openpyxl.load_workbook(file_storage, read_only=True, data_only=True)
        ws = wb.active
        headers = [str(c.value).strip() if c.value else "" for c in next(ws.iter_rows(min_row=1, max_row=1))]
        for row in ws.iter_rows(min_row=2, values_only=True):
            rows.append({headers[i]: (str(v).strip() if v is not None else "") for i, v in enumerate(row)})
    else:
        return [], "Only .csv and .xlsx files are supported"

    return rows, None


def _validate_rows(rows):
    """
    Validate each row. Returns (valid_rows, error_rows).
    valid_rows: list of cleaned dicts ready for DB insert
    error_rows: list of {row_num, reason}
    """
    valid, errors = [], []
    seen = set()  # detect duplicate (date, meal_type, dish_name)

    for i, row in enumerate(rows, start=2):  # row 1 = header
        date_str   = row.get("date", "").strip()
        meal_type  = row.get("meal_type", "").strip()
        dish_name  = row.get("dish_name", "").strip()
        served_str = row.get("served_weight_kg", "").strip()
        waste_str  = row.get("total_waste_kg", "").strip()
        events_str = row.get("estimated_events", "").strip()

        # Required fields
        if not date_str:
            errors.append({"row": i, "reason": "Missing date"}); continue
        if not meal_type:
            errors.append({"row": i, "reason": "Missing meal_type"}); continue
        if not dish_name:
            errors.append({"row": i, "reason": "Missing dish_name"}); continue

        # Date format
        try:
            parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            errors.append({"row": i, "reason": f"Invalid date '{date_str}' (use YYYY-MM-DD)"}); continue

        # Served weight
        try:
            served_kg = float(served_str) if served_str else 0.0
            if served_kg < 0:
                raise ValueError()
        except ValueError:
            errors.append({"row": i, "reason": f"Invalid served_weight_kg '{served_str}'"}); continue

        # Optional waste
        waste_kg = None
        if waste_str:
            try:
                waste_kg = float(waste_str)
                if waste_kg < 0:
                    raise ValueError()
            except ValueError:
                errors.append({"row": i, "reason": f"Invalid total_waste_kg '{waste_str}'"}); continue

        # Optional events
        events = None
        if events_str:
            try:
                events = int(float(events_str))
                if events < 0:
                    raise ValueError()
            except ValueError:
                errors.append({"row": i, "reason": f"Invalid estimated_events '{events_str}'"}); continue

        # Duplicate check
        key = (str(parsed_date), meal_type.lower(), dish_name.lower())
        if key in seen:
            errors.append({"row": i, "reason": f"Duplicate row: {date_str} / {meal_type} / {dish_name}"}); continue
        seen.add(key)

        valid.append({
            "date": parsed_date,
            "meal_type": meal_type,
            "dish_name": dish_name,
            "served_weight_kg": served_kg,
            "total_waste_kg": waste_kg,
            "estimated_events": events,
        })

    return valid, errors


@timetable_bp.route("/api/timetable/preview", methods=["POST"])
def timetable_preview():
    """Step 1: parse and validate the file, return preview (no DB writes)."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    rows, parse_err = _parse_upload(file)
    if parse_err:
        return jsonify({"error": parse_err}), 400

    valid, errors = _validate_rows(rows)

    # Detect new meal types and dishes
    existing_mt = {r["name"].lower() for r in query("SELECT name FROM MealType")}
    existing_d  = {r["dish_name"].lower() for r in query("SELECT dish_name FROM Dish")}

    new_meal_types = list({r["meal_type"] for r in valid if r["meal_type"].lower() not in existing_mt})
    new_dishes     = list({r["dish_name"] for r in valid if r["dish_name"].lower() not in existing_d})

    preview = valid[:20]  # first 20 rows for display
    for p in preview:
        p["date"] = str(p["date"])

    return jsonify({
        "total_rows":     len(rows),
        "valid_rows":     len(valid),
        "error_rows":     len(errors),
        "errors":         errors,
        "preview":        preview,
        "new_meal_types": new_meal_types,
        "new_dishes":     new_dishes,
    })


@timetable_bp.route("/api/timetable/confirm", methods=["POST"])
def timetable_confirm():
    """Step 2: actually import the validated rows into the DB."""
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file     = request.files["file"]
    filename = file.filename
    rows, parse_err = _parse_upload(file)
    if parse_err:
        return jsonify({"error": parse_err}), 400

    valid, errors = _validate_rows(rows)

    # Create UploadBatch record
    batch_id = execute(
        "INSERT INTO UploadBatch (filename, rows_ok, rows_failed) VALUES (%s,%s,%s)",
        (filename, len(valid), len(errors))
    )

    # Auto-create new meal types
    for row in valid:
        execute(
            "INSERT IGNORE INTO MealType (name) VALUES (%s)", (row["meal_type"],)
        )

    # Auto-create new dishes
    for row in valid:
        execute(
            "INSERT IGNORE INTO Dish (dish_name) VALUES (%s)", (row["dish_name"],)
        )

    # Refresh lookup maps
    mt_map   = {r["name"].lower(): r["meal_type_id"] for r in query("SELECT meal_type_id, name FROM MealType")}
    dish_map = {r["dish_name"].lower(): r["dish_id"] for r in query("SELECT dish_id, dish_name FROM Dish")}

    # Group rows by (date, meal_type) to create one Meal per group
    from collections import defaultdict
    meal_groups = defaultdict(list)
    for row in valid:
        meal_groups[(str(row["date"]), row["meal_type"])].append(row)

    rows_ok = 0
    for (meal_date, meal_type), group in meal_groups.items():
        mt_id = mt_map[meal_type.lower()]

        # Check if meal already exists for this date+type
        existing = query(
            "SELECT meal_id FROM Meal WHERE meal_date=%s AND meal_type_id=%s",
            (meal_date, mt_id), fetch="one"
        )
        if existing:
            meal_id = existing["meal_id"]
        else:
            meal_id = execute(
                "INSERT INTO Meal (meal_date, meal_type_id, source, batch_id) VALUES (%s,%s,'upload',%s)",
                (meal_date, mt_id, batch_id)
            )

        for row in group:
            dish_id = dish_map[row["dish_name"].lower()]
            execute(
                "INSERT IGNORE INTO MealMenu (meal_id, dish_id, served_weight_kg) VALUES (%s,%s,%s)",
                (meal_id, dish_id, row["served_weight_kg"])
            )
            rows_ok += 1

        # Insert waste if provided (use first non-null value in group)
        waste_vals = [r["total_waste_kg"] for r in group if r["total_waste_kg"] is not None]
        if waste_vals:
            execute(
                "INSERT INTO PlateWaste (meal_id, total_waste_kg, source) VALUES (%s,%s,'upload')",
                (meal_id, waste_vals[0])
            )

        # Insert headcount if provided
        event_vals = [r["estimated_events"] for r in group if r["estimated_events"] is not None]
        if event_vals:
            existing_hc = query("SELECT meal_id FROM Headcount WHERE meal_id=%s", (meal_id,), fetch="one")
            if not existing_hc:
                execute(
                    "INSERT INTO Headcount (meal_id, estimated_events, count_method) VALUES (%s,%s,'manual')",
                    (meal_id, event_vals[0])
                )

    # Update batch counts
    execute(
        "UPDATE UploadBatch SET rows_ok=%s, rows_failed=%s WHERE batch_id=%s",
        (rows_ok, len(errors), batch_id)
    )

    return jsonify({
        "batch_id":   batch_id,
        "rows_ok":    rows_ok,
        "rows_failed": len(errors),
        "errors":     errors,
        "message":    f"{rows_ok} rows imported, {len(errors)} rows skipped."
    }), 201


@timetable_bp.route("/api/timetable/batch/<int:batch_id>", methods=["DELETE"])
def undo_batch(batch_id):
    """Undo an upload: delete all meals created by this batch."""
    batch = query("SELECT * FROM UploadBatch WHERE batch_id=%s", (batch_id,), fetch="one")
    if not batch:
        return jsonify({"error": "Batch not found"}), 404

    # Delete meals linked to this batch (cascades to MealMenu, PlateWaste, etc.)
    execute("DELETE FROM Meal WHERE batch_id=%s", (batch_id,))
    execute("DELETE FROM UploadBatch WHERE batch_id=%s", (batch_id,))

    return jsonify({"status": "deleted", "batch_id": batch_id})


@timetable_bp.route("/api/timetable/batches", methods=["GET"])
def list_batches():
    rows = query("SELECT * FROM UploadBatch ORDER BY uploaded_at DESC")
    for r in rows:
        r["uploaded_at"] = str(r["uploaded_at"])
    return jsonify(rows)
