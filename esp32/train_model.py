import pandas as pd
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
import os

os.makedirs("models", exist_ok=True)

# Example dataset (replace with your real data later)
df = pd.DataFrame({
    "heart_rate": [72, 110, 58, 130, 95, 80, 115, 100, 75, 125],
    "spo2": [98, 92, 99, 90, 94, 97, 91, 93, 99, 89],
    "temperature": [36.7, 38.5, 36.1, 39.2, 37.5, 36.9, 38.7, 37.8, 36.6, 39.5],
    "ecg_value": [500, 900, 480, 970, 600, 510, 850, 730, 550, 980],
    "hrv": [55, 35, 70, 25, 60, 58, 30, 45, 65, 20],
    "label": ["Normal", "Fever", "Bradycardia", "Tachycardia", "Normal",
              "Normal", "Arrhythmia", "Normal", "Normal", "Tachycardia"]
})

X = df[["heart_rate", "spo2", "temperature", "ecg_value", "hrv"]]
y = df["label"]

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

model = RandomForestClassifier(n_estimators=150, random_state=42)
model.fit(X_train, y_train)

print("✅ Model trained")
print("Train Accuracy:", model.score(X_train, y_train))
print("Test Accuracy:", model.score(X_test, y_test))

joblib.dump(model, "models/health_model.pkl")
print("💾 Model saved as models/health_model.pkl")
