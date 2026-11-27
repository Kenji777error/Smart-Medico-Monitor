// Local secrets for the pill box firmware. Copy to secrets.h and fill in.
#pragma once

#define WIFI_SSID   "YourWiFiName"     // 2.4 GHz network (ESP32 can't join 5 GHz)
#define WIFI_PASS   "YourWiFiPassword"

// Your laptop's IP on that SAME network (run `ipconfig` -> IPv4 Address), port 5000
#define SERVER_URL  "http://192.168.x.x:5000"

// Must match a row on the admin Devices page (ID column + API key)
#define DEVICE_ID   1
#define DEVICE_KEY  "devkey001"
