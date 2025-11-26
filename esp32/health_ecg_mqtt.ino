#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"
#include <math.h>

// ===================== WiFi + MQTT =====================
const char* ssid        = "Vishnu";
const char* password    = "drowssap";
const char* mqtt_server = "10.238.192.34";
const int   mqtt_port   = 1883;
const char* mqtt_topic  = "health/data";
const char* device_id   = "dev1";

WiFiClient espClient;
PubSubClient client(espClient);
unsigned long lastMsg = 0;

// ===================== ECG (AD8232) =====================
const int ecgPin = 34; // analog pin for AD8232 ECG

// Sampling: 200 Hz (every 5 ms)
const unsigned long SAMPLE_PERIOD_US = 5000;

// Baseline removal
float baseline = 2048.0;
const float alpha = 0.995;  // baseline smoothing factor

// Peak detection for BPM
float peakEnvelope = 0.0;
const float envelopeDecay = 0.99;  // how fast peak envelope decays
float threshold = 50.0;           // initial threshold on filtered signal

bool aboveThreshold = false;
unsigned long lastBeatTime = 0;
const unsigned long MIN_IBI = 300;   // ms, ~200 BPM max
const unsigned long MAX_IBI = 2000;  // ms, ~30 BPM min

// BPM smoothing
const int IBI_HISTORY_SIZE = 8;
unsigned long ibiHistory[IBI_HISTORY_SIZE];
int ibiIndex = 0;
bool ibiFilled = false;
int bpmECG = 0;   // ECG-derived BPM

// Last ECG values for sending
int lastEcgRaw       = 0;
int lastEcgFiltered  = 0;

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
int beatAvg = 0;        // HR from MAX30102

// ===================== Temperature (LM35) =====================
const int tempPin = 32; // analog pin for LM35
float temperatureC = 0;

// Averaging-based temperature read (from your LM35 sketch)
float readTemperature() {
  const int N = 16;
  long sum = 0;

  for (int i = 0; i < N; i++) {
    sum += analogRead(tempPin);
    delay(5);
  }

  float raw = sum / (float)N;
  // 12-bit ADC: 0–4095, 3.3V reference
  float voltage = raw * (3.3 / 4095.0);
  float temperatureC = voltage * 150.0; // as in your LM35 code (10 mV/°C comment)

  return temperatureC;
}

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

  // ADC config for ECG (from your ECG sketch)
  analogReadResolution(12); // 0–4095
  analogSetPinAttenuation(ecgPin, ADC_11db);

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

  particleSensor.setup();                // default config
  particleSensor.setPulseAmplitudeRed(0x3F);
  particleSensor.setPulseAmplitudeIR(0x3F);
  particleSensor.setPulseAmplitudeGreen(0x00);

  Serial.println("MAX30102 initialized. Place your finger on it...");
  Serial.println("ESP32 ECG + BPM + SpO2 + Temp");
}

// ===================== ECG sampling (200 Hz, non-blocking) =====================
void sampleECG() {
  static unsigned long lastSample = 0;
  unsigned long nowUs = micros();

  if (nowUs - lastSample < SAMPLE_PERIOD_US) return;
  lastSample += SAMPLE_PERIOD_US;

  // 1. Read ECG
  int raw = analogRead(ecgPin);
  lastEcgRaw = raw;

  // 2. Baseline removal
  baseline = alpha * baseline + (1.0 - alpha) * raw;
  float filtered = raw - baseline;   // can be negative

  // 3. Peak envelope tracking
  float absFiltered = fabs(filtered);
  if (absFiltered > peakEnvelope) {
    peakEnvelope = absFiltered;
  } else {
    peakEnvelope *= envelopeDecay;
  }

  if (peakEnvelope < 20.0) peakEnvelope = 20.0;

  threshold = 0.5 * peakEnvelope; // dynamic threshold

  // 4. R-peak detection
  unsigned long nowMs = millis();

  if (!aboveThreshold && filtered > threshold) {
    aboveThreshold = true;

    unsigned long ibi = nowMs - lastBeatTime;

    if (lastBeatTime > 0 && ibi > MIN_IBI && ibi < MAX_IBI) {
      // Add IBI to history
      ibiHistory[ibiIndex++] = ibi;
      if (ibiIndex >= IBI_HISTORY_SIZE) {
        ibiIndex = 0;
        ibiFilled = true;
      }

      // Compute average IBI
      int count = ibiFilled ? IBI_HISTORY_SIZE : ibiIndex;
      unsigned long sum = 0;
      for (int i = 0; i < count; i++) {
        sum += ibiHistory[i];
      }
      unsigned long avgIbi = sum / count;

      if (avgIbi > 0) {
        bpmECG = (int)(60000UL / avgIbi);
      }
    }

    lastBeatTime = nowMs;
  }

  if (aboveThreshold && filtered < threshold * 0.5) {
    aboveThreshold = false;
  }

  // 5. Prepare filtered value for optional plotting / sending
  int displayFiltered = (int)filtered + 2048;
  if (displayFiltered < 0) displayFiltered = 0;
  if (displayFiltered > 4095) displayFiltered = 4095;
  lastEcgFiltered = displayFiltered;
}

// ===================== Loop =====================
void loop() {
  // Continuous ECG sampling at 200 Hz
  sampleECG();

  // MQTT client
  if (!client.connected()) reconnect();
  client.loop();

  unsigned long now = millis();
  if (now - lastMsg > 2000) { // send every 2 seconds
    lastMsg = now;

    // --------- Temperature (LM35) ---------
    temperatureC = readTemperature();

    // --------- MAX30102 SpO2 + HR ---------
    for (int i = 0; i < BUFFER_SIZE; i++) {
      while (!particleSensor.check());
      redBuffer[i] = particleSensor.getRed();
      irBuffer[i]  = particleSensor.getIR();
      delay(5); // ~500 ms total for 100 samples
    }

    int32_t spo2;
    int8_t validSPO2;
    int32_t heartRate;
    int8_t validHeartRate;

    maxim_heart_rate_and_oxygen_saturation(
      irBuffer, BUFFER_SIZE,
      redBuffer,
      &spo2, &validSPO2,
      &heartRate, &validHeartRate
    );

    // PBA-style heart rate smoothing from MAX30102
    if (validHeartRate && heartRate > 20 && heartRate < 255) {
      rates[rateSpot++] = (byte)heartRate;
      rateSpot %= RATE_SIZE;

      beatAvg = 0;
      for (byte x = 0; x < RATE_SIZE; x++) beatAvg += rates[x];
      beatAvg /= RATE_SIZE;
    }

    // --------- MQTT JSON ---------
    StaticJsonDocument<320> doc;
    doc["device_id"]   = device_id;
    doc["heart_rate"]  = beatAvg;                 // HR from MAX30102
    doc["spo2"]        = validSPO2 ? spo2 : -1;   // SpO2 or -1 if invalid
    doc["temperature"] = temperatureC;
    doc["ecg"]         = lastEcgRaw;              // latest raw ECG sample                // BPM from ECG algorithm (extra field)
    // (Optionally you could also send "ecg_filtered": lastEcgFiltered)

    char buf[320];
    size_t n = serializeJson(doc, buf);

    if (client.publish(mqtt_topic, buf, n)) {
      Serial.println("Published: ");
      Serial.println(buf);
    } else {
      Serial.println("Publish failed");
    }
  }
}
