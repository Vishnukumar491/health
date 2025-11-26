import paho.mqtt.client as mqtt
import mysql.connector
import json, time, logging
import joblib
import pandas as pd
import numpy as np
import socketio
from collections import deque

# ---------- CONFIG ----------
MQTT_BROKER = "10.238.192.34"          # Set to your local broker IP
MQTT_PORT = 1883
MQTT_TOPIC = "health/data"

MYSQL_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "Vishnu@2006",
    "database": "smart_health1"
}

MODEL_PATH = "models/health_model.pkl"
SOCKET_SERVER = "http://10.238.192.34:5000"
# -----------------------------

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')

# HRV memory
hrv_history = {}

def compute_hrv(device_id, heart):
    history = hrv_history.setdefault(device_id, deque(maxlen=10))
    history.append(heart)
    if len(history) >= 3:
        return float(np.std(np.array(history)))
    return 0.0

def connect_db():
    while True:
        try:
            conn = mysql.connector.connect(**MYSQL_CONFIG)
            logging.info("✅ Connected to MySQL")
            return conn
        except Exception as e:
            logging.error("❌ MySQL error: %s", e)
            time.sleep(5)

db = connect_db()

try:
    model = joblib.load(MODEL_PATH)
    logging.info("✅ ML model loaded")
except Exception as e:
    model = None
    logging.warning("⚠️ ML model not loaded: %s", e)

sio = socketio.Client()
try:
    sio.connect(SOCKET_SERVER)
    logging.info("✅ Connected to Flask-SocketIO")
except Exception as e:
    logging.warning("⚠️ Could not connect to Flask-SocketIO: %s", e)

def classify_risk(pred, heart, spo2, temp):
    if pred in ["Tachycardia", "Arrhythmia"] or spo2 < 92 or heart > 120 or temp >= 38.5:
        return "High"
    elif pred in ["Fever", "Hypoxia"] or spo2 < 94 or heart > 100 or temp >= 37.8:
        return "Moderate"
    return "Normal"

def insert_data(device_id, heart, spo2, temp, ecg, hrv, pred, risk):
    cur = db.cursor()
    cur.execute("""
        INSERT INTO health_data1(device_id, heart_rate, spo2, temperature, ecg_value, hrv, predicted_disease, risk_level)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """, (device_id, heart, spo2, temp, ecg, hrv, pred, risk))
    db.commit()
    cur.close()

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        logging.info("✅ Connected to MQTT broker")
        client.subscribe(MQTT_TOPIC)
    else:
        logging.error("❌ MQTT connection failed rc=%s", rc)

def on_message(client, userdata, msg):
    global db
    try:
        data = json.loads(msg.payload.decode())
        device_id = data.get("device_id")
        heart = int(data.get("heart_rate", 0))
        spo2 = int(data.get("spo2", 0))
        temp = float(data.get("temperature", 0))
        ecg = int(data.get("ecg", 0))
        hrv = compute_hrv(device_id, heart)

        if not db.is_connected():
            db = connect_db()

        pred = "Unknown"
        try:
            if model is not None:
                df = pd.DataFrame([{
                    "heart_rate": heart,
                    "spo2": spo2,
                    "temperature": temp,
                    "ecg_value": ecg,
                    "hrv": hrv
                }])
                pred = model.predict(df)[0]
        except Exception as e:
            logging.error("Prediction error: %s", e)

        risk = classify_risk(pred, heart, spo2, temp)
        insert_data(device_id, heart, spo2, temp, ecg, hrv, pred, risk)

        payload = {
            "device_id": device_id,
            "heart_rate": heart,
            "spo2": spo2,
            "temperature": temp,
            "ecg": ecg,
            "hrv": hrv,
            "predicted": pred,
            "risk": risk,
            "timestamp": time.strftime("%H:%M:%S")
        }

        sio.emit("update_chart", payload)
        logging.info("Data saved: %s", payload)

    except Exception as e:
        logging.error("Message error: %s", e)

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message

client.connect(MQTT_BROKER, MQTT_PORT, 60)
client.loop_forever()
