from datetime import datetime, timedelta
from functools import wraps

import jwt
from flask import current_app, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from db import connect, fetch_one

TOKEN_HOURS = 8


def register_patient(name, email, password):
    if fetch_one("SELECT id FROM patients WHERE email = ?", (email,)):
        return None
    db = connect()
    cursor = db.execute(
        "INSERT INTO patients (name, email, password) VALUES (?, ?, ?)",
        (name, email, generate_password_hash(password)),
    )
    db.commit()
    return cursor.lastrowid


def check_login(email, password):
    patient = fetch_one("SELECT * FROM patients WHERE email = ?", (email,))
    if patient is None:
        return None
    if not check_password_hash(patient["password"], password):
        return None
    return make_token(patient["id"])


def make_token(patient_id):
    payload = {
        "patient_id": patient_id,
        "exp": datetime.utcnow() + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        token = header.replace("Bearer ", "")
        try:
            data = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Your session has ended, please log in again"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Please log in"}), 401
        return view(data["patient_id"], *args, **kwargs)

    return wrapper
