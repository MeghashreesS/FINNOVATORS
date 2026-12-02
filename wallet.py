# Blueprint & helpers: wallet (Part 2 & Part 3)
#
# get_balance(user_id) -> float
# adjust_balance(user_id, delta, kind, note, other_user_id=None) -> None
# GET, POST /send -> send_money

from datetime import datetime, timedelta
import os
import secrets
from flask import Blueprint, current_app, flash, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.security import check_password_hash
from auth import current_user_id, login_required, verify_user_pin
import db

wallet_bp = Blueprint("wallet", __name__)

ALLOWED_RECEIPT_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def _is_valid_image_magic(head: bytes, ext: str) -> bool:
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return False


def save_receipt(file_storage) -> tuple[str | None, str | None]:
    """Validate and save an uploaded receipt image to uploads/receipts/.
    Returns (generated_filename, error_message)."""
    if not file_storage or not file_storage.filename:
        return None, None
    ext = os.path.splitext(file_storage.filename)[1].lower()
    if ext not in ALLOWED_RECEIPT_EXTS:
        return None, "Invalid receipt file type. Only PNG, JPG, or WEBP images are allowed."
    head = file_storage.stream.read(12)
    file_storage.stream.seek(0)
    if not _is_valid_image_magic(head, ext):
        return None, "Invalid image file. The file contents do not match a valid PNG, JPG, or WEBP image."
    receipt_dir = os.path.join(current_app.root_path, "uploads", "receipts")
    os.makedirs(receipt_dir, exist_ok=True)
    generated = secrets.token_hex(16) + ext
    file_storage.save(os.path.join(receipt_dir, generated))
    return generated, None


def is_balance_visible() -> bool:
    return bool(session.get("amounts_visible", False))


def format_money(value, visible: bool) -> str:
    """Format an amount, or mask it when the session is not revealed."""
    return f"₹{float(value or 0.0):,.2f}" if visible else "₹••••••"


def balance_display_for(user_id: int) -> tuple[str, bool, int]:
    """Return (masked_or_formatted_balance, is_visible, seconds_left)."""
    if is_balance_visible():
        return f"{get_balance(user_id):,.2f}", True, 0
    return "••••••", False, 0


def get_balance(user_id: int) -> float:
    """Return the user's current simulated account balance."""
    row = db.query("SELECT balance FROM users WHERE id = ?", (user_id,), one=True)
    return round(float(row["balance"]) if row else 0.0, 2)


