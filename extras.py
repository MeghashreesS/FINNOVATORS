# Package D  |  owner: <name>
# Blueprint: extras. Features F9, F10, F11, F13.
#
# GET   /banks                              banks              F9
# GET   /calendar                           calendar_view      F10
# GET   /plan                               plan               F11
# POST  /plan/instalment                    instalment_propose
# POST  /instalments/<int:plan_id>/accept   instalment_accept  <- moves the due date
# POST  /instalments/<int:plan_id>/decline  instalment_decline
# POST  /pay                                pay                F13, simulated only

import calendar as pycal
from datetime import date, datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from auth import current_user, current_user_id, login_required, verify_user_pin
import db
import finance
import wallet

extras_bp = Blueprint("extras", __name__)

OFFICIAL_BANKS = [
    {
        "name": "State Bank of India (SBI)",
        "url": "https://sbi.co.in/web/personal-banking/loans/personal-loans",
        "note": "Official SBI personal loans portal",
    },
    {
        "name": "HDFC Bank",
        "url": "https://www.hdfcbank.com/personal/borrow/popular-loans/personal-loan",
        "note": "Official HDFC Bank personal loan page",
    },
    {
        "name": "ICICI Bank",
        "url": "https://www.icicibank.com/personal-banking/loans/personal-loan",
        "note": "Official ICICI Bank personal loan page",
    },
    {
        "name": "Axis Bank",
        "url": "https://www.axisbank.com/retail/loans/personal-loan",
        "note": "Official Axis Bank personal loan page",
    },
    {
        "name": "Kotak Mahindra Bank",
        "url": "https://www.kotak.com/en/personal-banking/loans/personal-loan.html",
        "note": "Official Kotak Mahindra Bank personal loan page",
    },
]


def _projected_cash_walk(user_id: int) -> dict:
    """Compute projected-cash walk from finance.cash_left(user_id) across unpaid loans."""
    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")
    user = db.query(
        "SELECT emergency_reserve FROM users WHERE id = ?",
        (user_id,),
        one=True,
    )
    reserve = round(float(user["emergency_reserve"]) if user else 0.0, 2)
    starting_cash = finance.cash_left(user_id)

    loans = db.query(
        """
        SELECT l.*, lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE (l.lender_id = ? OR l.borrower_id = ?)
          AND l.status != 'paid'
        ORDER BY l.due_date ASC, l.id ASC
        """,
        (user_id, user_id),
    )

    events = []
    for loan in loans:
        remaining = round(max(0.0, loan["amount"] - loan["amount_repaid"]), 2)
        if remaining <= 0:
            continue
        is_lender = loan["lender_id"] == user_id
        is_overdue = loan["due_date"] < today_str
        effective_date = today_str if is_overdue else loan["due_date"]
        delta = remaining if is_lender else -remaining
        other_name = loan["borrower_name"] if is_lender else loan["lender_name"]
        events.append({
            "loan_id": loan["id"],
            "effective_date": effective_date,
            "due_date": loan["due_date"],
            "is_overdue": is_overdue,
            "is_lender": is_lender,
            "amount": remaining,
            "delta": delta,
            "other_name": other_name,
        })

    events.sort(key=lambda e: (e["effective_date"], e["loan_id"]))

    running = starting_cash
    walk = []
    danger_days = []

    for ev in events:
        running = round(running + ev["delta"], 2)
        is_danger = running < reserve
        shortfall = round(max(0.0, reserve - running), 2) if is_danger else 0.0
        entry = {
            **ev,
            "projected_cash": running,
            "is_danger": is_danger,
            "shortfall": shortfall,
        }
        walk.append(entry)
        if is_danger:
            danger_days.append({
                "date": ev["effective_date"],
                "projected_cash": running,
                "shortfall": shortfall,
                "other_name": ev["other_name"],
            })

    return {
        "starting_cash": starting_cash,
        "reserve": reserve,
        "walk": walk,
        "danger_days": danger_days,
    }


