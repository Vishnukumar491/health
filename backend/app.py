from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_socketio import SocketIO
import mysql.connector
import joblib
import pandas as pd
import os

# ------------------- Flask App Setup -------------------
app = Flask(__name__, template_folder="../templates", static_folder="../static")
app.secret_key = "smart_health_secret"

# Allow subscriber.py from other machines
socketio = SocketIO(app, cors_allowed_origins="*")

# ------------------- Database Configuration -------------------
DB = {
    "host": "localhost",
    "user": "root",
    "password": "Vishnu@2006",
    "database": "smart_health1"
}

def db_conn():
    return mysql.connector.connect(**DB)

# ------------------- Paths -------------------
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")
DATA_DIR = os.path.join(BASE_DIR, "data")

DISEASE_MODEL_PATH = os.path.join(MODEL_DIR, "disease_model.pkl")
ENCODER_PATH = os.path.join(MODEL_DIR, "label_encoder.pkl")
TRAIN_CSV_PATH = os.path.join(DATA_DIR, "Training.csv")

# ------------------- Load Model + Encoder + Features Once -------------------
def load_models():
    models = {"disease": None, "encoder": None, "features": None}

    try:
        models["disease"] = joblib.load(DISEASE_MODEL_PATH)
        models["encoder"] = joblib.load(ENCODER_PATH)

        df = pd.read_csv(TRAIN_CSV_PATH)
        df = df.loc[:, ~df.columns.str.contains("^Unnamed")]
        features = df.drop("prognosis", axis=1).columns.tolist()
        models["features"] = features

        print("✅ Model, Encoder & Features Loaded Successfully")

    except Exception as e:
        print("⚠️ Failed to load models or features:", e)

    return models

MODELS = load_models()

# ------------------- Disease Prediction Logic -------------------
def predict_disease_from_symptoms(selected_symptoms):
    if not MODELS["disease"] or not MODELS["encoder"] or not MODELS["features"]:
        return "Model not available"

    model = MODELS["disease"]
    encoder = MODELS["encoder"]
    features = MODELS["features"]

    # Binary vector for symptoms
    vector = [1 if feature in selected_symptoms else 0 for feature in features]

    # Safety check for model input length
    if len(vector) != model.n_features_in_:
        vector = vector[:model.n_features_in_]

    pred = model.predict([vector])
    disease = encoder.inverse_transform(pred)[0]
    return disease

# ==========================================================
#                       ROUTES
# ==========================================================

@app.route('/')
def home():
    conn = db_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users1 ORDER BY id DESC")
    users = cur.fetchall()
    cur.close()
    conn.close()
    return render_template("users.html", users=users)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == "POST":
        f = request.form
        conn = db_conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO users1(device_id, name, age, gender, contact, email, medical_history)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (
            f['device_id'],
            f['name'],
            f['age'],
            f['gender'],
            f['contact'],
            f['email'],
            f['medical_history']
        ))
        conn.commit()
        cur.close()
        conn.close()
        flash("User registered successfully!", "success")
        return redirect(url_for("home"))
    return render_template('register.html')

@app.route('/user/<int:user_id>')
def dashboard(user_id):
    conn = db_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users1 WHERE id=%s", (user_id,))
    user = cur.fetchone()
    cur.close()
    conn.close()

    if not user:
        return "User not found", 404

    return render_template("realtime_dashboard.html", user=user)

# ------------------- API: Historical Data (by device_id) -------------------
@app.route('/api/data/<int:user_id>')
def api_data(user_id):
    conn = db_conn()
    cur = conn.cursor(dictionary=True)

    # 1) Get device_id for this user
    cur.execute("SELECT device_id FROM users1 WHERE id=%s", (user_id,))
    row = cur.fetchone()

    if not row:
        cur.close()
        conn.close()
        return jsonify([])

    device_id = row["device_id"]

    # 2) Fetch health data for this device
    cur.execute("""
        SELECT heart_rate, spo2, temperature, ecg_value, hrv, risk_level,
               predicted_disease, timestamp
        FROM health_data1
        WHERE device_id=%s
        ORDER BY timestamp DESC
        LIMIT 50
    """, (device_id,))
    data = cur.fetchall()
    cur.close()
    conn.close()

    # return in chronological order (oldest first)
    return jsonify(data[::-1])

# ------------------- API: Summary Data (by device_id) -------------------
@app.route('/api/summary/<int:user_id>')
def api_summary(user_id):
    conn = db_conn()
    cur = conn.cursor(dictionary=True)

    # 1) Get device_id for this user
    cur.execute("SELECT device_id FROM users1 WHERE id=%s", (user_id,))
    row = cur.fetchone()

    if not row:
        cur.close()
        conn.close()
        return jsonify({})

    device_id = row["device_id"]

    # 2) Compute averages for this device
    cur.execute("""
        SELECT 
            ROUND(AVG(heart_rate),1) AS avg_heart,
            ROUND(AVG(spo2),1) AS avg_spo2,
            ROUND(AVG(temperature),1) AS avg_temp,
            ROUND(AVG(ecg_value),1) AS avg_ecg,
            ROUND(AVG(hrv),1) AS avg_hrv
        FROM health_data1
        WHERE device_id=%s
    """, (device_id,))
    summary = cur.fetchone()
    cur.close()
    conn.close()
    return jsonify(summary or {})

@app.route('/about')
def about():
    return render_template('about.html')

# ------------------- Disease Prediction Page -------------------
@app.route('/predict_disease/<int:user_id>', methods=['GET', 'POST'])
def predict_disease_page(user_id):
    # Get user details
    conn = db_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users1 WHERE id=%s", (user_id,))
    user = cur.fetchone()
    cur.close()
    conn.close()

    if not user:
        return "User not found", 404

    symptoms = MODELS["features"] or []
    prediction = None   # default: nothing predicted yet

    if request.method == "POST":
        selected_symptoms = request.form.getlist("symptoms")
        prediction = predict_disease_from_symptoms(selected_symptoms)

        # store into DB (links both user_id and device_id)
        conn = db_conn()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO health_data1 (user_id, device_id, predicted_disease, risk_level)
            VALUES (%s, %s, %s, 'Moderate')
        """, (user_id, user["device_id"], prediction))
        conn.commit()
        cur.close()
        conn.close()

    # Always render SAME page; on POST it also receives `prediction`
    return render_template(
        "predict_disease.html",
        user=user,
        symptoms=symptoms,
        prediction=prediction
    )

# ------------------- SocketIO Live Update -------------------
@socketio.on('update_chart')
def update_chart(data):
    socketio.emit('update_chart', data)

# ------------------- Run App -------------------
if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000, debug=True)