def adjust_balance(
    user_id: int,
    delta: float,
    kind: str,
    note: str,
    other_user_id: int | None = None,
    receipt_file: str | None = None,
) -> None:
    """Atomically update users.balance and insert a transactions row."""
    delta = round(float(delta), 2)
    conn = db.get_db()
    row = conn.execute("SELECT balance FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise ValueError("User not found.")

    new_bal = round(float(row["balance"]) + delta, 2)
    if new_bal < 0:
        raise ValueError("That would leave your balance below ₹0.")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("UPDATE users SET balance = ? WHERE id = ?", (new_bal, user_id))

    if delta < 0:
        from_id = user_id
        to_id = other_user_id
        direction = "out"
    else:
        from_id = other_user_id if other_user_id is not None else user_id
        to_id = user_id if other_user_id is not None else None
        direction = "in"

    conn.execute(
        """
        INSERT INTO transactions (
            from_user_id, to_user_id, amount, created_at,
            external_name, note, direction, count_in_cash, receipt_file
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (
            from_id,
            to_id,
            round(abs(delta), 2),
            now_str,
            None if to_id is not None else kind,
            note,
            direction,
            receipt_file,
        ),
    )
    conn.commit()


@wallet_bp.route("/send", methods=["GET", "POST"])
@login_required
def send_money():
    uid = current_user_id()
    balance = get_balance(uid)
    balance_display, balance_visible, balance_seconds_left = balance_display_for(uid)
    friends = db.query(
        """
        SELECT u.id, u.name, u.phone
        FROM friends f
        JOIN users u ON u.id = f.friend_id
        WHERE f.user_id = ?
        ORDER BY u.name ASC
        """,
        (uid,),
    )

    if request.method == "POST":
        to_raw = request.form.get("to_user_id", "").strip()
        amt_raw = request.form.get("amount", "").strip()
        note = request.form.get("note", "").strip()
        pin = request.form.get("pin", "").strip()

        if not verify_user_pin(uid, pin):
            flash("Wrong PIN. Money was not sent.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        try:
            to_user_id = int(to_raw)
        except (TypeError, ValueError):
            flash("Please select a valid friend.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        if to_user_id == uid:
            flash("You cannot send money to yourself.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        is_friend = db.query(
            "SELECT id FROM friends WHERE user_id = ? AND friend_id = ?",
            (uid, to_user_id),
            one=True,
        )
        if is_friend is None:
            flash("You can only send money to people in your friends list.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        try:
            amount = round(float(amt_raw), 2)
        except (TypeError, ValueError):
            flash("Please enter a valid amount.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        if amount <= 0 or amount > 50000:
            flash("Amount must be above ₹0 and at most ₹50,000.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        if amount > balance:
            flash("That would leave your balance below ₹0.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        recipient = db.query("SELECT id, name FROM users WHERE id = ?", (to_user_id,), one=True)
        if recipient is None:
            flash("Recipient not found.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        if len(note) > 200:
            flash("Note must be 200 characters or fewer.", "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        tx_note = note or f"Sent to {recipient['name']}"
        try:
            adjust_balance(uid, -amount, "send", tx_note, other_user_id=to_user_id)
            adjust_balance(to_user_id, amount, "receive", note or f"Received from user #{uid}", other_user_id=uid)
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)

        tx_row = db.query(
            "SELECT id FROM transactions WHERE from_user_id = ? AND to_user_id = ? ORDER BY id DESC LIMIT 1",
            (uid, to_user_id),
            one=True,
        )
        return render_template(
            "transfer_done.html",
            verb="Sent",
            amount=amount,
            recipient_name=recipient["name"],
            kind="transaction",
            record_id=tx_row["id"] if tx_row else 0,
        )

    return render_template("send.html", friends=friends, balance=balance, balance_display=balance_display, balance_visible=balance_visible, balance_seconds_left=balance_seconds_left)



@wallet_bp.route("/balance/reveal", methods=["POST"])
@login_required
def balance_reveal():
    uid = current_user_id()
    next_url = request.referrer or url_for("home.home")
    pin = request.form.get("pin", "").strip()

    user = db.query(
        "SELECT id, pin_hash, failed_attempts, locked_until FROM users WHERE id = ?",
        (uid,),
        one=True,
    )
    if user is None:
        session.clear()
        return redirect(url_for("auth.login"))

    now = datetime.now()
    lock_expired = False
    if user["locked_until"]:
        locked_dt = datetime.strptime(user["locked_until"], "%Y-%m-%d %H:%M:%S")
        if now < locked_dt:
            remaining_sec = int((locked_dt - now).total_seconds()) + 1
            mins, secs = divmod(remaining_sec, 60)
            wait_str = f"{mins} minute(s) {secs} second(s)" if mins > 0 else f"{secs} second(s)"
            flash(f"Account locked after 5 wrong PINs. Try again in {wait_str}.", "error")
            return redirect(next_url)
        lock_expired = True

    if pin.isdigit() and len(pin) == 4 and check_password_hash(user["pin_hash"], pin):
        db.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
            (uid,),
        )
        session["amounts_visible"] = True
        flash("Amounts shown.", "success")
        return redirect(next_url)

    base_attempts = 0 if lock_expired else int(user["failed_attempts"] or 0)
    attempts = base_attempts + 1
    if attempts >= 5:
        locked_until = (now + timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
            (attempts, locked_until, uid),
        )
        flash("Account locked for 5 minutes after 5 incorrect PIN attempts.", "error")
    else:
        db.execute(
            "UPDATE users SET failed_attempts = ?, locked_until = NULL WHERE id = ?",
            (attempts, uid),
        )
        remaining = 5 - attempts
        flash(f"Wrong PIN. Amounts stay hidden. {remaining} attempt(s) left before 5-minute lock.", "error")

    return redirect(next_url)


@wallet_bp.route("/balance/hide", methods=["POST"])
@login_required
def balance_hide():
    session.pop("amounts_visible", None)
    flash("Amounts hidden.", "info")
    return redirect(request.referrer or url_for("home.home"))



@wallet_bp.route("/receipts/tx/<int:tx_id>", methods=["GET"])
@login_required
def tx_receipt(tx_id: int):
    from flask import abort
    uid = current_user_id()
    row = db.query(
        "SELECT from_user_id, to_user_id, receipt_file FROM transactions WHERE id = ?",
        (tx_id,),
        one=True,
    )
    if row is None or not row["receipt_file"]:
        abort(404)
    if uid != row["from_user_id"] and uid != row["to_user_id"]:
        abort(403)
    receipt_dir = os.path.join(current_app.root_path, "uploads", "receipts")
    return send_from_directory(receipt_dir, row["receipt_file"])



@wallet_bp.route("/receipt/add/<kind>/<int:record_id>", methods=["GET", "POST"])
@login_required
def receipt_add(kind: str, record_id: int):
    from flask import abort
    uid = current_user_id()
    if kind not in ("loan", "transaction"):
        abort(404)

    if kind == "loan":
        row = db.query("SELECT id, lender_id FROM loans WHERE id = ?", (record_id,), one=True)
        if row is None:
            abort(404)
        if row["lender_id"] != uid:
            abort(403)
    else:
        row = db.query("SELECT id, from_user_id, to_user_id, created_at FROM transactions WHERE id = ?", (record_id,), one=True)
        if row is None:
            abort(404)
        if row["from_user_id"] != uid or row["to_user_id"] == uid:
            abort(403)

    if request.method == "POST":
        receipt_filename, rec_err = save_receipt(request.files.get("receipt"))
        if rec_err:
            flash(rec_err, "error")
            return render_template("receipt_add.html", kind=kind, record_id=record_id)
        if not receipt_filename:
            flash("Please choose a receipt image to upload.", "error")
            return render_template("receipt_add.html", kind=kind, record_id=record_id)

        if kind == "loan":
            db.execute("UPDATE loans SET receipt_file = ? WHERE id = ?", (receipt_filename, record_id))
            flash("Receipt attached to loan.", "success")
            return redirect(url_for("loans.loans_list"))
        else:
            db.execute("UPDATE transactions SET receipt_file = ? WHERE id = ?", (receipt_filename, record_id))
            flash("Receipt attached to transfer.", "success")
            return redirect(url_for("home.history"))

    return render_template("receipt_add.html", kind=kind, record_id=record_id)
