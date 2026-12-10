// Crop Water Automation - ESP32 firmware
// Libraries: "DHT sensor library" (Adafruit) + "Adafruit Unified Sensor"
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <DHT.h>

// ---- CHANGE THESE ----
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
const char* SERVER_URL = "https://YOUR-APP.onrender.com/api/data";  // your deployed link + /api/data
const float TANK_DEPTH_CM = 20.0;   // must match app.py
const int SOIL_DRY_RAW = 4095;      // calibrate: sensor in dry air
const int SOIL_WET_RAW = 1500;      // calibrate: sensor in water
const bool RELAY_ACTIVE_LOW = true; // most relay modules are active-low

// ---- PINS ----
#define DHT_PIN 4
#define TANK_TRIG 5
#define TANK_ECHO 18
#define PLANT_TRIG 19
#define PLANT_ECHO 21
#define RAIN_PIN 34   // DO pin of rain sensor (LOW = rain)
#define SOIL_PIN 35   // AO pin of soil moisture sensor
#define LDR_PIN 32    // LDR with voltage divider
#define RELAY_PIN 26

DHT dht(DHT_PIN, DHT11);

float readDistanceCm(int trig, int echo) {
  digitalWrite(trig, LOW);  delayMicroseconds(2);
  digitalWrite(trig, HIGH); delayMicroseconds(10);
  digitalWrite(trig, LOW);
  long us = pulseIn(echo, HIGH, 30000);
  if (us == 0) return -1;
  return us * 0.0343 / 2.0;
}

void setPump(bool on) {
  bool level = RELAY_ACTIVE_LOW ? !on : on;
  digitalWrite(RELAY_PIN, level ? HIGH : LOW);
}

void setup() {
  Serial.begin(115200);
  pinMode(TANK_TRIG, OUTPUT); pinMode(TANK_ECHO, INPUT);
  pinMode(PLANT_TRIG, OUTPUT); pinMode(PLANT_ECHO, INPUT);
  pinMode(RAIN_PIN, INPUT);
  pinMode(RELAY_PIN, OUTPUT);
  setPump(false);
  dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println("\nWiFi connected");
}

void loop() {
  float tankDist = readDistanceCm(TANK_TRIG, TANK_ECHO);
  float plantDist = readDistanceCm(PLANT_TRIG, PLANT_ECHO);
  int rain = (digitalRead(RAIN_PIN) == LOW) ? 1 : 0;
  int soilPct = constrain(map(analogRead(SOIL_PIN), SOIL_DRY_RAW, SOIL_WET_RAW, 0, 100), 0, 100);
  int ldrPct = map(analogRead(LDR_PIN), 0, 4095, 0, 100);
  float t = dht.readTemperature(), h = dht.readHumidity();
  if (isnan(t)) t = 0;
  if (isnan(h)) h = 0;
  if (tankDist < 0) tankDist = TANK_DEPTH_CM;  // no echo = treat as empty

  // Local logic = fallback when server is unreachable
  float tankPct = constrain((TANK_DEPTH_CM - tankDist) / TANK_DEPTH_CM * 100.0, 0, 100);
  bool pumpOn = !(rain || tankPct < 10);

  char body[256];
  snprintf(body, sizeof(body),
    "{\"tank_distance_cm\":%.1f,\"plant_distance_cm\":%.1f,\"rain\":%d,"
    "\"soil_percent\":%d,\"temperature\":%.1f,\"humidity\":%.1f,\"ldr_percent\":%d}",
    tankDist, plantDist < 0 ? 100.0 : plantDist, rain, soilPct, t, h, ldrPct);

  if (WiFi.status() == WL_CONNECTED) {
    WiFiClientSecure client;
    client.setInsecure();  // skip certificate check (fine for a college project)
    HTTPClient http;
    http.begin(client, SERVER_URL);
    http.addHeader("Content-Type", "application/json");
    int code = http.POST(body);
    if (code == 200) {
      String resp = http.getString();           // {"pump":"ON",...}
      pumpOn = resp.indexOf("\"ON\"") >= 0;     // obey website decision (auto/manual)
    }
    Serial.printf("POST %d  pump=%s  tank=%.0f%%\n", code, pumpOn ? "ON" : "OFF", tankPct);
    http.end();
  } else {
    WiFi.reconnect();
  }
  setPump(pumpOn);
  delay(3000);
}
