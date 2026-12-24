from datetime import datetime

from database import get_db, many, one
from notify import send_sms

MAX_RESERVATIONS = 2
LATE_HOURS = 12


def open_times(barber_id, date):
    result = many(
        """
        SELECT t.id, t.begins FROM times t
        LEFT JOIN reservations r ON r.time_id = t.id AND r.cancelled = 0
        WHERE t.barber_id = ? AND date(t.begins) = ? AND r.id IS NULL
        ORDER BY t.begins
        """,
        (barber_id, date),
    )
    return [dict(item) for item in result]


# reserve a time for a customer
def reserve_time(customer_id, time_id):
    time = one("SELECT * FROM times WHERE id = ?", (time_id,))
    if time is None:
        return {"error": "Time not found"}
    exists = one("SELECT id FROM reservations WHERE time_id = ? AND cancelled = 0", (time_id,))
    if exists:
        return {"error": "Sorry, already reserved"}
    current = one(
        "SELECT COUNT(*) AS total FROM reservations WHERE customer_id = ? AND cancelled = 0", (customer_id,)
    )
    if current["total"] >= MAX_RESERVATIONS:
        return {"error": "You have too many reservations"}

    connection = get_db()
    inserted = connection.execute(
        "INSERT INTO reservations (customer_id, time_id, cancelled) VALUES (?, ?, 0)",
        (customer_id, time_id),
    )
    connection.execute("UPDATE times SET used = used + 1 WHERE id = ?", (time_id,))
    connection.commit()
    send_sms(customer_id, time["begins"])
    return {"id": inserted.lastrowid, "begins": time["begins"]}


# customer cancels
def drop_reservation(customer_id, reservation_id):
    reservation = one(
        """
        SELECT r.*, t.begins FROM reservations r JOIN times t ON t.id = r.time_id
        WHERE r.id = ? AND r.customer_id = ?
        """,
        (reservation_id, customer_id),
    )
    if reservation is None:
        return {"error": "Reservation not found"}
    left = (datetime.fromisoformat(reservation["begins"]) - datetime.now()).total_seconds() / 3600
    connection = get_db()
    connection.execute("UPDATE reservations SET cancelled = 1 WHERE id = ?", (reservation_id,))
    connection.commit()
    return {"cancelled": True, "fee": left < LATE_HOURS}


# all reservations of a barber for one day
def barber_day(barber_id, date):
    table = []
    all_times = many("SELECT * FROM times WHERE barber_id = ? AND date(begins) = ?", (barber_id, date))
    connection = get_db()
    for item in all_times:
        customer = connection.execute(
            "SELECT c.name FROM reservations r JOIN customers c ON c.id = r.customer_id WHERE r.time_id = ?",
            (item["id"],),
        ).fetchone()
        table.append({"begins": item["begins"], "customer": customer["name"] if customer else None})
    return table
