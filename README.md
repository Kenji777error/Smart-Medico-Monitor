# Mess Food Optimisation Tracker

A DBMS lab project that uses an ESP32 + HX711 load cell to measure plate waste in a hostel mess, stores data in MySQL, and displays live analytics on a Flask + Chart.js dashboard.

---

## Stack
- **Hardware:** ESP32, HX711 load cell
- **Backend:** Python 3, Flask, MySQL (plain SQL — no ORM)
- **Frontend:** HTML5, Bootstrap 5, Chart.js, vanilla JS

---

## Quick Setup

```bash
# 1. Create the database
mysql -u root -p < schema.sql

# 2. Configure credentials
cp .env.example .env
# edit .env and set DB_PASSWORD

# 3. Install dependencies
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt

# 4. Seed sample data
python seed.py

# 5. Run
python app.py
# Open http://localhost:5000
```

---

## ESP32 Setup

1. Wire HX711: `VCC→3V3`, `GND→GND`, `DT→GPIO18`, `SCK→GPIO19`
2. In the sketch set `WIFI_SSID`, `WIFI_PASSWORD`, `SERVER_URL` (your laptop IP), `CALIBRATION_FACTOR`
3. Set `CURRENT_MEAL_ID` to the meal you created in the dashboard
4. Upload — Serial Monitor at 115200 baud shows live events and HTTP responses

---

## Features
- Live waste tracking with auto-refresh every 10 seconds
- Plate-dump event detection from load-cell weight jumps
- Weekday × meal-type waste heatmap
- Dish vessel-leftover ranking and serving suggestions
- CSV/XLSX timetable upload with row-level validation and undo
- High-waste alerts fired automatically by a MySQL trigger
- Simulate Device panel for demo without hardware

---

## Honesty Notes
- Event counts are **estimates** from weight jumps, not exact headcounts
- All plate waste is mixed in one bin — dish comparisons show **association, not cause**

---

*Prototype for academic demonstration — B.Tech CSE DBMS Lab*
