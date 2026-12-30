from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from backend.database import get_db_connection

auth = Blueprint("auth", __name__)


# SIGNUP
@auth.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        fullname = request.form.get("fullname", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not fullname or not email or not password:
            flash("Please fill all fields.")
            return redirect(url_for("auth.signup"))

        if password != confirm_password:
            flash("Passwords do not match!")
            return redirect(url_for("auth.signup"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("auth.signup"))

        conn = get_db_connection()

        try:
            existing = conn.execute(
                "SELECT id FROM users WHERE email = %s", (email,)
            ).fetchone()

            if existing:
                flash("Email already registered!")
                return redirect(url_for("auth.signup"))

            hashed_password = generate_password_hash(password)

            conn.execute(
                "INSERT INTO users (fullname, email, password) VALUES (%s, %s, %s)",
                (fullname, email, hashed_password)
            )

            conn.commit()

        finally:
            conn.close()

        flash("Account created successfully! Please login.")
        return redirect(url_for("auth.login"))

    return render_template("signup.html")


# LOGIN
@auth.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db_connection()

        try:
            user = conn.execute(
                "SELECT * FROM users WHERE email = %s", (email,)
            ).fetchone()
        finally:
            conn.close()

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = user["id"]
            session["fullname"] = user["fullname"]

            return redirect(url_for("dashboard"))

        flash("Invalid email or password!")
        return redirect(url_for("auth.login"))

    return render_template("login.html")


# LOGOUT
@auth.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
