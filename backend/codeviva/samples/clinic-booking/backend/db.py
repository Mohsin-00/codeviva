import sqlite3

DATABASE = "clinic.db"


def connect():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db


def fetch_one(query, values=()):
    db = connect()
    row = db.execute(query, values).fetchone()
    db.close()
    return row


def fetch_all(query, values=()):
    db = connect()
    rows = db.execute(query, values).fetchall()
    db.close()
    return rows
