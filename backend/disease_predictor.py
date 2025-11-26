import pickle
import numpy as np

# Load model and symptom list
with open("disease_model.pkl", "rb") as f:
    model = pickle.load(f)

with open("symptoms_list.pkl", "rb") as f:
    symptom_list = pickle.load(f)

def predict_disease(selected_symptoms):
    input_vector = [0] * len(symptom_list)
    for symptom in selected_symptoms:
        if symptom in symptom_list:
            index = symptom_list.index(symptom)
            input_vector[index] = 1

    prediction = model.predict([input_vector])[0]
    return prediction, selected_symptoms
