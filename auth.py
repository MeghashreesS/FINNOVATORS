# Package A  |  owner: Megha
# Blueprint: auth. Feature F1.
#
# Routes      /signup  /otp  /otp/verify  /login  /logout  /demo-login/<int:user_id>
# Shared      login_required(view)      decorator used by EVERY other package
#             current_user() -> dict | None
#             current_user_id() -> int | None
#
# PIN hashing with werkzeug.security. 5 failures -> locked_until = now + 5 minutes.
# Never log or print a PIN.

from datetime import datetime, timedelta
from functools import wraps
import secrets
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
import db

auth_bp = Blueprint("auth", __name__)


def current_user_id() -> int | None:
    """Return the logged-in user's ID from the session, or None."""
    uid = session.get("user_id")
    if uid is None:
        return None
    try:
        return int(uid)
    except (TypeError, ValueError):
        return None


def current_user() -> dict | None:
    """Return the logged-in user's row as a dict (excluding pin_hash), or None."""
    uid = current_user_id()
    if uid is None:
        return None
    row = db.query(
        """
        SELECT id, name, phone, failed_attempts, locked_until,
               monthly_income, savings, emergency_reserve, created_at
        FROM users
        WHERE id = ?
        """,
        (uid,),
        one=True,
    )
    if row is None:
        return None
    return dict(row)


def login_required(view):
    """Decorator requiring an authenticated user session."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if current_user() is None:
            session.pop("user_id", None)
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped_view


def _demo_users():
    if not current_app.config.get("DEMO_MODE", False):
        return []
    return db.query(
        "SELECT id, name, phone FROM users ORDER BY id ASC LIMIT 4"
    )


@auth_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user() is not None:
        return redirect(url_for("home.home"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        pin = request.form.get("pin", "").strip()
        pin_confirm = request.form.get("pin_confirm", "").strip()

        if not name:
            flash("Please enter your full name.", "error")
            return render_template("signup.html", name=name, phone=phone)

        if not (phone.isdigit() and len(phone) == 10):
            flash("Phone number must be exactly 10 digits.", "error")
            return render_template("signup.html", name=name, phone=phone)

        if not (pin.isdigit() and len(pin) == 4):
            flash("PIN must be exactly 4 digits.", "error")
            return render_template("signup.html", name=name, phone=phone)

        if pin != pin_confirm:
            flash("PINs do not match. Please enter the same 4-digit PIN twice.", "error")
            return render_template("signup.html", name=name, phone=phone)

        existing = db.query("SELECT id FROM users WHERE phone = ?", (phone,), one=True)
        if existing is not None:
            flash("This phone number is already registered. Please log in.", "error")
            return render_template("signup.html", name=name, phone=phone)

        pin_hash = generate_password_hash(pin)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        user_id = db.execute(
            """
            INSERT INTO users (name, phone, pin_hash, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (name, phone, pin_hash, now_str),
        )

        session.clear()
        session["pending_otp_user_id"] = user_id
        session["demo_otp"] = str(secrets.randbelow(900000) + 100000)
        return redirect(url_for("auth.otp"))

    return render_template("signup.html", name="", phone="")


@auth_bp.route("/otp", methods=["GET"])
def otp():
    if not session.get("pending_otp_user_id"):
        if current_user() is not None:
            return redirect(url_for("home.home"))
        return redirect(url_for("auth.login"))

    demo_otp = session.get("demo_otp", "482910")
    return render_template("otp.html", demo_otp=demo_otp)


@auth_bp.route("/otp/verify", methods=["POST"])
def otp_verify():
    pending_user_id = session.get("pending_otp_user_id")
    if not pending_user_id:
        flash("Please sign up or log in first.", "warning")
        return redirect(url_for("auth.login"))

    code = request.form.get("otp", "").strip()
    if not (code.isdigit() and len(code) == 6):
        flash("Please enter any 6-digit code to verify.", "error")
        return redirect(url_for("auth.otp"))

    user = db.query("SELECT id, name FROM users WHERE id = ?", (pending_user_id,), one=True)
    if user is None:
        session.clear()
        flash("Account not found. Please sign up again.", "error")
        return redirect(url_for("auth.signup"))

    session.clear()
    session["user_id"] = user["id"]
    flash(f"Welcome to Finnovators, {user['name']}!", "success")
    return redirect(url_for("home.home"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user() is not None:
        return redirect(url_for("home.home"))

    demo_mode = bool(current_app.config.get("DEMO_MODE", False))
    demo_users = _demo_users()

    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        pin = request.form.get("pin", "").strip()

        if not (phone.isdigit() and len(phone) == 10):
            flash("Enter a valid 10-digit phone number.", "error")
            return render_template(
                "login.html",
                demo_mode=demo_mode,
                demo_users=demo_users,
                phone=phone,
            )

        user = db.query("SELECT * FROM users WHERE phone = ?", (phone,), one=True)
        if user is None:
            flash("Invalid phone number or PIN.", "error")
            return render_template(
                "login.html",
                demo_mode=demo_mode,
                demo_users=demo_users,
                phone=phone,
            )

        now = datetime.now()
        lock_expired = False
        if user["locked_until"]:
            locked_dt = datetime.strptime(user["locked_until"], "%Y-%m-%d %H:%M:%S")
            if now < locked_dt:
                remaining_sec = int((locked_dt - now).total_seconds()) + 1
                mins, secs = divmod(remaining_sec, 60)
                if mins > 0:
                    wait_str = f"{mins} minute(s) {secs} second(s)"
                else:
                    wait_str = f"{secs} second(s)"
                flash(
                    f"Account locked after 5 wrong PINs. Try again in {wait_str}.",
                    "error",
                )
                return render_template(
                    "login.html",
                    demo_mode=demo_mode,
                    demo_users=demo_users,
                    phone=phone,
                )
            lock_expired = True

        if check_password_hash(user["pin_hash"], pin):
            db.execute(
                "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
                (user["id"],),
            )
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("home.home"))

        base_attempts = 0 if lock_expired else int(user["failed_attempts"] or 0)
        attempts = base_attempts + 1
        if attempts >= 5:
            locked_until = (now + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
            db.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                (attempts, locked_until, user["id"]),
            )
            flash(
                "Account locked for 5 minutes after 5 incorrect PIN attempts.",
                "error",
            )
        else:
            db.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = NULL WHERE id = ?",
                (attempts, user["id"]),
            )
            remaining = 5 - attempts
            flash(
                f"Invalid phone number or PIN. {remaining} attempt(s) left before 5-minute lock.",
                "error",
            )

        return render_template(
            "login.html",
            demo_mode=demo_mode,
            demo_users=demo_users,
            phone=phone,
        )

    return render_template(
        "login.html",
        demo_mode=demo_mode,
        demo_users=demo_users,
        phone="",
    )


@auth_bp.route("/logout", methods=["GET"])
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/demo-login/<int:user_id>", methods=["POST"])
def demo_login(user_id: int):
    if not current_app.config.get("DEMO_MODE", False):
        abort(403)

    user = db.query("SELECT id, name FROM users WHERE id = ?", (user_id,), one=True)
    if user is None:
        abort(404)

    session.clear()
    session["user_id"] = user["id"]
    flash(f"Signed in as {user['name']} (Demo account).", "success")
    return redirect(url_for("home.home"))