def _best_repay_suggestion(user_id: int, walk_data: dict) -> dict:
    """Suggest the best day to repay using safe_to_repay() and the projected-cash walk."""
    safe_amt = finance.safe_to_repay(user_id)
    owed = finance.amount_owed(user_id)
    today_str = date.today().strftime("%Y-%m-%d")

    if owed <= 0:
        return {
            "date": today_str,
            "headline": "You have no active loans to repay.",
            "detail": f"Estimated safe to repay: ₹{safe_amt:.2f}.",
        }

    if safe_amt >= owed and not walk_data["danger_days"]:
        return {
            "date": today_str,
            "headline": f"Today ({today_str}) is safe to repay up to ₹{safe_amt:.2f} (estimate).",
            "detail": "Your projected cash stays at or above your emergency reserve.",
        }

    inflow = next((w for w in walk_data["walk"] if w["is_lender"] and not w["is_danger"]), None)
    if inflow is not None:
        return {
            "date": inflow["effective_date"],
            "headline": f"Best day to repay: {inflow['effective_date']} (estimate)",
            "detail": (
                f"After receiving ₹{inflow['amount']:.2f} from {inflow['other_name']}, "
                f"your projected cash rises to ₹{inflow['projected_cash']:.2f}. "
                f"Today's safe-to-repay estimate is ₹{safe_amt:.2f}."
            ),
        }

    if safe_amt > 0:
        return {
            "date": today_str,
            "headline": f"Pay ₹{safe_amt:.2f} today ({today_str}) and split the rest (estimate).",
            "detail": (
                f"Paying the full ₹{owed:.2f} at once may drop your cash below your "
                f"emergency reserve (₹{walk_data['reserve']:.2f}). Consider proposing an instalment."
            ),
        }

    return {
        "date": today_str,
        "headline": "Hold off or propose an instalment plan (estimate).",
        "detail": (
            f"Your estimated safe-to-repay right now is ₹0.00 because cash left is "
            f"₹{walk_data['starting_cash']:.2f}."
        ),
    }


@extras_bp.route("/banks", methods=["GET"])
@login_required
def banks():
    return render_template("banks.html", banks=OFFICIAL_BANKS)


@extras_bp.route("/calendar", methods=["GET"])
@login_required
def calendar_view():
    uid = current_user_id()
    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")

    month_param = (request.args.get("m") or request.args.get("month") or "").strip()
    year, month = today_dt.year, today_dt.month
    if month_param:
        try:
            parsed = datetime.strptime(month_param + "-01", "%Y-%m-%d").date()
            year, month = parsed.year, parsed.month
        except ValueError:
            pass

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    month_key = f"{year:04d}-{month:02d}"
    month_name = pycal.month_name[month]

    loans = db.query(
        """
        SELECT l.*, lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE (l.lender_id = ? OR l.borrower_id = ?)
          AND l.status != 'paid'
        ORDER BY l.due_date ASC
        """,
        (uid, uid),
    )

    events_by_date = {}
    for loan in loans:
        remaining = round(max(0.0, loan["amount"] - loan["amount_repaid"]), 2)
        if remaining <= 0:
            continue
        is_lender = loan["lender_id"] == uid
        is_overdue = loan["due_date"] < today_str
        display_date = today_str if is_overdue else loan["due_date"]
        other_id = loan["borrower_id"] if is_lender else loan["lender_id"]
        other_name = loan["borrower_name"] if is_lender else loan["lender_name"]
        events_by_date.setdefault(display_date, []).append({
            "loan_id": loan["id"],
            "other_id": other_id,
            "other_name": other_name,
            "amount": remaining,
            "direction": "in" if is_lender else "out",
            "is_overdue": is_overdue,
            "label": f"Overdue (was {loan['due_date']})" if is_overdue else f"Loan due {loan['due_date']}",
        })

    for al in db.query(
        """
        SELECT a.*, g.name AS giver_name, r.name AS receiver_name
        FROM allowances a
        JOIN users g ON g.id = a.giver_id
        JOIN users r ON r.id = a.receiver_id
        WHERE a.active = 1 AND (a.giver_id = ? OR a.receiver_id = ?)
        """,
        (uid, uid),
    ):
        d_str = f"{year:04d}-{month:02d}-{int(al['day_of_month']):02d}"
        is_giver = al["giver_id"] == uid
        events_by_date.setdefault(d_str, []).append({
            "other_id": al["receiver_id"] if is_giver else al["giver_id"],
            "other_name": al["receiver_name"] if is_giver else al["giver_name"],
            "amount": round(float(al["amount"]), 2),
            "direction": "out" if is_giver else "in",
            "is_overdue": False,
            "label": al["label"],
        })

    for rem in db.query(
        "SELECT * FROM allowance_reminders WHERE giver_id = ? AND active = 1",
        (uid,),
    ):
        d_str = f"{year:04d}-{month:02d}-{int(rem['day_of_month']):02d}"
        events_by_date.setdefault(d_str, []).append({
            "other_id": int(rem["id"]),
            "other_name": rem["person_name"],
            "amount": round(float(rem["amount"]), 2),
            "direction": "out",
            "is_overdue": False,
            "label": "Monthly reminder (unregistered)",
        })

    cal = pycal.Calendar(firstweekday=0)  # Monday first
    cells = []
    for week in cal.monthdayscalendar(year, month):
        for d_num in week:
            if d_num == 0:
                cells.append({"day": 0, "date": "", "is_today": False, "has_in": False, "has_out": False, "has_over": False})
            else:
                d_str = f"{year:04d}-{month:02d}-{d_num:02d}"
                evs = events_by_date.get(d_str, [])
                cells.append({
                    "day": d_num,
                    "date": d_str,
                    "is_today": d_str == today_str,
                    "has_in": any(e["direction"] == "in" and not e["is_overdue"] for e in evs),
                    "has_out": any(e["direction"] == "out" and not e["is_overdue"] for e in evs),
                    "has_over": any(e["is_overdue"] for e in evs),
                })

    selected_date = (request.args.get("d") or request.args.get("day") or "").strip()
    if not selected_date:
        if today_str in events_by_date:
            selected_date = today_str
        else:
            future = sorted(d for d in events_by_date if d >= today_str)
            selected_date = future[0] if future else (sorted(events_by_date.keys())[0] if events_by_date else today_str)

    try:
        sel_dt = datetime.strptime(selected_date, "%Y-%m-%d").date()
        selected_label = sel_dt.strftime("%d %B").lstrip("0")
    except ValueError:
        selected_label = selected_date

    day_events = events_by_date.get(selected_date, [])
    walk_data = _projected_cash_walk(uid)

    return render_template(
        "calendar.html",
        month_name=month_name,
        year=year,
        month_key=month_key,
        prev_month=f"{prev_year:04d}-{prev_month:02d}",
        next_month=f"{next_year:04d}-{next_month:02d}",
        cells=cells,
        selected_date=selected_date,
        selected_label=selected_label,
        day_events=day_events,
        walk_data=walk_data,
    )


