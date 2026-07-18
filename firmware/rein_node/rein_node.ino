#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <Adafruit_VL53L1X.h>
#include <ESP32Servo.h>

// Adjust these pins to match the selected ESP32-S3 development board.
constexpr int PIN_SDA = 8;
constexpr int PIN_SCL = 9;
constexpr int PIN_SERVO = 6;
constexpr int PIN_LED_YELLOW = 2;
constexpr int PIN_LED_RED = 3;
constexpr int PIN_BUZZER = 7;

constexpr int GATE_OPEN_ANGLE = 90;
constexpr int GATE_CLOSED_ANGLE = 5;
constexpr float SENSOR_TO_FLOOR_MM = 180.0f;
constexpr float DEMO_CLOSE_LEVEL_MM = 80.0f;
constexpr unsigned long UPLOAD_INTERVAL_MS = 500;

const char* WIFI_SSID = "YOUR_WIFI";
const char* WIFI_PASSWORD = "YOUR_PASSWORD";
const char* SERVER_BASE = "http://192.168.1.100:8000";
const char* DEVICE_ID = "rein-node-01";
const char* DEVICE_KEY = "rein-demo-device-key";

Adafruit_VL53L1X distanceSensor;
Servo gateServo;
unsigned long lastUploadAt = 0;
uint32_t sequenceNumber = 0;

void setWarningMode(bool yellow, bool red, bool buzzer) {
  digitalWrite(PIN_LED_YELLOW, yellow ? HIGH : LOW);
  digitalWrite(PIN_LED_RED, red ? HIGH : LOW);
  digitalWrite(PIN_BUZZER, buzzer ? HIGH : LOW);
}

void executeCommand(const String& command) {
  if (command == "CLOSE_GATE") {
    gateServo.write(GATE_CLOSED_ANGLE);
    setWarningMode(false, true, true);
  } else if (command == "OPEN_GATE") {
    gateServo.write(GATE_OPEN_ANGLE);
    setWarningMode(false, false, false);
  } else if (command == "WARNING_MODE") {
    setWarningMode(true, false, true);
  }
}

void acknowledgeCommand(int commandId, const char* status) {
  if (WiFi.status() != WL_CONNECTED || commandId <= 0) return;
  HTTPClient http;
  String url = String(SERVER_BASE) + "/api/v1/device/commands/" + commandId + "/ack";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  String body = String("{\"status\":\"") + status + "\"}";
  http.POST(body);
  http.end();
}

void processServerResponse(const String& response) {
  JsonDocument document;
  if (deserializeJson(document, response)) return;
  JsonVariant pending = document["pending_command"];
  if (pending.isNull()) return;
  int commandId = pending["id"] | 0;
  String command = pending["command"] | "";
  if (command.length() == 0) return;
  executeCommand(command);
  acknowledgeCommand(commandId, "ACKNOWLEDGED");
}

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long startedAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startedAt < 15000) {
    delay(250);
  }
}

float readDistanceMm() {
  if (!distanceSensor.dataReady()) return NAN;
  int16_t distance = distanceSensor.distance();
  distanceSensor.clearInterrupt();
  return distance > 0 ? static_cast<float>(distance) : NAN;
}

void uploadTelemetry(float distanceMm, float waterLevelMm) {
  if (WiFi.status() != WL_CONNECTED) {
    connectWifi();
    return;
  }

  JsonDocument document;
  document["device_id"] = DEVICE_ID;
  document["seq"] = sequenceNumber++;
  document["uptime_ms"] = millis();
  if (!isnan(distanceMm)) document["distance_mm"] = distanceMm;
  document["water_level_mm"] = waterLevelMm;
  document["rssi"] = WiFi.RSSI();

  String body;
  serializeJson(document, body);
  HTTPClient http;
  http.begin(String(SERVER_BASE) + "/api/v1/telemetry/water");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", DEVICE_KEY);
  int statusCode = http.POST(body);
  if (statusCode >= 200 && statusCode < 300) {
    processServerResponse(http.getString());
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED_YELLOW, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  gateServo.attach(PIN_SERVO);
  gateServo.write(GATE_OPEN_ANGLE);
  setWarningMode(false, false, false);

  Wire.begin(PIN_SDA, PIN_SCL);
  if (distanceSensor.begin(0x29, &Wire)) {
    distanceSensor.startRanging();
  }
  connectWifi();
}

void loop() {
  float distanceMm = readDistanceMm();
  float waterLevelMm = isnan(distanceMm) ? 0.0f : max(0.0f, SENSOR_TO_FLOOR_MM - distanceMm);

  // The single water-level sensor raises alarms locally. Gate closure still requires
  // the server to confirm that the tunnel vehicle count is zero.
  if (waterLevelMm >= DEMO_CLOSE_LEVEL_MM) {
    setWarningMode(false, true, true);
  } else if (waterLevelMm >= 40.0f) {
    setWarningMode(true, false, true);
  } else {
    setWarningMode(false, false, false);
  }

  if (millis() - lastUploadAt >= UPLOAD_INTERVAL_MS) {
    lastUploadAt = millis();
    uploadTelemetry(distanceMm, waterLevelMm);
  }
  delay(20);
}
