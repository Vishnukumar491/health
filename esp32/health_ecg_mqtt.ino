#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"

// ===================== WiFi + MQTT =====================
const char* ssid = "Vishnu";
const char* password = "drowssap";
const char* mqtt_server = "10.37.115.34";
const int mqtt_port = 1883;
const char* mqtt_topic = "health/data";
const char* device_id = "dev1";

WiFiClient espClient;
PubSubClient client(espClient);
unsigned long lastMsg = 0;

// ===================== ECG =====================
const int ecgPin = 34; // analog pin for AD8232 ECG

// ===================== MAX30102 =====================
MAX30105 particleSensor;
#define SDA_PIN 25
#define SCL_PIN 26
#define BUFFER_SIZE 100

uint32_t irBuffer[BUFFER_SIZE];
uint32_t redBuffer[BUFFER_SIZE];

// Heart rate averaging (PBA-style)
const byte RATE_SIZE = 4; 
byte rates[RATE_SIZE]; 
byte rateSpot = 0;
int beatAvg = 0;

// ===================== Temperature (LM35) =====================
const int tempPin = 32; // analog pin for LM35
float temperatureC = 0;

// ===================== WiFi setup =====================
void setup_wifi() {
  Serial.begin(115200);
  delay(100);
  Serial.print("Connecting to ");
  Serial.println(ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected. IP: ");
  Serial.println(WiFi.localIP());
}

// ===================== MQTT reconnect =====================
void reconnect() {
  while (!client.connected()) {
    Serial.print("Connecting to MQTT...");
    if (client.connect(("ESP32Client-" + String(device_id)).c_str())) {
      Serial.println("connected");
    } else {
      Serial.print("failed, rc=");
      Serial.print(client.state());
      delay(2000);
    }
  }
}

// ===================== Setup =====================
void setup() {
  pinMode(ecgPin, INPUT);
  pinMode(tempPin, INPUT);

  setup_wifi();
  client.setServer(mqtt_server, mqtt_port);

  // MAX30102 setup
  Wire.begin(SDA_PIN, SCL_PIN);
  pinMode(SDA_PIN, INPUT_PULLUP);
  pinMode(SCL_PIN, INPUT_PULLUP);

  if (!particleSensor.begin(Wire, I2C_SPEED_STANDARD, 0x57)) {
    Serial.println("MAX30102 not found. Check wiring/power!");
    while (1);
  }

  particleSensor.setup();
  particleSensor.setPulseAmplitudeRed(0x3F);
  particleSensor.setPulseAmplitudeIR(0x3F);
  particleSensor.setPulseAmplitudeGreen(0);

  Serial.println("MAX30102 initialized. Place your finger on it...");
}

// ===================== Loop =====================
void loop() {
  if (!client.connected()) reconnect();
  client.loop();

  unsigned long now = millis();
  if (now - lastMsg > 2000) { // send every 2 seconds
    lastMsg = now;

    // --------- ECG ---------
    int ecgValue = analogRead(ecgPin);

    // --------- Temperature (LM35) ---------
    int tempRaw = analogRead(tempPin);
    float voltage = tempRaw * (3.3 / 4095.0);
    temperatureC = voltage * 100.0;

    // --------- MAX30102 SpO2 + HR ---------
    for (int i = 0; i < BUFFER_SIZE; i++) {
      while (!particleSensor.check());
      redBuffer[i] = particleSensor.getRed();
      irBuffer[i] = particleSensor.getIR();
      delay(5);
    }

    int32_t spo2;
    int8_t validSPO2;
    int32_t heartRate;
    int8_t validHeartRate;

    maxim_heart_rate_and_oxygen_saturation(irBuffer, BUFFER_SIZE, redBuffer,
                                           &spo2, &validSPO2,
                                           &heartRate, &validHeartRate);

    // PBA-style heart rate smoothing
    if (validHeartRate && heartRate > 20 && heartRate < 255) {
      rates[rateSpot++] = (byte)heartRate;
      rateSpot %= RATE_SIZE;

      beatAvg = 0;
      for (byte x = 0; x < RATE_SIZE; x++) beatAvg += rates[x];
      beatAvg /= RATE_SIZE;
    }

    // --------- MQTT JSON ---------
    StaticJsonDocument<256> doc;
    doc["device_id"] = device_id;
    doc["heart_rate"] = beatAvg;
    doc["spo2"] = validSPO2 ? spo2 : -1;
    doc["temperature"] = temperatureC;
    doc["ecg"] = ecgValue;

    char buf[256];
    serializeJson(doc, buf);

    if (client.publish(mqtt_topic, buf)) {
      Serial.println("Published: ");
      Serial.println(buf);
    } else {
      Serial.println("Publish failed");
    }
  }
}
