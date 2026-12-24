from flask import Flask, jsonify, request
from flask_cors import CORS

from auth import check_login, login_required, register_patient
from booking import book_slot, cancel_booking, day_overview, free_slots

app = Flask(__name__)
app.config["SECRET_KEY"] = "clinic-secret-2024"
CORS(app)


@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json()
    patient_id = register_patient(data["name"], data["email"], data["password"])
    if patient_id is None:
        return jsonify({"error": "This email is already registered"}), 409
    return jsonify({"id": patient_id}), 201


@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json()
    token = check_login(data["email"], data["password"])
    if token is None:
        return jsonify({"error": "Wrong email or password"}), 401
    return jsonify({"token": token})


@app.route("/api/doctors/<int:doctor_id>/slots")
def slots(doctor_id):
    return jsonify(free_slots(doctor_id, request.args.get("day")))


@app.route("/api/bookings", methods=["POST"])
@login_required
def book(patient_id):
    data = request.get_json()
    result = book_slot(patient_id, data["slot_id"])
    if "error" in result:
        return jsonify(result), 409
    return jsonify(result), 201


@app.route("/api/bookings/<int:booking_id>", methods=["DELETE"])
@login_required
def cancel(patient_id, booking_id):
    return jsonify(cancel_booking(patient_id, booking_id))


@app.route("/api/doctors/<int:doctor_id>/overview")
@login_required
def overview(patient_id, doctor_id):
    return jsonify(day_overview(doctor_id, request.args.get("day")))


if __name__ == "__main__":
    app.run(debug=True)
