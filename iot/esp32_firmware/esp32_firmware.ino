/*
 * MedMonitor smart pill box - ESP32 firmware
 *
 * Polls the Flask server for due doses, lights the matching compartment LED,
 * beeps if the patient doesn't reach in within GRACE_TIME, warns on the wrong
 * compartment, and reports every event back to the server.
 *
 * Buzzer rules (decided in one place, updateBuzzer(), highest priority first):
 *   1. No LED lit + hand in a compartment     -> continuous until the hand is removed
 *   2. Both LEDs lit                          -> continuous until BOTH compartments
 *                                                have been accessed
 *   3. Hand in the wrong (unlit) compartment  -> continuous while the hand is there
 *   4. One LED lit, no response in GRACE_TIME -> intermittent beeping until accessed
 *
 * Setup: copy secrets.example.h to secrets.h (same folder) and fill it in.
 * Libraries: ArduinoJson 7 (Benoit Blanchon), board package "esp32" by Espressif.
 */
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "secrets.h"   // WIFI_SSID, WIFI_PASS, SERVER_URL, DEVICE_ID, DEVICE_KEY

// ---------- Timings (ms) ----------
const unsigned long POLL_INTERVAL = 5000;   // ask the server for due doses every 5 s
const unsigned long GRACE_TIME    = 10000;  // 10 s to reach in before beeping starts
const unsigned long BEEP_PERIOD   = 300;    // intermittent beep: 300 ms on / 300 ms off
const unsigned long WIFI_RETRY    = 10000;  // reconnect attempt interval
const int DEBOUNCE_READS = 3;               // consecutive reads (~30 ms) to count a hand

// ---------- Pin mapping ----------
#define LED1_PIN   18   // slot 1 LED
#define LED2_PIN   19   // slot 2 LED
#define IR1_PIN    21   // FC-51 IR sensor for slot 1 (LOW = hand present)
#define IR2_PIN    22   // FC-51 IR sensor for slot 2
#define BUZZER_PIN 23   // active buzzer (HIGH = on)
#define BUTTON_PIN 4    // reserved, INPUT_PULLUP

struct ActiveReminder {
  int reminder_id;
  int slot;                    // 1 or 2
  unsigned long start_ms;      // when the LED turned on
  bool overdue;                // GRACE_TIME passed without access (server told "reminder_beeping")
  bool warning;                // hand currently in the wrong compartment
  int hand_count;              // debounce counter for the correct compartment
};

ActiveReminder active[2];      // at most one per slot
int activeCount = 0;
unsigned long lastPoll = 0;
unsigned long lastWifiTry = 0;

// Hand readings, debounced, indexed by slot (index 0 unused)
bool hand[3] = {false, false, false};
int handReads[3] = {0, 0, 0};
// After a dose is taken the hand is usually still in the box: ignore that compartment
// until the hand leaves, so it doesn't count as a stray access or a wrong-slot reach.
bool latched[3] = {false, false, false};

bool pairMode = false;         // both LEDs were lit together: buzz until both are accessed
bool strayAlarm = false;       // hand in the box while no LED is lit

// ---------- Helpers ----------
int irPin(int slot) { return slot == 1 ? IR1_PIN : IR2_PIN; }

void setLED(int slot, bool on) {
  digitalWrite(slot == 1 ? LED1_PIN : LED2_PIN, on ? HIGH : LOW);
}

bool slotActive(int slot) {
  for (int i = 0; i < activeCount; ++i) if (active[i].slot == slot) return true;
  return false;
}

// A hand that counts: debounced, and not the leftover hand from a dose just taken
bool freshHand(int slot) { return hand[slot] && !latched[slot]; }

void readSensors() {
  for (int s = 1; s <= 2; ++s) {
    bool raw = digitalRead(irPin(s)) == LOW;            // FC-51 pulls LOW when it sees a hand
    handReads[s] = raw ? min(handReads[s] + 1, DEBOUNCE_READS) : 0;
    hand[s] = handReads[s] >= DEBOUNCE_READS;
    if (!raw) latched[s] = false;                        // hand left: compartment is "clean" again
  }
}

void postEvent(int reminderId, const char* event) {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.begin(String(SERVER_URL) + "/api/device/events");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  JsonDocument doc;
  doc["device_id"] = DEVICE_ID;
  doc["reminder_id"] = reminderId;
  doc["event"] = event;
  String payload;
  serializeJson(doc, payload);
  int code = http.POST(payload);
  if (code == 204 || code == 200) {
    Serial.printf("[INFO] Sent '%s' for reminder %d\n", event, reminderId);
  } else {
    Serial.printf("[ERR] Sending '%s' failed: HTTP %d %s\n", event, code, http.getString().c_str());
  }
  http.end();
}

void startReminder(JsonObject reminder) {
  int id = reminder["reminder_id"] | 0;
  int slot = reminder["slot"] | 0;
  if (id == 0 || (slot != 1 && slot != 2)) return;
  for (int i = 0; i < activeCount; ++i)
    if (active[i].slot == slot || active[i].reminder_id == id) return;  // already handling it
  if (activeCount >= 2) return;
  active[activeCount++] = {id, slot, millis(), false, false, 0};
  setLED(slot, true);
  if (activeCount == 2) {
    pairMode = true;
    Serial.println("[INFO] Both compartments lit: buzzer on until both are accessed");
  }
  postEvent(id, "triggered");
  Serial.printf("[INFO] Reminder %d: slot %d LED on (%s)\n", id, slot, (const char*)(reminder["medicine_name"] | ""));
}