@extras_bp.route("/plan", methods=["GET"])
@login_required
def plan():
    uid = current_user_id()
    walk_data = _projected_cash_walk(uid)
    suggestion = _best_repay_suggestion(uid, walk_data)
    today_str = date.today().strftime("%Y-%m-%d")

    borrowed_loans = db.query(
        """
        SELECT l.*, u.name AS lender_name
        FROM loans l
        JOIN users u ON u.id = l.lender_id
        WHERE l.borrower_id = ? AND l.status != 'paid'
        ORDER BY l.due_date ASC
        """,
        (uid,),
    )
    proposable_loans = []
    for loan in borrowed_loans:
        item = dict(loan)
        item["left"] = round(max(0.0, item["amount"] - item["amount_repaid"]), 2)
        if item["left"] > 0:
            proposable_loans.append(item)

    incoming_plans = db.query(
        """
        SELECT p.*, l.amount AS loan_amount, l.amount_repaid, l.due_date AS current_due_date,
               borrower.name AS borrower_name
        FROM instalment_plans p
        JOIN loans l ON l.id = p.loan_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ?
        ORDER BY CASE p.status WHEN 'pending' THEN 0 ELSE 1 END, p.id DESC
        """,
        (uid,),
    )

    outgoing_plans = db.query(
        """
        SELECT p.*, l.amount AS loan_amount, l.amount_repaid, l.due_date AS current_due_date,
               lender.name AS lender_name
        FROM instalment_plans p
        JOIN loans l ON l.id = p.loan_id
        JOIN users lender ON lender.id = l.lender_id
        WHERE l.borrower_id = ?
        ORDER BY CASE p.status WHEN 'pending' THEN 0 ELSE 1 END, p.id DESC
        """,
        (uid,),
    )

    return render_template(
        "plan.html",
        suggestion=suggestion,
        walk_data=walk_data,
        proposable_loans=proposable_loans,
        incoming_plans=incoming_plans,
        outgoing_plans=outgoing_plans,
        today_str=today_str,
    )


