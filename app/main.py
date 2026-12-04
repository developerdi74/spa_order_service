"""Веб-сервис заказов из кабинетов (SPA).

Маршруты клиента:
  GET  /room/<number>          — страница кабинета со списком заложенных товаров
  POST /room/<number>/order    — отправить выбранные товары в Telegram

Админка:
  GET/POST /admin/products     — управление товарами (добавить/редактировать)
  POST /admin/products/<id>/toggle — вкл/выкл товар
  POST /admin/products/<id>/delete — удалить товар
  GET  /admin/rooms            — управление кабинетами
  POST /admin/rooms/add
  POST /admin/rooms/<id>/delete
  GET  /admin/orders           — история заказов
  POST /admin/orders/<id>/resend — повторная отправка заказа в Telegram
  GET  /admin                  — редирект на товары

Сервис:
  GET /health
"""
import json
import logging
import os
import re
import uuid

from functools import wraps

from flask import (
    Flask, abort, flash, jsonify, redirect, render_template,session, 
    request, url_for,
)
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash

from app import config, models
from app.telegram import send_order_to_telegram, format_order_text

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.secret_key = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH

with app.app_context():
    models.init_db()
    models.teardown(app)


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in config.ALLOWED_EXTENSIONS
    )


def save_upload(file_storage):
    """Сохраняет загруженное изображение, возвращает имя файла или None."""
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        return None
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    fname = f"{uuid.uuid4().hex}.{ext}"
    os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)
    file_storage.save(os.path.join(config.UPLOAD_FOLDER, secure_filename(fname)))
    return fname


# ---------------- Клиентская часть ----------------

@app.route("/")
def index():
    rooms = models.get_db().execute(
        "SELECT * FROM rooms ORDER BY number"
    ).fetchall()
    return render_template("client/index.html", rooms=rooms)


@app.route("/room/<number>")
def room_page(number):
    room = models.get_room(number)
    if room is None:
        # Разрешаем любой номер кабинета из QR — создаём автоматически
        db = models.get_db()
        from datetime import datetime
        db.execute(
            "INSERT INTO rooms (number, title, created_at) VALUES (?,?,?)",
            (str(number), f"Кабинет {number}", datetime.now().isoformat(timespec="seconds")),
        )
        db.commit()
        room = models.get_room(number)
    products = models.list_products(active_only=True)
    return render_template(
        "client/room.html",
        room=room,
        products=products,
        telegram_ready=config.is_telegram_configured(),
    )


@app.route("/room/<number>/order", methods=["POST"])
def submit_order(number):
    room = models.get_room(number)
    if room is None:
        abort(404)

    # Данные могут прийти как JSON (fetch) или как форма
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        data = {
            "items": request.form.getlist("item"),
            "qtys": request.form.getlist("qty"),
            "comment": request.form.get("comment", ""),
            "phone": request.form.get("phone", ""),
        }

    raw_items = data.get("items") or []
    raw_qtys = data.get("qtys") or []

    # Собираем заказ по активным товарам из БД (цены берём из базы!)
    products = {p["id"]: p for p in models.list_products(active_only=True)}
    items = []
    seen = set()
    for i, pid in enumerate(raw_items):
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            continue
        p = products.get(pid)
        if not p or pid in seen:
            continue
        seen.add(pid)
        qty = 1
        if i < len(raw_qtys):
            try:
                qty = max(1, min(99, int(float(raw_qtys[i]))))
            except (TypeError, ValueError):
                qty = 1
        items.append({
            "id": pid,
            "name": p["name"],
            "price": p["price"],
            "qty": qty,
        })

    if not items:
        if request.is_json:
            return jsonify({"ok": False, "error": "Не выбран ни один товар"}), 400
        flash("Сначала выберите хотя бы один товар.", "error")
        return redirect(url_for("room_page", number=number))

    comment = str(data.get("comment", ""))[:500]
    phone = str(data.get("phone", ""))[:50]

    order_id = models.add_order(number, items, comment, phone)
    result = send_order_to_telegram(number, items, comment, phone, order_id)

    db = models.get_db()
    status = "sent" if result["success"] else "failed"
    db.execute(
        "UPDATE orders SET status=?, tg_sent=?, error=? WHERE id=?",
        (status, 1 if result["success"] else 0, result.get("detail", ""), order_id),
    )
    db.commit()

    text = format_order_text(number, items, comment, phone, order_id)

    if request.is_json:
        return jsonify({
            "ok": True,
            "order_id": order_id,
            "sent": result["success"],
            "detail": result["detail"],
            "preview": text,
        })

    if result["success"]:
        flash("Заказ отправлен! Администратор уже уведомлён.", "success")
    else:
        flash(
            "Заказ сохранён, но не удалось отправить в Telegram: "
            + result["detail"],
            "warn",
        )
    return redirect(url_for("order_done", number=number, order_id=order_id))


@app.route("/room/<number>/done")
def order_done(number):
    order_id = request.args.get("order_id", type=int)
    order = None
    if order_id:
        order = models.get_db().execute(
            "SELECT * FROM orders WHERE id=?", (order_id,)
        ).fetchone()
    return render_template("client/done.html", room_number=number, order=order)


# ---------------- Админка ----------------