void removeActive(int index) {
  setLED(active[index].slot, false);
  for (int j = index; j < activeCount - 1; ++j) active[j] = active[j + 1];
  activeCount--;
  if (activeCount == 0) pairMode = false;   // both done (taken, or closed by the server)
}

void markAccessed(int i) {
  int slot = active[i].slot;
  Serial.printf("[INFO] Reminder %d: hand detected in slot %d, dose taken\n", active[i].reminder_id, slot);
  latched[slot] = true;
  postEvent(active[i].reminder_id, "accessed");
  removeActive(i);
}

void checkActiveReminders() {
  unsigned long now = millis();
  for (int i = activeCount - 1; i >= 0; --i) {
    ActiveReminder &r = active[i];
    int other = 3 - r.slot;

    // Wrong compartment: hand in a slot that is NOT lit (if both are lit, neither is wrong)
    if (!slotActive(other) && freshHand(other)) {
      if (!r.warning) {
        r.warning = true;
        postEvent(r.reminder_id, "wrong_slot");
        Serial.printf("[WARN] Reminder %d: hand in wrong slot %d\n", r.reminder_id, other);
      }
    } else if (r.warning && !hand[other]) {
      r.warning = false;
    }

    // Correct compartment: dose taken
    if (freshHand(r.slot)) { markAccessed(i); continue; }

    // No response within the grace period
    if (!r.overdue && now - r.start_ms >= GRACE_TIME) {
      r.overdue = true;
      postEvent(r.reminder_id, "reminder_beeping");
      Serial.printf("[INFO] Reminder %d: no response in %lu s, beeping\n", r.reminder_id, GRACE_TIME / 1000);
    }
  }
}

void checkStrayAccess() {
  // Rule 1: nothing is due, but someone reaches into the box
  if (activeCount > 0) { strayAlarm = false; return; }
  bool anyHand = freshHand(1) || freshHand(2);
  if (anyHand && !strayAlarm) {
    strayAlarm = true;
    Serial.printf("[WARN] Box opened with no dose due (slot %d): buzzer on until hand is removed\n",
                  freshHand(1) ? 1 : 2);
  } else if (!anyHand && strayAlarm) {
    strayAlarm = false;
    Serial.println("[INFO] Hand removed, buzzer off");
  }
}

void updateBuzzer() {
  bool on = false;
  bool anyWarning = false, anyOverdue = false;
  for (int i = 0; i < activeCount; ++i) {
    anyWarning |= active[i].warning;
    anyOverdue |= active[i].overdue;
  }
  if (strayAlarm)       on = true;                                   // rule 1
  else if (pairMode)    on = true;                                   // rule 2
  else if (anyWarning)  on = true;                                   // rule 3
  else if (anyOverdue)  on = (millis() / BEEP_PERIOD) % 2 == 0;      // rule 4
  digitalWrite(BUZZER_PIN, on ? HIGH : LOW);
}

void pollServer() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.begin(String(SERVER_URL) + "/api/device/" + String(DEVICE_ID) + "/pending");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  http.setTimeout(4000);
  int code = http.GET();
  if (code != 200) {
    // -1 = server unreachable (wrong IP, firewall, different network); 403 = wrong key/ID
    Serial.printf("[ERR] GET pending failed: HTTP %d\n", code);
    http.end();
    return;
  }
  String payload = http.getString();
  http.end();

  JsonDocument doc;
  if (deserializeJson(doc, payload)) {
    Serial.println("[ERR] Could not parse pending JSON");
    return;
  }
  JsonArray arr = doc.as<JsonArray>();

  // Drop reminders the server no longer lists (marked missed, or handled elsewhere)
  for (int i = activeCount - 1; i >= 0; --i) {
    bool stillPending = false;
    for (JsonObject rem : arr)
      if ((rem["reminder_id"] | 0) == active[i].reminder_id) { stillPending = true; break; }
    if (!stillPending) {
      Serial.printf("[INFO] Reminder %d closed by server, LED off\n", active[i].reminder_id);
      removeActive(i);
    }
  }
  for (JsonObject rem : arr) startReminder(rem);
}

void connectWifi(bool blocking) {
  if (WiFi.status() == WL_CONNECTED) return;
  if (!blocking && millis() - lastWifiTry < WIFI_RETRY) return;
  lastWifiTry = millis();
  Serial.printf("[INFO] Connecting to WiFi '%s'", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) { delay(500); Serial.print('.'); }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("[INFO] Connected. ESP32 IP: %s  Server: %s  Device: %d\n",
                  WiFi.localIP().toString().c_str(), SERVER_URL, DEVICE_ID);
  } else {
    Serial.println("[ERR] WiFi failed (check SSID/password; network must be 2.4 GHz). Retrying...");
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED1_PIN, OUTPUT);
  pinMode(LED2_PIN, OUTPUT);
  pinMode(IR1_PIN, INPUT);
  pinMode(IR2_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  digitalWrite(LED1_PIN, LOW);
  digitalWrite(LED2_PIN, LOW);
  digitalWrite(BUZZER_PIN, LOW);

  // Power-on self test: blink both LEDs and chirp once so wiring can be checked
  setLED(1, true); setLED(2, true); digitalWrite(BUZZER_PIN, HIGH); delay(150);
  digitalWrite(BUZZER_PIN, LOW); delay(350); setLED(1, false); setLED(2, false);

  WiFi.mode(WIFI_STA);
  connectWifi(true);
}

void loop() {
  connectWifi(false);
  if (millis() - lastPoll >= POLL_INTERVAL) {
    lastPoll = millis();
    pollServer();
  }
  readSensors();
  checkActiveReminders();
  checkStrayAccess();
  updateBuzzer();
  delay(10);
}
