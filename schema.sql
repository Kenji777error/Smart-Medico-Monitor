-- =============================================================
-- Mess Food Optimisation Tracker — Database Schema
-- DBMS Lab Project | 3NF design with PKs, FKs, indexes
-- =============================================================

CREATE DATABASE IF NOT EXISTS mess_tracker;
USE mess_tracker;

-- ---------------------------------------------------------------
-- MealType: configurable meal slots (Breakfast, Lunch, etc.)
-- Users can add/rename/remove these from the Settings screen.
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS MealType (
    meal_type_id   INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(50) NOT NULL UNIQUE,
    typical_start_time TIME,
    sort_order     INT DEFAULT 0,
    is_active      BOOLEAN DEFAULT TRUE
);

-- ---------------------------------------------------------------
-- Dish: master list of dishes served in the mess
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Dish (
    dish_id    INT AUTO_INCREMENT PRIMARY KEY,
    dish_name  VARCHAR(100) NOT NULL UNIQUE,
    category   VARCHAR(50)   -- e.g. 'main', 'side', 'dessert', 'beverage'
);

-- ---------------------------------------------------------------
-- Meal: one row per meal event (Breakfast on 2024-01-15, etc.)
-- source tells us how the record was created.
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Meal (
    meal_id       INT AUTO_INCREMENT PRIMARY KEY,
    meal_date     DATE NOT NULL,
    meal_type_id  INT NOT NULL,
    source        ENUM('sensor', 'manual', 'upload') DEFAULT 'manual',
    notes         TEXT,
    FOREIGN KEY (meal_type_id) REFERENCES MealType(meal_type_id)
);

-- Index for fast date-range and meal-type queries (used everywhere)
CREATE INDEX idx_meal_date        ON Meal(meal_date);
CREATE INDEX idx_meal_type_id     ON Meal(meal_type_id);

-- ---------------------------------------------------------------
-- MealMenu: which dishes were served in a meal, and how much
-- served_weight_kg = total weight cooked/served for that dish
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS MealMenu (
    meal_id           INT NOT NULL,
    dish_id           INT NOT NULL,
    served_weight_kg  DECIMAL(8,3) NOT NULL DEFAULT 0,
    PRIMARY KEY (meal_id, dish_id),
    FOREIGN KEY (meal_id)  REFERENCES Meal(meal_id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id)  REFERENCES Dish(dish_id)
);

