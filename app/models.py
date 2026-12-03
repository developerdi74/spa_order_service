"""Модели и работа с базой данных (SQLite).

Таблицы:
  rooms     — кабинеты (номер, название)
  products  — заложенные товары (название, цена, фото, активен)
  orders    — история заказов
"""
import os
import sqlite3
from datetime import datetime

from flask import g

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    number      TEXT UNIQUE NOT NULL,          -- номер кабинета из URL /room/<number>
    title       TEXT DEFAULT '',               -- отображаемое название
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT DEFAULT '',
    price       REAL DEFAULT 0,
    image       TEXT DEFAULT '',               -- имя файла в static/uploads
    is_active   INTEGER DEFAULT 1,             -- товар "заложен" и виден гостю
    sort_order  INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    room_number   TEXT NOT NULL,
    items_json    TEXT NOT NULL,               -- выбранные товары [{id,name,price,qty}]
    comment       TEXT DEFAULT '',
    phone         TEXT DEFAULT '',
    status        TEXT DEFAULT 'new',          -- new | sent | failed
    tg_sent       INTEGER DEFAULT 0,
    error         TEXT DEFAULT '',
    created_at    TEXT NOT NULL
);
"""

DEFAULT_PRODUCTS = [
    ("Чай", "Черный / зеленый чай", 150),
    ("Кофе", "Американо / эспрессо", 200),
    ("Капучино", "На выбор: коровье / растительное молоко", 250),
    ("Булочка", "Свежая выпечка дня", 120),
    ("Вода", "Still / sparkling, 0.5 л", 100),
    ("Печенье", "Домашнее assortment", 90),
]


def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(config.DATABASE), exist_ok=True)
        g.db = sqlite3.connect(config.DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Создаёт таблицы и наполняет демо-данными (если база пустая)."""
    db = get_db()
    db.executescript(SCHEMA)

    if db.execute("SELECT COUNT(*) c FROM products").fetchone()["c"] == 0:
        now = datetime.now().isoformat(timespec="seconds")
        for i, (name, desc, price) in enumerate(DEFAULT_PRODUCTS):
            db.execute(
                "INSERT INTO products (name, description, price, sort_order, created_at)"
                " VALUES (?,?,?,?,?)",
                (name, desc, price, i, now),
            )

    if db.execute("SELECT COUNT(*) c FROM rooms").fetchone()["c"] == 0:
        now = datetime.now().isoformat(timespec="seconds")
        for num, title in [("101", "Кабинет 101"), ("102", "Кабинет 102")]:
            db.execute(
                "INSERT INTO rooms (number, title, created_at) VALUES (?,?,?)",
                (num, title, now),
            )

    db.commit()


# ---------- Helpers ----------

def list_products(active_only=False):
    q = "SELECT * FROM products"
    if active_only:
        q += " WHERE is_active = 1"
    q += " ORDER BY sort_order, id"
    return get_db().execute(q).fetchall()


def get_room(number):
    return get_db().execute(
        "SELECT * FROM rooms WHERE number = ?", (str(number),)
    ).fetchone()


def add_order(room_number, items, comment="", phone="",
              status="new", tg_sent=0, error=""):
    import json
    db = get_db()
    cur = db.execute(
        "INSERT INTO orders (room_number, items_json, comment, phone,"
        " status, tg_sent, error, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (
            str(room_number),
            json.dumps(items, ensure_ascii=False),
            comment,
            phone,
            status,
            tg_sent,
            error,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )
    db.commit()
    return cur.lastrowid


def teardown(app):
    app.teardown_appcontext(close_db)
