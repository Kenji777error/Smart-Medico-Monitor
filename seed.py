# ---------------------------------------------------------------
# seed.py — Generates ~4 weeks of realistic SAMPLE data
# ALL DATA IS SIMULATED — clearly flagged in source field
# Run: python seed.py
# ---------------------------------------------------------------
import mysql.connector
import random
from datetime import date, timedelta
from dotenv import load_dotenv
import os

load_dotenv()

# --- Database connection ---
conn = mysql.connector.connect(
    host=os.getenv("DB_HOST", "localhost"),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", "Sreeha!777"),
    database=os.getenv("DB_NAME", "mess_tracker")
)
cur = conn.cursor()

print("Connected. Seeding data...")

# ---------------------------------------------------------------
# 1. Meal Types
# ---------------------------------------------------------------
meal_types = [
    ("Breakfast", "07:30:00", 1),
    ("Lunch",     "12:30:00", 2),
    ("Snacks",    "16:30:00", 3),
    ("Dinner",    "19:30:00", 4),
]
cur.executemany(
    "INSERT IGNORE INTO MealType (name, typical_start_time, sort_order) VALUES (%s, %s, %s)",
    meal_types
)

# ---------------------------------------------------------------
# 2. Dishes — some are "high-waste" dishes by design
# ---------------------------------------------------------------
dishes = [
    # (name, category, base_waste_factor)
    # base_waste_factor: multiplier on top of normal waste
    ("Idli",           "main",     1.0),
    ("Dosa",           "main",     1.0),
    ("Poha",           "main",     1.2),   # slightly higher waste
    ("Upma",           "main",     1.5),   # consistently higher waste
    ("Puri",           "main",     0.8),
    ("Rice",           "main",     1.0),
    ("Dal",            "side",     1.0),
    ("Sambar",         "side",     0.9),
    ("Rasam",          "side",     1.1),
    ("Rajma",          "side",     1.3),   # higher waste
    ("Paneer Butter Masala", "main", 0.7), # popular, low waste
    ("Chole",          "side",     1.2),
    ("Aloo Sabzi",     "side",     1.4),   # higher waste
    ("Chapati",        "main",     0.8),
    ("Paratha",        "main",     0.9),
    ("Curd",           "side",     1.0),
    ("Pickle",         "side",     0.5),
    ("Papad",          "side",     0.6),
    ("Kheer",          "dessert",  0.8),
    ("Halwa",          "dessert",  1.1),
    ("Tea",            "beverage", 0.3),
    ("Coffee",         "beverage", 0.3),
    ("Juice",          "beverage", 0.4),
    ("Bread",          "main",     1.0),
    ("Butter",         "side",     0.5),
    ("Egg Curry",      "main",     0.9),
    ("Fried Rice",     "main",     1.1),
    ("Noodles",        "main",     1.3),   # higher waste
    ("Pasta",          "main",     1.4),   # higher waste
    ("Fruit Salad",    "dessert",  0.7),
]

dish_waste_factor = {}
for name, cat, factor in dishes:
    cur.execute(
        "INSERT IGNORE INTO Dish (dish_name, category) VALUES (%s, %s)",
        (name, cat)
    )
    dish_waste_factor[name] = factor

conn.commit()

# Fetch IDs
cur.execute("SELECT meal_type_id, name FROM MealType")
mt_map = {name: mid for mid, name in cur.fetchall()}

cur.execute("SELECT dish_id, dish_name FROM Dish")
dish_map = {name: did for did, name in cur.fetchall()}