-- ---------------------------------------------------------------
-- Headcount: estimated number of plate-dumping events per meal
-- IMPORTANT: these are ESTIMATES, not exact headcounts.
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Headcount (
    meal_id           INT PRIMARY KEY,
    estimated_events  INT,
    count_method      ENUM('load_cell_jumps', 'manual', 'mess_staff_estimate'),
    FOREIGN KEY (meal_id) REFERENCES Meal(meal_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------
-- PlateWaste: total mixed bin weight per meal
-- All plate waste goes into ONE common bin — we cannot tell
-- which dish caused the waste from this table alone.
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS PlateWaste (
    waste_id      INT AUTO_INCREMENT PRIMARY KEY,
    meal_id       INT NOT NULL,
    total_waste_kg DECIMAL(8,3) NOT NULL,
    recorded_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    source        ENUM('sensor', 'manual', 'upload') DEFAULT 'manual',
    FOREIGN KEY (meal_id) REFERENCES Meal(meal_id) ON DELETE CASCADE
);

-- ---------------------------------------------------------------
-- DishLeftover: leftover weighed in each serving vessel separately
-- This is the ONLY direct dish-level evidence we have.
-- leftover_kg / served_weight_kg = vessel leftover ratio per dish
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS DishLeftover (
    meal_id      INT NOT NULL,
    dish_id      INT NOT NULL,
    leftover_kg  DECIMAL(8,3) NOT NULL DEFAULT 0,
    PRIMARY KEY (meal_id, dish_id),
    FOREIGN KEY (meal_id)  REFERENCES Meal(meal_id) ON DELETE CASCADE,
    FOREIGN KEY (dish_id)  REFERENCES Dish(dish_id)
);

-- ---------------------------------------------------------------
-- AlertSetting: key-value store for configurable thresholds
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS AlertSetting (
    setting_key   VARCHAR(50) PRIMARY KEY,
    setting_value VARCHAR(200) NOT NULL
);

-- ---------------------------------------------------------------
-- Alert: fired automatically by trigger or manually
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Alert (
    alert_id    INT AUTO_INCREMENT PRIMARY KEY,
    meal_id     INT,
    alert_type  ENUM('high_waste', 'data_quality') NOT NULL,
    message     TEXT,
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    is_resolved BOOLEAN DEFAULT FALSE,
    FOREIGN KEY (meal_id) REFERENCES Meal(meal_id) ON DELETE SET NULL
);

-- ---------------------------------------------------------------
-- UploadBatch: tracks each timetable CSV/XLSX upload
-- Allows the user to undo (delete) an entire upload.
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS UploadBatch (
    batch_id     INT AUTO_INCREMENT PRIMARY KEY,
    filename     VARCHAR(255),
    uploaded_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
    rows_ok      INT DEFAULT 0,
    rows_failed  INT DEFAULT 0
);

-- Add batch_id FK to Meal so we know which upload created it
ALTER TABLE Meal ADD COLUMN batch_id INT DEFAULT NULL;
ALTER TABLE Meal ADD FOREIGN KEY (batch_id) REFERENCES UploadBatch(batch_id) ON DELETE SET NULL;

-- =============================================================
-- VIEW: v_meal_summary
-- Gives a complete summary per meal in one query.
-- Used by the Dashboard and Trends pages.
-- =============================================================
CREATE OR REPLACE VIEW v_meal_summary AS
SELECT
    m.meal_id,
    m.meal_date,
    mt.name                                          AS meal_type,
    mt.sort_order,
    -- Total food served = sum of all dish weights in that meal
    COALESCE(SUM(mm.served_weight_kg), 0)            AS total_served_kg,
    -- Total plate waste from the common bin
    COALESCE(pw.total_waste_kg, 0)                   AS total_waste_kg,
    -- Waste % = waste / served * 100  (NULL-safe: 0 if no food served)
    CASE
        WHEN COALESCE(SUM(mm.served_weight_kg), 0) = 0 THEN NULL
        ELSE ROUND(
            COALESCE(pw.total_waste_kg, 0) /
            SUM(mm.served_weight_kg) * 100, 2)
    END                                              AS waste_percent_of_served,
    -- Estimated plate-dumping events (NOT exact headcount)
    hc.estimated_events,
    hc.count_method,
    -- Waste per estimated diner in grams (guard: NULL if events = 0)
    CASE
        WHEN COALESCE(hc.estimated_events, 0) = 0 THEN NULL
        ELSE ROUND(
            COALESCE(pw.total_waste_kg, 0) * 1000 /
            hc.estimated_events, 1)
    END                                              AS waste_g_per_event,
    m.source,
    m.notes
FROM Meal m
JOIN MealType mt ON m.meal_type_id = mt.meal_type_id
LEFT JOIN MealMenu mm ON m.meal_id = mm.meal_id
LEFT JOIN (
    -- Use the latest PlateWaste record per meal
    SELECT meal_id, total_waste_kg
    FROM PlateWaste
    WHERE waste_id IN (
        SELECT MAX(waste_id) FROM PlateWaste GROUP BY meal_id
    )
) pw ON m.meal_id = pw.meal_id
LEFT JOIN Headcount hc ON m.meal_id = hc.meal_id
GROUP BY
    m.meal_id, m.meal_date, mt.name, mt.sort_order,
    pw.total_waste_kg, hc.estimated_events, hc.count_method,
    m.source, m.notes;

-- =============================================================
-- TRIGGER: trg_high_waste_alert
-- Fires AFTER a PlateWaste row is inserted.
-- Inserts a 'high_waste' alert ONLY ONCE per meal if:
--   (a) waste % of served > threshold, OR
--   (b) waste per event > threshold
-- The thresholds are read from AlertSetting.
-- =============================================================
DELIMITER $$

CREATE TRIGGER trg_high_waste_alert
AFTER INSERT ON PlateWaste
FOR EACH ROW
BEGIN
    DECLARE v_served_kg      DECIMAL(8,3) DEFAULT 0;
    DECLARE v_waste_pct      DECIMAL(8,2) DEFAULT 0;
    DECLARE v_events         INT DEFAULT 0;
    DECLARE v_waste_g_event  DECIMAL(10,2) DEFAULT 0;
    DECLARE v_pct_threshold  DECIMAL(8,2) DEFAULT 30.0;
    DECLARE v_gpd_threshold  DECIMAL(8,2) DEFAULT 150.0;
    DECLARE v_already_alerted INT DEFAULT 0;

    -- Read configurable thresholds (default 30% and 150 g/event)
    SELECT CAST(setting_value AS DECIMAL(8,2))
      INTO v_pct_threshold
      FROM AlertSetting WHERE setting_key = 'high_waste_pct_threshold'
      LIMIT 1;

    SELECT CAST(setting_value AS DECIMAL(8,2))
      INTO v_gpd_threshold
      FROM AlertSetting WHERE setting_key = 'high_waste_gpd_threshold'
      LIMIT 1;

    -- Get total served for this meal
    SELECT COALESCE(SUM(served_weight_kg), 0)
      INTO v_served_kg
      FROM MealMenu WHERE meal_id = NEW.meal_id;

    -- Calculate waste %
    IF v_served_kg > 0 THEN
        SET v_waste_pct = NEW.total_waste_kg / v_served_kg * 100;
    END IF;

    -- Get estimated events
    SELECT COALESCE(estimated_events, 0)
      INTO v_events
      FROM Headcount WHERE meal_id = NEW.meal_id;

    -- Calculate waste per event (g)
    IF v_events > 0 THEN
        SET v_waste_g_event = NEW.total_waste_kg * 1000 / v_events;
    END IF;

    -- Check if an alert already exists for this meal (fire only once)
    SELECT COUNT(*) INTO v_already_alerted
      FROM Alert
      WHERE meal_id = NEW.meal_id AND alert_type = 'high_waste';

    -- Insert alert only if thresholds exceeded and not already alerted
    IF v_already_alerted = 0 THEN
        IF v_waste_pct > v_pct_threshold THEN
            INSERT INTO Alert (meal_id, alert_type, message)
            VALUES (
                NEW.meal_id,
                'high_waste',
                CONCAT('Waste is ', ROUND(v_waste_pct, 1),
                       '% of food served, exceeding the ',
                       v_pct_threshold, '% threshold.')
            );
        ELSEIF v_events > 0 AND v_waste_g_event > v_gpd_threshold THEN
            INSERT INTO Alert (meal_id, alert_type, message)
            VALUES (
                NEW.meal_id,
                'high_waste',
                CONCAT('Waste per estimated diner is ',
                       ROUND(v_waste_g_event, 1),
                       'g, exceeding the ', v_gpd_threshold, 'g threshold.')
            );
        END IF;
    END IF;
END$$

DELIMITER ;

-- =============================================================
-- Default AlertSettings
-- =============================================================
INSERT INTO AlertSetting (setting_key, setting_value) VALUES
    ('high_waste_pct_threshold',  '30'),
    ('high_waste_gpd_threshold',  '150'),
    ('dish_min_sample_size',      '5'),
    ('cost_per_kg',               '80'),
    ('plate_event_weight_g',      '50'),
    ('plate_event_settling_ms',   '2000'),
    ('demo_mode',                 'false')
ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value);
