#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <time.h>

// ---------- Configuration (read from .env when flashing, but also defined here for compile) ----------
#ifndef WIFI_SSID
#define WIFI_SSID "Sreeha's S24+"
#endif
#ifndef WIFI_PASS
#define WIFI_PASS "lovely262011464"
#endif
#ifndef SERVER_URL
#define SERVER_URL "http://YOUR_SERVER_IP:5000"
#endif
#ifndef DEVICE_KEY
#define DEVICE_KEY "devkey001"
#endif
#ifndef DEVICE_ID
#define DEVICE_ID 1
#endif
// timings (ms)
const unsigned long POLL_INTERVAL = 5000;      // poll /pending every 5 s
const unsigned long GRACE_TIME = 10000;        // 10 s to place hand
const unsigned long BEEP_ON = 300;            // beep pattern
const unsigned long BEEP_OFF = 300;

// ---------- Pin mapping (as per spec) ----------
#define LED1_PIN 18   // slot 1 (blue)
#define LED2_PIN 19   // slot 2 (white)
#define IR1_PIN  21   // FC‑51 sensor for slot 1 (LOW = hand)
#define IR2_PIN  22   // FC‑51 sensor for slot 2
#define BUZZER_PIN 23 // active buzzer (HIGH = on)
#define BUTTON_PIN 4  // reserved, INPUT_PULLUP (not used)

// ---------- Data structures ----------
struct ActiveReminder {
  int reminder_id;      // server reminder id
  int slot;             // 1 or 2
  unsigned long start_ms;   // when LED turned on (GRACE period start)
  bool beeping;        // true if we have entered beeping state
  unsigned long beep_toggle_ms; // last toggle time for beep pattern
  bool beep_on;        // current buzzer level
  bool warning;        // wrong‑slot warning active
  int hand_detect_count; // consecutive low reads
};

// max two concurrent reminders (one per slot)
ActiveReminder active[2];
int activeCount = 0;

unsigned long lastPoll = 0;

// ---------- Helper functions ----------
bool handDetected(int irPin) {
  // FC‑51 outputs LOW when object present
  return digitalRead(irPin) == LOW;
}

void postEvent(int reminderId, const char* event) {
  if (WiFi.status() != WL_CONNECTED) return; // cannot send
  HTTPClient http;
  String url = String(SERVER_URL) + "/api/device/events";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  StaticJsonDocument<256> doc;
  doc["device_id"] = DEVICE_ID;
  doc["reminder_id"] = reminderId;
  doc["event"] = event;
  String payload;
  serializeJson(doc, payload);
  int httpCode = http.POST(payload);
  if (httpCode != 204 && httpCode != 200) {
    Serial.printf("[ERR] POST %s failed, code %d\n", event, httpCode);
  } else {
    Serial.printf("[INFO] Posted %s for reminder %d\n", event, reminderId);
  }
  http.end();
}

void turnOnLED(int slot) {
  if (slot == 1) digitalWrite(LED1_PIN, HIGH);
  else if (slot == 2) digitalWrite(LED2_PIN, HIGH);
}

void turnOffLED(int slot) {
  if (slot == 1) digitalWrite(LED1_PIN, LOW);
  else if (slot == 2) digitalWrite(LED2_PIN, LOW);
}

void startReminder(const JsonObject& reminder) {
  // reminder JSON contains id, slot, medicine_name, status (should be due/triggered/beeping)
  int id = reminder["reminder_id"] | reminder["id"]; // API returns reminder_id field
  int slot = reminder["slot"];
  // prevent duplicate slot active
  for (int i = 0; i < activeCount; ++i) {
    if (active[i].slot == slot) return; // already handled
  }
  // add to active array (simple linear add)
  if (activeCount < 2) {
    active[activeCount] = {id, slot, millis(), false, 0, false, false, 0};
    activeCount++;
    turnOnLED(slot);
    postEvent(id, "triggered");
    Serial.printf("[INFO] Reminder %d (slot %d) triggered, LED ON\n", id, slot);
  }
}

void removeActive(int index) {
  // turn off LED, clean up slot
  turnOffLED(active[index].slot);
  // shift remaining
  for (int j = index; j < activeCount - 1; ++j) {
    active[j] = active[j + 1];
  }
  activeCount--;
}

