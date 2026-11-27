# Smart Hospital Medication Monitoring System

A BTech-level academic project implementing a smart medicine box system
for hospital patients. ESP32 hardware detects compartment access via IR
sensors, estimates weight removed via a shared load cell, and raises
alerts on a nurse dashboard.

---

## Project Structure

```
DBMS_Proj/
├── backend/
│   ├── models/          SQLAlchemy ORM models (10 tables)
│   ├── routes/          Flask blueprints (auth, patients, devices,
│   │                    events, alerts, dashboard, simulation, pages)
│   ├── services/        event_processor, alert_service, schedule_service
│   ├── utils/           auth_helpers (JWT/RBAC), validators
│   ├── app.py           Flask app factory
│   └── config.py        Dev/Prod config from .env
├── database/
│   ├── schema.sql       All 10 tables with PKs, FKs, indexes
│   └── seed.sql         Synthetic data (8 patients, 8 devices, 7 alerts)
├── frontend/
│   ├── templates/       13 HTML pages (Jinja2)
│   └── static/          CSS + JS (common.js, admin.js)
├── iot/
│   ├── esp32_firmware/  main.ino (Arduino/C++)
│   └── simulator/       simulator.py + scenarios.json
├── tests/
│   └── test_apis.py     25 pytest test cases
├── .env                 Environment variables (edit before running)
├── requirements.txt     Python dependencies
├── run.py               Flask entry point
└── verify_db.py         DB connectivity + seed check
```

---

## Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.10+ |
| MySQL | 8.0+ |
| Arduino IDE | 2.x (for firmware only) |

---

## Setup — Backend

### 1. Clone / extract the project

```bash
cd DBMS_Proj
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Edit `.env` in the project root:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=medication_monitoring
SECRET_KEY=change-this-to-a-random-secret
JWT_SECRET_KEY=change-this-jwt-secret
DEVICE_OFFLINE_THRESHOLD_MINUTES=45
FLASK_ENV=development
```

### 5. Create the database and load seed data

```bash
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
```

### 6. Verify the database

```bash
python verify_db.py
```

Expected output:
```
✓ Database connection successful
✓ All tables populated — seed data verified.
Admin user: Admin User (admin@hospital.com)
Alert status breakdown: {'pending': 2, 'acknowledged': 2, 'resolved': 3}
```

### 7. Start the server

```bash
python run.py
```

Server starts at `http://localhost:5000`

---

## Login Credentials

| Role  | Email                    | Password   |
|-------|--------------------------|------------|
| Admin | admin@hospital.com       | admin123   |
| Nurse | priya@hospital.com       | nurse123   |
| Nurse | anita@hospital.com       | nurse123   |
| Nurse | sunita@hospital.com      | nurse123   |
| Nurse | kavitha@hospital.com     | nurse123   |

---

## Pages

| URL | Role | Description |
|-----|------|-------------|
| `/login` | All | Login page |
| `/nurse/overview` | Nurse/Admin | Live stats + active alerts |
| `/nurse/patients` | Nurse/Admin | Patient list with search |
| `/nurse/patients/<id>/profile` | Nurse/Admin | Compartments, events, alert history |
| `/nurse/alerts` | Nurse/Admin | Filter, acknowledge, resolve alerts |
| `/nurse/analytics` | Nurse/Admin | Personal Chart.js analytics |
| `/admin/dashboard` | Admin | System overview + device connectivity |
| `/admin/patients` | Admin | Register + edit patients |
| `/admin/nurses` | Admin | Register + manage nurses |
| `/admin/devices` | Admin | Register devices + assign patients |
| `/admin/prescriptions` | Admin | Full prescription CRUD |
| `/admin/simulator` | Admin | Event simulator UI |
| `/admin/analytics` | Admin | Hospital-wide analytics |

---

## REST API Summary

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| POST | `/api/auth/login` | None | Login, returns JWT |
| GET | `/api/auth/me` | JWT | Current user info |
| GET | `/api/patients` | JWT | List patients |
| POST | `/api/patients` | Admin | Register patient |
| GET | `/api/patients/<id>/profile` | JWT | Full patient profile |
| GET | `/api/devices` | JWT | List devices |
| POST | `/api/devices` | Admin | Register device |
| GET | `/api/devices/<id>/config` | None | ESP32 boot config |
| POST | `/api/devices/<id>/heartbeat` | None | ESP32 keepalive |
| POST | `/api/events` | None | Ingest hardware event |
| GET | `/api/alerts` | JWT | List alerts (filtered) |
| PATCH | `/api/alerts/<id>/acknowledge` | JWT | Acknowledge once |
| PATCH | `/api/alerts/<id>/resolve` | JWT | Resolve with notes |
| GET | `/api/dashboard/stats` | JWT | Overview card data |
| GET | `/api/analytics/nurse/<id>` | JWT | Per-nurse analytics |
| GET | `/api/analytics/hospital` | Admin | Hospital-wide analytics |
| POST | `/api/simulate` | Admin | Simulate an event |
| GET | `/api/medicines` | JWT | List medicines |
| GET | `/api/prescriptions` | JWT | List prescriptions |
| POST | `/api/prescriptions` | Admin | Create prescription |

---

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

25 test cases covering auth, patients, events, alerts, dashboard, and simulation.

---

## Simulator (Python)

### Interactive mode

```bash
cd iot/simulator
python simulator.py
```