# --- Декоратор защиты ---
def requires_login(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash('Требуется авторизация', 'error')
            return redirect(url_for('admin_login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

# --- Роуты входа/выхода ---
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get('admin_logged_in'):
        return redirect(url_for("admin_index"))
        
    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        
        if login == config.ADMIN_LOGIN and check_password_hash(config.ADMIN_PASSWORD_HASH, password):
            session['admin_logged_in'] = True
            flash("Вы успешно вошли", "success")
            return redirect(request.args.get("next") or url_for("admin_index"))
            
        flash("Неверный логин или пароль", "error")
        
    return render_template("admin/login.html")

@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop('admin_logged_in', None)
    flash("Вы вышли из системы", "success")
    return redirect(url_for("admin_login"))

@app.route("/admin")
@requires_login  # <--- Добавлено
def admin_index():
    return redirect(url_for("admin_products"))


@app.route("/admin/products", methods=["GET", "POST"])
@requires_login  # <--- Добавлено
def admin_products():
    db = models.get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Название товара обязательно.", "error")
            return redirect(url_for("admin_products"))
        price = request.form.get("price", "0").replace(",", ".")
        try:
            price = float(price)
        except ValueError:
            price = 0.0
        desc = request.form.get("description", "").strip()
        pid = request.form.get("product_id", type=int)
        image = save_upload(request.files.get("image"))

        if pid:  # редактирование
            row = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
            if row is None:
                abort(404)
            image = image or row["image"]
            db.execute(
                "UPDATE products SET name=?, description=?, price=?, image=? WHERE id=?",
                (name, desc, price, image, pid),
            )
            flash(f"Товар «{name}» обновлён.", "success")
        else:  # новый
            max_sort = db.execute(
                "SELECT COALESCE(MAX(sort_order),0) m FROM products"
            ).fetchone()["m"]
            db.execute(
                "INSERT INTO products (name, description, price, image,"
                " is_active, sort_order, created_at) VALUES (?,?,?,?,1,?,?)",
                (name, desc, price, image or "", max_sort + 1,
                 __import__("datetime").datetime.now().isoformat(timespec="seconds")),
            )
            flash(f"Товар «{name}» добавлен в список.", "success")
        db.commit()
        return redirect(url_for("admin_products"))

    products = models.list_products()
    edit_id = request.args.get("edit", type=int)
    edit_item = None
    if edit_id:
        edit_item = db.execute(
            "SELECT * FROM products WHERE id=?", (edit_id,)
        ).fetchone()
    return render_template(
        "admin/products.html", products=products, edit=edit_item,
        telegram_ready=config.is_telegram_configured(),
    )


@app.route("/admin/products/<int:pid>/toggle", methods=["POST"])
@requires_login  # <--- Добавлено
def admin_toggle_product(pid):
    db = models.get_db()
    db.execute("UPDATE products SET is_active = 1 - is_active WHERE id=?", (pid,))
    db.commit()
    return redirect(request.referrer or url_for("admin_products"))


@app.route("/admin/products/<int:pid>/delete", methods=["POST"])
@requires_login  # <--- Добавлено
def admin_delete_product(pid):
    db = models.get_db()
    row = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if row and row["image"]:
        path = os.path.join(config.UPLOAD_FOLDER, row["image"])
        if os.path.exists(path):
            os.remove(path)
    db.execute("DELETE FROM products WHERE id=?", (pid,))
    db.commit()
    flash("Товар удалён.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/rooms", methods=["GET", "POST"])
@requires_login  # <--- Добавлено
def admin_rooms():
    db = models.get_db()
    if request.method == "POST":
        number = request.form.get("number", "").strip()
        title = request.form.get("title", "").strip()
        if not re.fullmatch(r"[A-Za-z0-9\-_]{1,20}", number):
            flash("Некорректный номер кабинета (латиница/цифры, до 20 символов).", "error")
        else:
            exists = db.execute(
                "SELECT 1 FROM rooms WHERE number=?", (number,)
            ).fetchone()
            if exists:
                flash(f"Кабинет {number} уже существует.", "error")
            else:
                from datetime import datetime
                db.execute(
                    "INSERT INTO rooms (number, title, created_at) VALUES (?,?,?)",
                    (number, title or f"Кабинет {number}",
                     datetime.now().isoformat(timespec="seconds")),
                )
                db.commit()
                flash(f"Кабинет {number} добавлен. QR ведёт на /room/{number}", "success")
        return redirect(url_for("admin_rooms"))

    rooms = db.execute("SELECT * FROM rooms ORDER BY number").fetchall()
    return render_template("admin/rooms.html", rooms=rooms)


@app.route("/admin/rooms/<int:rid>/delete", methods=["POST"])
@requires_login  # <--- Добавлено
def admin_delete_room(rid):
    db = models.get_db()
    db.execute("DELETE FROM rooms WHERE id=?", (rid,))
    db.commit()
    return redirect(url_for("admin_rooms"))


@app.route("/admin/orders")
@requires_login  # <--- Добавлено
def admin_orders():
    db = models.get_db()
    rows = db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 200").fetchall()
    orders = []
    for r in rows:
        o = dict(r)
        o["items"] = json.loads(o["items_json"])
        o["total"] = sum(i["price"] * i["qty"] for i in o["items"])
        orders.append(o)
    return render_template("admin/orders.html", orders=orders)


@app.route("/admin/orders/<int:oid>/resend", methods=["POST"])
@requires_login  # <--- Добавлено
def admin_resend_order(oid):
    db = models.get_db()
    row = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if row is None:
        abort(404)
    items = json.loads(row["items_json"])
    result = send_order_to_telegram(
        row["room_number"], items, row["comment"], row["phone"], row["id"]
    )
    db.execute(
        "UPDATE orders SET status=?, tg_sent=?, error=? WHERE id=?",
        ("sent" if result["success"] else "failed",
         1 if result["success"] else 0, result["detail"], oid),
    )
    db.commit()
    flash(
        "Заказ отправлен в Telegram." if result["success"]
        else "Ошибка отправки: " + result["detail"],
        "success" if result["success"] else "error",
    )
    return redirect(url_for("admin_orders"))


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "telegram_configured": config.is_telegram_configured(),
    })


@app.errorhandler(404)
def not_found(e):
    return render_template("client/404.html"), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