void checkActiveReminders() {
  unsigned long now = millis();
  for (int i = activeCount - 1; i >= 0; --i) {
    ActiveReminder &r = active[i];
    // Determine which IR pin belongs to this slot
    int myIR = (r.slot == 1) ? IR1_PIN : IR2_PIN;
    int otherIR = (r.slot == 1) ? IR2_PIN : IR1_PIN;

    // ---------- Wrong‑slot detection ----------
    // Only when exactly one LED is on (activeCount == 1)
    if (activeCount == 1 && !r.warning) {
      if (handDetected(otherIR)) {
        // start warning tone (continuous buzzer)
        digitalWrite(BUZZER_PIN, HIGH);
        r.warning = true;
        postEvent(r.reminder_id, "wrong_slot");
        Serial.printf("[WARN] Wrong slot detected for reminder %d (hand on slot %d)\n", r.reminder_id, (r.slot==1?2:1));
      }
    }
    // Stop warning when hand leaves the wrong slot
    if (r.warning && !handDetected(otherIR)) {
      digitalWrite(BUZZER_PIN, LOW);
      r.warning = false;
    }

    // ---------- Grace period & beeping ----------
    if (!r.beeping) {
      // During grace period we look for hand on the correct IR
      if (handDetected(myIR)) {
        r.hand_detect_count++;
        if (r.hand_detect_count >= 3) { // three consecutive reads ≈ 150 ms
          // successful access
          turnOffLED(r.slot);
          postEvent(r.reminder_id, "accessed");
          Serial.printf("[INFO] Reminder %d accessed, LED OFF\n", r.reminder_id);
          removeActive(i);
          continue; // go to next active
        }
      } else {
        r.hand_detect_count = 0;
      }
      // Check grace timeout
      if (now - r.start_ms >= GRACE_TIME) {
        // start beeping
        r.beeping = true;
        r.beep_toggle_ms = now;
        r.beep_on = true;
        digitalWrite(BUZZER_PIN, HIGH);
        postEvent(r.reminder_id, "reminder_beeping");
        Serial.printf("[INFO] Reminder %d entered beeping state\n", r.reminder_id);
      }
    } else { // beeping state
      // maintain beep pattern
      unsigned long interval = r.beep_on ? BEEP_ON : BEEP_OFF;
      if (now - r.beep_toggle_ms >= interval) {
        r.beep_on = !r.beep_on;
        digitalWrite(BUZZER_PIN, r.beep_on ? HIGH : LOW);
        r.beep_toggle_ms = now;
      }
      // Hand detection during beeping (same slot)
      if (handDetected(myIR)) {
        r.hand_detect_count++;
        if (r.hand_detect_count >= 3) {
          // stop beeping, mark accessed
          digitalWrite(BUZZER_PIN, LOW);
          turnOffLED(r.slot);
          postEvent(r.reminder_id, "accessed");
          Serial.printf("[INFO] Reminder %d accessed after beeping, LED OFF\n", r.reminder_id);
          removeActive(i);
          continue;
        }
      } else {
        r.hand_detect_count = 0;
      }
    }
  }
}

void pollServer() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  String url = String(SERVER_URL) + "/api/device/" + String(DEVICE_ID) + "/pending";
  http.begin(url);
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int httpCode = http.GET();
  if (httpCode != 200) {
    Serial.printf("[ERR] GET pending failed, code %d\n", httpCode);
    http.end();
    return;
  }
  String payload = http.getString();
  http.end();
  // parse JSON array
  DynamicJsonDocument doc(1024);
  DeserializationError err = deserializeJson(doc, payload);
  if (err) {
    Serial.println("[ERR] Failed to parse pending JSON");
    return;
  }
  JsonArray arr = doc.as<JsonArray>();
  for (JsonObject reminder : arr) {
    startReminder(reminder);
  }
}

void syncTime() {
  // Use NTP to set system time (UTC)
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo)) {
    Serial.println("[WARN] Failed to obtain time");
    return;
  }
  Serial.println(&timeinfo, "[INFO] Time synced: %Y-%m-%d %H:%M:%S");
}

void setup() {
  Serial.begin(115200);
  // pin setup
  pinMode(LED1_PIN, OUTPUT);
  pinMode(LED2_PIN, OUTPUT);
  pinMode(IR1_PIN, INPUT);
  pinMode(IR2_PIN, INPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(BUTTON_PIN, INPUT_PULLUP); // reserved
  digitalWrite(LED1_PIN, LOW);
  digitalWrite(LED2_PIN, LOW);
  digitalWrite(BUZZER_PIN, LOW);

  // WiFi connection
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  Serial.print("[INFO] Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print('.');
  }
  Serial.println();
  Serial.print("[INFO] Connected, IP: ");
  Serial.println(WiFi.localIP());
  syncTime();
}

void loop() {
  unsigned long now = millis();
  // poll server every POLL_INTERVAL
  if (now - lastPoll >= POLL_INTERVAL) {
    lastPoll = now;
    pollServer();
  }
  // handle active reminders (LEDs, buzzer, IR logic)
  checkActiveReminders();
  // short non‑blocking delay
  delay(10);
}