### Batch mode

```bash
python simulator.py --batch scenarios.json
```

### Custom server / device

```bash
python simulator.py --server http://192.168.1.100:5000 --device 2
```

---

## ESP32 Firmware

### Hardware wiring

| Component | GPIO | Notes |
|-----------|------|-------|
| HX711 DT | 18 | Load cell data |
| HX711 SCK | 15 | Load cell clock |
| LED 1 (Compartment 1) | 23 | Approach / dose indicator |
| LED 2 (Compartment 2) | 22 | Approach / dose indicator |
| Stop Buzzer Button | 19 | Wire between GPIO 19 and GND (`INPUT_PULLUP`) |
| Buzzer (with resistor) | 4 (`D4`) | Active (default) or passive (`PASSIVE_BUZZER true`) |
| IR Sensor 1 (Compartment 1) | 2 (`D2`) | Unplug temporarily if serial upload fails |
| IR Sensor 2 (Compartment 2) | 21 (`D21`) | Compartment 2 trigger |

### Measurement model

The HX711 + load cell measures the total weight (in grams) on the shared pill platform.

| Event | Weight change |
|-------|---------------|
| Pills removed | Weight **decreases** (`initial_weight > final_weight`) |
| Pills added / refill | Weight **increases** (`final_weight > initial_weight`) |
| No change (noise) | `|delta| < 0.2 g` (firmware) / `< 0.5 g` (backend) |

### Setup

1. Open `iot/esp32_firmware/main.ino` in Arduino IDE 2.x
2. Install **ArduinoJson** and **HX711 Arduino Library** (by Bogdan Necula) via Library Manager
3. Edit the configuration block at the top of `main.ino`:
   ```cpp
   #define WIFI_SSID          "YOUR_WIFI_SSID"
   #define WIFI_PASSWORD      "YOUR_WIFI_PASSWORD"
   #define SERVER_URL         "http://192.168.1.100:5000"
   #define DEVICE_ID          1
   #define CALIBRATION_FACTOR 420.0f
   #define PASSIVE_BUZZER     false // true if using a passive buzzer on D4
   ```
4. Calibrate `CALIBRATION_FACTOR` using a known weight so readings match grams.
5. Select board: **ESP32 Dev Module**, upload speed **921600**
6. Flash and open Serial Monitor at **115200 baud**

### Serial output example

```
[BOOT] ESP32 Medication Monitor v2.0.0 (HX711) starting
[HX711] Scale initialized and tared to 0.00 g
[WIFI] Connected — IP: 192.168.1.105
[NTP] Time synced: 2024-01-15T08:00:12
[CONFIG] Comp 1: Morning sched=08:00:00 max=2.50g
[CONFIG] Comp 2: Evening sched=20:00:00 max=1.00g
[BOOT] Setup complete — entering main loop
[IR] Compartment 1 triggered — initial weight: 45.00 g
[WEIGHT] Initial: 45.00 g  Final: 42.50 g  Removed: 2.50 g
[HTTP] POST http://192.168.1.100:5000/api/events
[HTTP] 201 OK: {"event_id":33,"event_type":"on_time","alerts_created":[]}
[HEARTBEAT] 200
```

### LED behaviour

| State | LED pattern |
|-------|-------------|
| Outside all windows | Off |
| 15 min before early window | Slow blink (200ms on / 800ms off) |
| Within dose window (early–late) | Fast blink (500ms on / 500ms off) |

### Buzzer & Stop Button behaviour

| Trigger | Pattern |
|---------|---------|
| Excessive removal (local) or server confirms `excessive` / `repeated` | Alarm beep (400ms on / 400ms off) up to 30s |
| Server confirms `early` / `late` | Short beep (200ms) |
| Press Button on GPIO 19 | Immediately silences the buzzer |

---

## Background Services

Two APScheduler jobs run automatically when the server starts:

| Job | Interval | Action |
|-----|----------|--------|
| Missed dose check | Every 1 min | Raises `missed_dose` alert if late window closed with no event |
| Device offline check | Every 2 min | Raises `device_offline` alert if `last_seen` > 45 min ago |

---

## Alert Types and Priorities

| Alert Type | Priority | Trigger |
|------------|----------|---------|
| `missed_dose` | High | No access after late window closes |
| `excessive_removal` | Critical | Removed > 1.5× max_removal_weight |
| `repeated_access` | Medium | Two accesses within 15 minutes |
| `early_access` | Medium | Access before early window |
| `late_access` | Low | Access after late window |
| `ambiguous_event` | Medium | Both IR sensors triggered simultaneously |
| `unexplained_change` | Medium | Weight changed with no IR trigger |
| `device_offline` | High | Device not seen for > 45 minutes |

---

## Important Limitations (by design)

- Weight change does **not** prove consumption — it only indicates removal
- Weight does **not** equal tablet count without per-medicine calibration
- The load cell measures the **shared platform**, not individual compartments
- IR sensors detect **reflection**, not hands — sensitivity and placement affect accuracy
- This is a **monitoring prototype**, not a dispensing or dosage-control device

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Firmware | Arduino C++ (ESP32 core) |
| Backend | Python 3, Flask, SQLAlchemy |
| Database | MySQL 8 |
| Frontend | HTML5, CSS3, JavaScript, Chart.js |
| Auth | JWT (Flask-JWT-Extended) |
| Scheduler | APScheduler |
| Testing | pytest |