# ---------------------------------------------------------------
# 3. Meal menus — which dishes appear in which meal type
# ---------------------------------------------------------------
MENUS = {
    "Breakfast": [
        (["Idli", "Sambar", "Curd", "Tea"],          [8, 5, 3, 10]),
        (["Dosa", "Sambar", "Curd", "Coffee"],        [6, 5, 3, 8]),
        (["Poha", "Tea", "Bread", "Butter"],          [10, 10, 5, 1]),
        (["Upma", "Tea", "Curd"],                     [12, 10, 3]),
        (["Puri", "Aloo Sabzi", "Tea"],               [8, 6, 10]),
        (["Bread", "Butter", "Egg Curry", "Coffee"],  [5, 1, 6, 8]),
    ],
    "Lunch": [
        (["Rice", "Dal", "Sambar", "Rasam", "Curd", "Papad"],         [15, 8, 6, 5, 4, 2]),
        (["Rice", "Rajma", "Rasam", "Curd", "Pickle"],                [15, 10, 5, 4, 1]),
        (["Rice", "Paneer Butter Masala", "Dal", "Curd", "Papad"],    [15, 8, 6, 4, 2]),
        (["Chapati", "Dal", "Aloo Sabzi", "Curd", "Rice"],            [8, 8, 6, 4, 10]),
        (["Rice", "Chole", "Rasam", "Curd", "Pickle"],                [15, 10, 5, 4, 1]),
        (["Chapati", "Egg Curry", "Dal", "Rice", "Curd"],             [8, 8, 6, 10, 4]),
    ],
    "Snacks": [
        (["Tea", "Bread", "Butter"],                  [10, 5, 1]),
        (["Coffee", "Papad", "Pickle"],               [8, 3, 1]),
        (["Tea", "Halwa"],                            [10, 5]),
        (["Juice", "Fruit Salad"],                    [8, 6]),
        (["Tea", "Noodles"],                          [10, 8]),
        (["Coffee", "Pasta"],                         [8, 8]),
    ],
    "Dinner": [
        (["Chapati", "Dal", "Paneer Butter Masala", "Rice", "Curd"],  [10, 8, 8, 12, 4]),
        (["Chapati", "Rajma", "Rice", "Curd", "Papad"],               [10, 10, 12, 4, 2]),
        (["Paratha", "Curd", "Pickle", "Dal"],                        [12, 5, 1, 8]),
        (["Fried Rice", "Dal", "Curd", "Papad"],                      [15, 8, 4, 2]),
        (["Chapati", "Aloo Sabzi", "Dal", "Rice", "Curd"],            [10, 6, 8, 12, 4]),
        (["Chapati", "Chole", "Rice", "Curd", "Kheer"],               [10, 10, 12, 4, 6]),
    ],
}

# ---------------------------------------------------------------
# 4. Generate 4 weeks of meals
# ---------------------------------------------------------------
START_DATE = date(2024, 3, 1)
END_DATE   = date(2024, 3, 28)

random.seed(42)  # reproducible seed

meal_rows = []  # (meal_id, meal_date, meal_type, dishes, served_weights)

cur_date = START_DATE
while cur_date <= END_DATE:
    for mt_name in ["Breakfast", "Lunch", "Snacks", "Dinner"]:
        mt_id = mt_map[mt_name]

        # Insert Meal
        cur.execute(
            "INSERT INTO Meal (meal_date, meal_type_id, source, notes) VALUES (%s, %s, 'manual', 'Simulated seed data')",
            (cur_date, mt_id)
        )
        meal_id = cur.lastrowid

        # Pick a random menu for this meal type
        menu_options = MENUS[mt_name]
        dishes_list, base_weights = random.choice(menu_options)

        # Add slight random variation to weights (±15%)
        served_weights = [
            round(w * random.uniform(0.85, 1.15), 3)
            for w in base_weights
        ]

        # Insert MealMenu rows
        for dish_name, sw in zip(dishes_list, served_weights):
            cur.execute(
                "INSERT IGNORE INTO MealMenu (meal_id, dish_id, served_weight_kg) VALUES (%s, %s, %s)",
                (meal_id, dish_map[dish_name], sw)
            )

        total_served = sum(served_weights)

        # ---- Headcount (estimated events) ----
        # Breakfast/Snacks: 80-120 events; Lunch/Dinner: 150-220
        if mt_name in ("Breakfast", "Snacks"):
            events = random.randint(80, 120)
        else:
            events = random.randint(150, 220)

        cur.execute(
            "INSERT INTO Headcount (meal_id, estimated_events, count_method) VALUES (%s, %s, 'manual')",
            (meal_id, events)
        )

        # ---- Plate Waste ----
        # Base waste rate: 15-25% of served
        # High-waste dishes push it up
        avg_factor = sum(dish_waste_factor.get(d, 1.0) for d in dishes_list) / len(dishes_list)
        base_waste_pct = random.uniform(0.12, 0.22) * avg_factor

        # Weekends have slightly more waste
        if cur_date.weekday() >= 5:
            base_waste_pct *= 1.1

        total_waste = round(total_served * base_waste_pct, 3)
        total_waste = max(0.1, total_waste)  # at least 100g

        cur.execute(
            "INSERT INTO PlateWaste (meal_id, total_waste_kg, source) VALUES (%s, %s, 'manual')",
            (meal_id, total_waste)
        )

        # ---- Dish Leftovers (vessel-level) ----
        for dish_name, sw in zip(dishes_list, served_weights):
            factor = dish_waste_factor.get(dish_name, 1.0)
            leftover = round(sw * random.uniform(0.02, 0.08) * factor, 3)
            cur.execute(
                "INSERT IGNORE INTO DishLeftover (meal_id, dish_id, leftover_kg) VALUES (%s, %s, %s)",
                (meal_id, dish_map[dish_name], leftover)
            )

    conn.commit()
    cur_date += timedelta(days=1)

print(f"Seeded meals from {START_DATE} to {END_DATE}.")
print("Note: All data is SIMULATED for academic demonstration.")

cur.close()
conn.close()
print("Done.")
