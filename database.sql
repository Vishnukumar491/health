CREATE DATABASE IF NOT EXISTS smart_health1;
USE smart_health1;

CREATE TABLE users1 (
  id INT AUTO_INCREMENT PRIMARY KEY,
  device_id VARCHAR(100) UNIQUE,
  name VARCHAR(120),
  age INT,
  gender VARCHAR(10),
  contact VARCHAR(64),
  email VARCHAR(120),
  medical_history TEXT,
  registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE health_data1 (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NULL,
  device_id VARCHAR(100),
  heart_rate INT,
  spo2 INT,
  temperature FLOAT,
  ecg_value INT,
  hrv FLOAT,
  risk_level VARCHAR(20),
  predicted_disease VARCHAR(255),
  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users1(id) ON DELETE SET NULL
);
