from flask import Flask, render_template, request, redirect, url_for, jsonify
from flask_socketio import SocketIO
import mysql.connector

app = Flask(__name__, template_folder="../templates", static_folder="../static")
socketio = SocketIO(app, cors_allowed_origins="*")

DB = {
    "host": "localhost",
    "user": "root",
    "password": "Vishnu@2006",
    "database": "smart_health1"
}

def db_conn():
    return mysql.connector.connect(**DB)

@app.route('/')
def home():
    conn = db_conn(); cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users1")
    users = cur.fetchall()
    cur.close(); conn.close()
    return render_template("users.html", users=users)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        f = request.form
        conn = db_conn(); cur = conn.cursor()
        cur.execute("""
            INSERT INTO users1(device_id, name, age, gender, contact, email, medical_history)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (f['device_id'], f['name'], f['age'], f['gender'], f['contact'], f['email'], f['medical_history']))
        conn.commit()
        cur.close(); conn.close()
        return redirect(url_for('home'))
    return render_template('register.html')

@app.route('/user/<int:user_id>')
def dashboard(user_id):
    conn = db_conn(); cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM users1 WHERE id=%s", (user_id,))
    user = cur.fetchone()
    cur.close(); conn.close()
    if not user:
        return "User not found", 404
    return render_template("realtime_dashboard.html", user=user)

@app.route('/api/data/<int:user_id>')
def api_data(user_id):
    conn = db_conn(); cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT heart_rate, spo2, temperature, ecg_value, hrv, risk_level, predicted_disease, timestamp
        FROM health_data1
        WHERE user_id=%s ORDER BY timestamp DESC LIMIT 50
    """, (user_id,))
    data = cur.fetchall()
    cur.close(); conn.close()
    return jsonify(data[::-1])  # oldest first

@app.route('/about')
def about():
    return render_template('about.html')

@socketio.on('update_chart')
def update_chart(data):
    socketio.emit('update_chart', data, broadcast=True)

if __name__ == "__main__":
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