@extras_bp.route("/plan/instalment", methods=["POST"])
@login_required
def instalment_propose():
    uid = current_user_id()
    loan_raw = request.form.get("loan_id", "").strip()
    amount_raw = request.form.get("amount_now", "").strip()
    rest_due_raw = request.form.get("rest_due_date", "").strip()

    try:
        loan_id = int(loan_raw)
    except (TypeError, ValueError):
        flash("Please select a valid loan.", "error")
        return redirect(url_for("extras.plan"))

    loan = db.query(
        """
        SELECT l.*, u.name AS lender_name
        FROM loans l
        JOIN users u ON u.id = l.lender_id
        WHERE l.id = ?
        """,
        (loan_id,),
        one=True,
    )
    if loan is None:
        abort(404)
    if loan["borrower_id"] != uid:
        abort(403)
    if loan["status"] == "paid":
        flash("This loan is already paid.", "info")
        return redirect(url_for("extras.plan"))

    outstanding = round(max(0.0, loan["amount"] - loan["amount_repaid"]), 2)
    try:
        amount_now = round(float(amount_raw), 2)
    except (TypeError, ValueError):
        flash("Please enter a valid initial payment amount.", "error")
        return redirect(url_for("extras.plan"))

    if amount_now <= 0 or amount_now >= outstanding:
        flash(
            f"Initial payment must be above ₹0 and below the outstanding balance (₹{outstanding:.2f}).",
            "error",
        )
        return redirect(url_for("extras.plan"))

    try:
        rest_dt = datetime.strptime(rest_due_raw, "%Y-%m-%d").date()
    except ValueError:
        flash("Please enter a valid due date (YYYY-MM-DD).", "error")
        return redirect(url_for("extras.plan"))

    if rest_dt < date.today():
        flash("Rest due date cannot be in the past.", "error")
        return redirect(url_for("extras.plan"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """
        INSERT INTO instalment_plans (loan_id, amount_now, rest_due_date, status, created_at)
        VALUES (?, ?, ?, 'pending', ?)
        """,
        (loan_id, amount_now, rest_dt.strftime("%Y-%m-%d"), now_str),
    )
    lender_first = loan["lender_name"].split()[0]
    flash(
        f"Instalment proposal sent. {lender_first} will see it on their Plan page.",
        "success",
    )
    return redirect(url_for("extras.plan"))


@extras_bp.route("/instalments/<int:plan_id>/accept", methods=["POST"])
@login_required
def instalment_accept(plan_id: int):
    uid = current_user_id()
    row = db.query(
        """
        SELECT p.*, l.lender_id, l.borrower_id
        FROM instalment_plans p
        JOIN loans l ON l.id = p.loan_id
        WHERE p.id = ?
        """,
        (plan_id,),
        one=True,
    )
    if row is None:
        abort(404)
    if row["lender_id"] != uid:
        abort(403)
    if row["status"] != "pending":
        flash("This instalment proposal is no longer pending.", "error")
        return redirect(url_for("extras.plan"))

    db.execute(
        "UPDATE instalment_plans SET status = 'accepted' WHERE id = ?",
        (plan_id,),
    )
    db.execute(
        "UPDATE loans SET due_date = ? WHERE id = ?",
        (row["rest_due_date"], row["loan_id"]),
    )
    flash(
        f"Instalment accepted. Loan due date moved to {row['rest_due_date']}.",
        "success",
    )
    return redirect(url_for("extras.plan"))


@extras_bp.route("/instalments/<int:plan_id>/decline", methods=["POST"])
@login_required
def instalment_decline(plan_id: int):
    uid = current_user_id()
    row = db.query(
        """
        SELECT p.*, l.lender_id
        FROM instalment_plans p
        JOIN loans l ON l.id = p.loan_id
        WHERE p.id = ?
        """,
        (plan_id,),
        one=True,
    )
    if row is None:
        abort(404)
    if row["lender_id"] != uid:
        abort(403)
    if row["status"] != "pending":
        flash("This instalment proposal is no longer pending.", "error")
        return redirect(url_for("extras.plan"))

    db.execute(
        "UPDATE instalment_plans SET status = 'declined' WHERE id = ?",
        (plan_id,),
    )
    flash("Instalment proposal declined.", "info")
    return redirect(url_for("extras.plan"))


@extras_bp.route("/pay", methods=["POST"])
@login_required
def pay():
    """F13: Simulated pay between two friends. DEMO — no real money moves."""
    uid = current_user_id()
    if not verify_user_pin(uid, request.form.get("pin", "")):
        flash("Incorrect or missing Finnovators PIN. Simulated payment was not recorded.", "error")
        return redirect(url_for("friends.friends_list"))

    to_raw = request.form.get("to_user_id", "").strip()
    amount_raw = request.form.get("amount", "").strip()

    try:
        to_user_id = int(to_raw)
    except (TypeError, ValueError):
        flash("Please select a valid friend to pay.", "error")
        return redirect(url_for("friends.friends_list"))

    if to_user_id == uid:
        flash("You cannot send a simulated payment to yourself.", "error")
        return redirect(url_for("friends.friends_list"))

    friend_link = db.query(
        "SELECT id FROM friends WHERE user_id = ? AND friend_id = ?",
        (uid, to_user_id),
        one=True,
    )
    if friend_link is None:
        flash("You can only send simulated payments to your friends.", "error")
        return redirect(url_for("friends.friends_list"))

    try:
        amount = round(float(amount_raw), 2)
    except (TypeError, ValueError):
        flash("Please enter a valid payment amount.", "error")
        return redirect(url_for("friends.friends_list"))

    if amount <= 0 or amount > 50000:
        flash("Simulated payment must be between ₹0.01 and ₹50,000.", "error")
        return redirect(url_for("friends.friends_list"))

    sender = current_user()
    recipient = db.query("SELECT id, name, savings FROM users WHERE id = ?", (to_user_id,), one=True)
    if recipient is None:
        abort(404)

    sender_bal = round(float(sender["savings"]), 2)
    if amount > sender_bal:
        flash(
            f"Insufficient demo balance (₹{sender_bal:.2f}) for ₹{amount:.2f} simulated payment.",
            "error",
        )
        return redirect(url_for("friends.friends_list"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """
        INSERT INTO transactions (from_user_id, to_user_id, amount, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (uid, to_user_id, amount, now_str),
    )
    db.execute(
        "UPDATE users SET savings = ROUND(savings - ?, 2) WHERE id = ?",
        (amount, uid),
    )
    db.execute(
        "UPDATE users SET savings = ROUND(savings + ?, 2) WHERE id = ?",
        (amount, to_user_id),
    )
    flash(
        f"DEMO — no real money moves: recorded ₹{amount:.2f} transfer to {recipient['name']}.",
        "success",
    )
    return redirect(url_for("friends.friends_list"))



@extras_bp.route("/pay/external", methods=["GET", "POST"])
@login_required
def pay_external():
    """Part 6: Recorded payment to/from an unregistered person. Not a loan."""
    uid = current_user_id()
    today_str = date.today().strftime("%Y-%m-%d")
    prefill_name = request.args.get("name", "").strip()
    prefill_phone = request.args.get("phone", "").strip()

    if request.method == "POST":
        ext_name = request.form.get("external_name", "").strip()
        ext_phone = request.form.get("external_phone", "").strip()
        amt_raw = request.form.get("amount", "").strip()
        direction = request.form.get("direction", "out").strip()
        tx_date = request.form.get("date", "").strip()
        note = request.form.get("note", "").strip()
        count_in_cash = 1 if request.form.get("count_in_cash") else 0

        if not ext_name:
            flash("Please enter the person's name.", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        if ext_phone and not (ext_phone.isdigit() and len(ext_phone) == 10):
            flash("Phone number must be 10 digits if provided.", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        try:
            amount = round(float(amt_raw), 2)
        except (TypeError, ValueError):
            flash("Please enter a valid amount.", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        if amount <= 0 or amount > 50000:
            flash("Amount must be above ₹0 and at most ₹50,000.", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        if direction not in ("out", "in"):
            direction = "out"

        try:
            parsed_dt = datetime.strptime(tx_date, "%Y-%m-%d").date()
        except ValueError:
            flash("Please enter a valid date (YYYY-MM-DD).", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        delta = -amount if direction == "out" else amount
        if delta < 0 and abs(delta) > wallet.get_balance(uid):
            flash("That would leave your balance below ₹0.", "error")
            return render_template(
                "pay_external.html",
                prefill_name=ext_name,
                prefill_phone=ext_phone,
                today_str=today_str,
            )

        created_str = parsed_dt.strftime("%Y-%m-%d") + " 12:00:00"
        conn = db.get_db()
        new_bal = round(wallet.get_balance(uid) + delta, 2)
        conn.execute("UPDATE users SET balance = ? WHERE id = ?", (new_bal, uid))
        conn.execute(
            """
            INSERT INTO transactions (
                from_user_id, to_user_id, amount, created_at,
                external_name, external_phone, note, direction, count_in_cash
            )
            VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, amount, created_str, ext_name, ext_phone, note, direction, count_in_cash),
        )
        conn.commit()
        flash(
            f"Recorded ₹{amount:.2f} {'to' if direction == 'out' else 'from'} {ext_name}. "
            "Recorded only — Finnovators does not move money.",
            "success",
        )
        return redirect(url_for("home.history", filter="payments"))

    return render_template(
        "pay_external.html",
        prefill_name=prefill_name,
        prefill_phone=prefill_phone,
        today_str=today_str,
    )
