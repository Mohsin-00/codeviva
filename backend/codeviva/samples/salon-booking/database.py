import sqlite3


def get_db():
    connection = sqlite3.connect("salon.db")
    connection.row_factory = sqlite3.Row
    return connection


def one(sql, params=()):
    return get_db().execute(sql, params).fetchone()


def many(sql, params=()):
    return get_db().execute(sql, params).fetchall()
