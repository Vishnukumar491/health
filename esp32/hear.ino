#include <Wire.h>
#include "MAX30105.h"
#include "spo2_algorithm.h"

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

void setup() {
  Serial.begin(9600);
  Serial.println("Initializing MAX30102...");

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

  Serial.println("Sensor initialized. Place your finger on it...");
}

void loop() {
  // Collect samples
  for (int i = 0; i < BUFFER_SIZE; i++) {
    while (!particleSensor.check());
    redBuffer[i] = particleSensor.getRed();
    irBuffer[i] = particleSensor.getIR();
    delay(5); // small delay to stabilize readings
  }

  int32_t spo2;
  int8_t validSPO2;
  int32_t heartRate;
  int8_t validHeartRate;

  // Run SpO2 + heart rate algorithm
  maxim_heart_rate_and_oxygen_saturation(irBuffer, BUFFER_SIZE, redBuffer,
                                         &spo2, &validSPO2,
                                         &heartRate, &validHeartRate);

  // Apply PBA-style averaging to heart rate
  if (validHeartRate && heartRate > 20 && heartRate < 255) {
    rates[rateSpot++] = (byte)heartRate;
    rateSpot %= RATE_SIZE;

    beatAvg = 0;
    for (byte x = 0; x < RATE_SIZE; x++) {
      beatAvg += rates[x];
    }
    beatAvg /= RATE_SIZE;
  }

  Serial.println("------------------------------");
  if (validSPO2) {
    Serial.print("Heart Rate (BPM): ");
    Serial.print(beatAvg);  // Smoothed BPM
    Serial.print(", SpO2 (%): ");
    Serial.println(spo2);
  } else {
    Serial.println("Invalid reading — adjust finger placement.");
  }
  Serial.println("------------------------------");

  delay(2000);
}
