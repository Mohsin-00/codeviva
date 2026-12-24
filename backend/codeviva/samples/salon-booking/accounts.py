import hashlib

from database import get_db, one


def scramble(password):
    return hashlib.md5(password.encode()).hexdigest()


def create_customer(name, phone, password):
    db = get_db()
    cursor = db.execute(
        "INSERT INTO customers (name, phone, password, visits) VALUES (?, ?, ?, 0)",
        (name, phone, scramble(password)),
    )
    db.commit()
    return cursor.lastrowid


def find_customer(customer_id):
    return one("SELECT * FROM customers WHERE id = ?", (customer_id,))


def password_is_right(phone, password):
    customer = one("SELECT * FROM customers WHERE phone = ?", (phone,))
    if customer and customer["password"] == scramble(password):
        return customer
    return None


def search_customers(text):
    db = get_db()
    return db.execute(f"SELECT id, name, phone FROM customers WHERE name LIKE '%{text}%'").fetchall()
