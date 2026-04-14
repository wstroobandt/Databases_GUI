from __future__ import annotations

from functools import wraps
from typing import Any

from flask import Flask, flash, redirect, render_template, request, session, url_for
import mysql.connector
from mysql.connector.connection import MySQLConnection

app = Flask(__name__)
app.secret_key = "lab_manager_secret_key"

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "123456789",
    "database": "lab_manager",
    "port": 3306,
}

# Демонстраційні облікові записи для GUI
GUI_USERS = {
    "admin": {"password": "admin123", "role": "admin"},
    "operator": {"password": "operator123", "role": "operator"},
    "guest": {"password": "guest123", "role": "guest"},
}


def get_connection() -> MySQLConnection:
    return mysql.connector.connect(**DB_CONFIG)


def role_required(allowed_roles: list[str]):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            user_role = session.get("role")
            if not user_role:
                return redirect(url_for("login"))
            if user_role not in allowed_roles:
                flash("У вас немає доступу до цього розділу.", "danger")
                return redirect(url_for("dashboard"))
            return func(*args, **kwargs)
        return wrapper
    return decorator


@app.route("/")
def index():
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        user = GUI_USERS.get(username)
        if user and user["password"] == password:
            session["username"] = username
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))

        flash("Невірний логін або пароль.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@role_required(["admin", "operator", "guest"])
def dashboard():
    return render_template("dashboard.html")


@app.route("/reservations")
@role_required(["admin", "operator", "guest"])
def reservations():
    page = int(request.args.get("page", 1))
    per_page = 10
    offset = (page - 1) * per_page

    status = request.args.get("status", "").strip()
    user_name = request.args.get("user_name", "").strip()

    query = """
        SELECT r.reservation_id,
               CONCAT(u.first_name, ' ', u.last_name) AS user_name,
               l.name AS lab_name,
               c.hostname,
               r.start_dt,
               r.end_dt,
               r.purpose,
               r.status
        FROM Reservations r
        JOIN Users u ON r.user_id = u.user_id
        JOIN Labs l ON r.lab_id = l.lab_id
        LEFT JOIN Computers c ON r.computer_id = c.computer_id
        WHERE 1=1
    """
    params: list[Any] = []

    if status:
        query += " AND r.status = %s"
        params.append(status)

    if user_name:
        query += " AND CONCAT(u.first_name, ' ', u.last_name) LIKE %s"
        params.append(f"%{user_name}%")

    query += " ORDER BY r.start_dt DESC LIMIT %s OFFSET %s"
    params.extend([per_page, offset])

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(query, params)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template(
        "reservations.html",
        reservations=rows,
        page=page,
        status=status,
        user_name=user_name,
    )


@app.route("/reservations/new", methods=["GET", "POST"])
@role_required(["admin", "operator"])
def new_reservation():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT user_id, first_name, last_name FROM Users ORDER BY first_name, last_name")
    users = cursor.fetchall()

    cursor.execute("SELECT lab_id, name FROM Labs ORDER BY name")
    labs = cursor.fetchall()

    cursor.execute("SELECT computer_id, hostname FROM Computers ORDER BY hostname")
    computers = cursor.fetchall()

    if request.method == "POST":
        user_id = request.form.get("user_id")
        lab_id = request.form.get("lab_id")
        computer_id = request.form.get("computer_id") or None
        start_dt = request.form.get("start_dt")
        end_dt = request.form.get("end_dt")
        purpose = request.form.get("purpose")
        status = request.form.get("status")

        try:
            conn.start_transaction()
            insert_sql = """
                INSERT INTO Reservations (user_id, lab_id, computer_id, start_dt, end_dt, purpose, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(insert_sql, (user_id, lab_id, computer_id, start_dt, end_dt, purpose, status))
            conn.commit()
            flash("Бронювання успішно створено.", "success")
            return redirect(url_for("reservations"))
        except Exception as exc:
            conn.rollback()
            flash(f"Помилка під час збереження: {exc}", "danger")

    cursor.close()
    conn.close()

    return render_template(
        "reservation_form.html",
        users=users,
        labs=labs,
        computers=computers,
        reservation=None,
    )


@app.route("/reservations/edit/<int:reservation_id>", methods=["GET", "POST"])
@role_required(["admin", "operator"])
def edit_reservation(reservation_id: int):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT user_id, first_name, last_name FROM Users ORDER BY first_name, last_name")
    users = cursor.fetchall()

    cursor.execute("SELECT lab_id, name FROM Labs ORDER BY name")
    labs = cursor.fetchall()

    cursor.execute("SELECT computer_id, hostname FROM Computers ORDER BY hostname")
    computers = cursor.fetchall()

    cursor.execute("SELECT * FROM Reservations WHERE reservation_id = %s", (reservation_id,))
    reservation = cursor.fetchone()

    if request.method == "POST":
        user_id = request.form.get("user_id")
        lab_id = request.form.get("lab_id")
        computer_id = request.form.get("computer_id") or None
        start_dt = request.form.get("start_dt")
        end_dt = request.form.get("end_dt")
        purpose = request.form.get("purpose")
        status = request.form.get("status")

        try:
            conn.start_transaction()
            update_sql = """
                UPDATE Reservations
                SET user_id = %s,
                    lab_id = %s,
                    computer_id = %s,
                    start_dt = %s,
                    end_dt = %s,
                    purpose = %s,
                    status = %s
                WHERE reservation_id = %s
            """
            cursor.execute(
                update_sql,
                (user_id, lab_id, computer_id, start_dt, end_dt, purpose, status, reservation_id),
            )
            conn.commit()
            flash("Бронювання успішно оновлено.", "success")
            return redirect(url_for("reservations"))
        except Exception as exc:
            conn.rollback()
            flash(f"Помилка під час оновлення: {exc}", "danger")

    cursor.close()
    conn.close()

    return render_template(
        "reservation_form.html",
        users=users,
        labs=labs,
        computers=computers,
        reservation=reservation,
    )


@app.route("/reports")
@role_required(["admin", "operator"])
def reports():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT l.name AS lab_name, COUNT(r.reservation_id) AS total_reservations
        FROM Labs l
        LEFT JOIN Reservations r ON l.lab_id = r.lab_id
        GROUP BY l.lab_id, l.name
        ORDER BY total_reservations DESC
    """)
    report_labs = cursor.fetchall()

    cursor.execute("""
        SELECT CONCAT(u.first_name, ' ', u.last_name) AS user_name,
               u.role,
               COUNT(r.reservation_id) AS total_reservations
        FROM Users u
        LEFT JOIN Reservations r ON u.user_id = r.user_id
        GROUP BY u.user_id, u.first_name, u.last_name, u.role
        ORDER BY total_reservations DESC, user_name
    """)
    report_users = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("reports.html", report_labs=report_labs, report_users=report_users)


@app.route("/admin/users")
@role_required(["admin"])
def admin_users():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT user_id, first_name, last_name, role, email FROM Users ORDER BY user_id")
    users = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("admin_users.html", users=users)


@app.route("/audit")
@role_required(["admin"])
def audit():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT audit_id, event_time, db_user, operation_type, table_name, record_id
        FROM AuditLog
        ORDER BY event_time DESC
        LIMIT 50
    """)
    logs = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("audit.html", logs=logs)


if __name__ == "__main__":
    app.run(debug=True)