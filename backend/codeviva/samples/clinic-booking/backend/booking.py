from datetime import datetime

from db import connect, fetch_all, fetch_one
from reminders import send_reminder

MAX_OPEN_BOOKINGS = 3
FREE_CANCEL_HOURS = 24


def free_slots(doctor_id, day):
    rows = fetch_all(
        """
        SELECT s.id, s.starts_at FROM slots s
        LEFT JOIN bookings b ON b.slot_id = s.id AND b.cancelled = 0
        WHERE s.doctor_id = ? AND date(s.starts_at) = ? AND b.id IS NULL
        ORDER BY s.starts_at
        """,
        (doctor_id, day),
    )
    return [dict(row) for row in rows]


def book_slot(patient_id, slot_id):
    slot = fetch_one("SELECT * FROM slots WHERE id = ?", (slot_id,))
    if slot is None:
        return {"error": "This slot does not exist"}
    taken = fetch_one("SELECT id FROM bookings WHERE slot_id = ? AND cancelled = 0", (slot_id,))
    if taken:
        return {"error": "Somebody else has just taken this slot"}
    open_bookings = fetch_one(
        "SELECT COUNT(*) AS n FROM bookings WHERE patient_id = ? AND cancelled = 0", (patient_id,)
    )
    if open_bookings["n"] >= MAX_OPEN_BOOKINGS:
        return {"error": "You already have three open bookings"}

    db = connect()
    cursor = db.execute(
        "INSERT INTO bookings (patient_id, slot_id, cancelled) VALUES (?, ?, 0)",
        (patient_id, slot_id),
    )
    db.execute("UPDATE slots SET times_booked = times_booked + 1 WHERE id = ?", (slot_id,))
    db.commit()
    send_reminder(patient_id, slot["starts_at"])
    return {"id": cursor.lastrowid, "starts_at": slot["starts_at"]}


def cancel_booking(patient_id, booking_id):
    booking = fetch_one(
        """
        SELECT b.*, s.starts_at FROM bookings b JOIN slots s ON s.id = b.slot_id
        WHERE b.id = ? AND b.patient_id = ?
        """,
        (booking_id, patient_id),
    )
    if booking is None:
        return {"error": "This booking is not yours"}
    hours_left = (datetime.fromisoformat(booking["starts_at"]) - datetime.now()).total_seconds() / 3600
    db = connect()
    db.execute("UPDATE bookings SET cancelled = 1 WHERE id = ?", (booking_id,))
    db.commit()
    return {"cancelled": True, "fee": hours_left < FREE_CANCEL_HOURS}


def day_overview(doctor_id, day):
    overview = []
    slots = fetch_all("SELECT * FROM slots WHERE doctor_id = ? AND date(starts_at) = ?", (doctor_id, day))
    db = connect()
    for slot in slots:
        patient = db.execute(
            "SELECT p.name FROM bookings b JOIN patients p ON p.id = b.patient_id WHERE b.slot_id = ?",
            (slot["id"],),
        ).fetchone()
        overview.append({"starts_at": slot["starts_at"], "patient": patient["name"] if patient else None})
    return overview
