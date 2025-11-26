# train_disease_model.py
# ----------------------
# Train a Random Forest model to predict diseases from symptoms

import pandas as pd
from sklearn.preprocessing import LabelEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report
import joblib
import os

# ---------------- PATHS ---------------- #
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
MODEL_DIR = os.path.join(os.path.dirname(__file__), "models")

train_path = os.path.join(DATA_DIR, "Training.csv")
test_path = os.path.join(DATA_DIR, "Testing.csv")

# ---------------- LOAD DATA ---------------- #
train_df = pd.read_csv(train_path)
test_df = pd.read_csv(test_path)

# Remove any unnamed or empty columns
train_df = train_df.loc[:, ~train_df.columns.str.contains('^Unnamed')]
test_df = test_df.loc[:, ~test_df.columns.str.contains('^Unnamed')]

print("✅ Training data loaded:", train_df.shape)
print("✅ Testing data loaded:", test_df.shape)

# ---------------- SPLIT FEATURES & LABELS ---------------- #
X_train = train_df.drop("prognosis", axis=1)
y_train = train_df["prognosis"]

X_test = test_df.drop("prognosis", axis=1)
y_test = test_df["prognosis"]

# ---------------- ENCODE LABELS ---------------- #
label_encoder = LabelEncoder()
y_train_enc = label_encoder.fit_transform(y_train)
y_test_enc = label_encoder.transform(y_test)

# ---------------- TRAIN MODEL ---------------- #
model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    max_depth=None,
    min_samples_split=2
)
model.fit(X_train, y_train_enc)

# ---------------- EVALUATE ---------------- #
y_pred = model.predict(X_test)
acc = accuracy_score(y_test_enc, y_pred)

print(f"\n🎯 Model Accuracy: {acc * 100:.2f}%\n")
print("📊 Classification Report:\n", classification_report(y_test_enc, y_pred, target_names=label_encoder.classes_))

# ---------------- SAVE MODELS ---------------- #
os.makedirs(MODEL_DIR, exist_ok=True)

model_path = os.path.join(MODEL_DIR, "disease_model.pkl")
encoder_path = os.path.join(MODEL_DIR, "label_encoder.pkl")
symptom_list_path = os.path.join(MODEL_DIR, "symptoms_list.pkl")

joblib.dump(model, model_path)
joblib.dump(label_encoder, encoder_path)
joblib.dump(list(X_train.columns), symptom_list_path)

print(f"\n✅ Model saved to: {model_path}")
print(f"✅ Label encoder saved to: {encoder_path}")
print(f"✅ Symptom list saved to: {symptom_list_path}")
print("\n🚀 Training completed successfully!")
