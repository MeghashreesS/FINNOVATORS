# Blueprint & helpers: wallet (Part 2 & Part 3)
#
# get_balance(user_id) -> float
# adjust_balance(user_id, delta, kind, note, other_user_id=None) -> None
# GET, POST /send -> send_money

from datetime import datetime
from flask import Blueprint, flash, redirect, render_template, request, url_for
from auth import current_user_id, login_required, verify_user_pin
import db

wallet_bp = Blueprint("wallet", __name__)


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
            external_name, note, direction, count_in_cash
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            from_id,
            to_id,
            round(abs(delta), 2),
            now_str,
            None if to_id is not None else kind,
            note,
            direction,
        ),
    )
    conn.commit()


@wallet_bp.route("/send", methods=["GET", "POST"])
@login_required
def send_money():
    uid = current_user_id()
    balance = get_balance(uid)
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
            return render_template("send.html", friends=friends, balance=balance)

        try:
            to_user_id = int(to_raw)
        except (TypeError, ValueError):
            flash("Please select a valid friend.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        if to_user_id == uid:
            flash("You cannot send money to yourself.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        is_friend = db.query(
            "SELECT id FROM friends WHERE user_id = ? AND friend_id = ?",
            (uid, to_user_id),
            one=True,
        )
        if is_friend is None:
            flash("You can only send money to people in your friends list.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        try:
            amount = round(float(amt_raw), 2)
        except (TypeError, ValueError):
            flash("Please enter a valid amount.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        if amount <= 0 or amount > 50000:
            flash("Amount must be above ₹0 and at most ₹50,000.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        if amount > balance:
            flash("That would leave your balance below ₹0.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        recipient = db.query("SELECT id, name FROM users WHERE id = ?", (to_user_id,), one=True)
        if recipient is None:
            flash("Recipient not found.", "error")
            return render_template("send.html", friends=friends, balance=balance)

        tx_note = note or f"Sent to {recipient['name']}"
        try:
            adjust_balance(uid, -amount, "send", tx_note, other_user_id=to_user_id)
            adjust_balance(to_user_id, amount, "receive", f"Received from user #{uid}", other_user_id=uid)
        except ValueError as exc:
            flash(str(exc), "error")
            return render_template("send.html", friends=friends, balance=balance)

        flash(
            f"DEMO — no real money moves: sent ₹{amount:,.2f} to {recipient['name']}.",
            "success",
        )
        return redirect(url_for("home.home"))

    return render_template("send.html", friends=friends, balance=balance)
