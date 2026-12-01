# Package B  |  owner: <name>
# Blueprint: loans. Features F3 and F4. The heaviest file in the project.
#
# GET        /loans                            loans_list
# GET, POST  /loans/lend                       lend      (saves immediately)
# GET, POST  /loans/borrow                     borrow    (creates a loan_request)
# POST       /requests/<int:req_id>/accept     request_accept   <- loan is created HERE
# POST       /requests/<int:req_id>/decline    request_decline
# POST       /requests/<int:req_id>/cancel     request_cancel
# POST       /loans/<int:loan_id>/repay        repay_record     (confirmed = 0)
# POST       /repayments/<int:rep_id>/confirm  repay_confirm    <- balance changes HERE
#
# Validate on the server: 0 < amount <= 50000, due_date not in the past,
# not yourself, friend must exist. Reject with a message and save nothing.
# Only the borrower may record a repayment. Only the lender may confirm one.
# Status moves active -> partly_paid -> paid.

from datetime import date, datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from auth import current_user_id, login_required
import db
import finance

loans_bp = Blueprint("loans", __name__)

MAX_LOAN_AMOUNT = 50000.0


def _user_friends(uid: int):
    return db.query(
        """
        SELECT u.id, u.name, u.phone
        FROM friends f
        JOIN users u ON u.id = f.friend_id
        WHERE f.user_id = ?
        ORDER BY u.name ASC
        """,
        (uid,),
    )


def _is_friend(uid: int, other_id: int) -> bool:
    row = db.query(
        "SELECT id FROM friends WHERE user_id = ? AND friend_id = ?",
        (uid, other_id),
        one=True,
    )
    return row is not None


def _validate_loan_form(uid: int, form):
    """Validate friend_id, amount, and due_date on the server.
    Returns (data_dict, error_message)."""
    friend_raw = form.get("friend_id", "").strip()
    amount_raw = form.get("amount", "").strip()
    due_raw = form.get("due_date", "").strip()

    try:
        friend_id = int(friend_raw)
    except (TypeError, ValueError):
        return None, "Please select a valid friend."

    if friend_id == uid:
        return None, "You cannot lend to or borrow from yourself."

    if not _is_friend(uid, friend_id):
        return None, "You can only lend to or borrow from people in your friends list."

    try:
        amount = round(float(amount_raw), 2)
    except (TypeError, ValueError):
        return None, "Please enter a valid amount."

    if amount <= 0 or amount > MAX_LOAN_AMOUNT:
        return None, "Amount must be greater than ₹0 and at most ₹50,000."

    try:
        due_dt = datetime.strptime(due_raw, "%Y-%m-%d").date()
    except ValueError:
        return None, "Please enter a valid due date (YYYY-MM-DD)."

    if due_dt < date.today():
        return None, "Due date cannot be in the past."

    return {
        "friend_id": friend_id,
        "amount": amount,
        "due_date": due_dt.strftime("%Y-%m-%d"),
    }, None


@loans_bp.route("/loans", methods=["GET"])
@login_required
def loans_list():
    uid = current_user_id()

    loan_rows = db.query(
        """
        SELECT l.*,
               lender.name AS lender_name,
               borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        ORDER BY
            CASE l.status WHEN 'active' THEN 0 WHEN 'partly_paid' THEN 1 ELSE 2 END,
            l.due_date ASC,
            l.id DESC
        """,
        (uid, uid),
    )

    loans_data = []
    for row in loan_rows:
        item = dict(row)
        reps = db.query(
            "SELECT * FROM repayments WHERE loan_id = ? ORDER BY id DESC",
            (item["id"],),
        )
        rep_list = [dict(r) for r in reps]
        pending_total = round(
            sum(r["amount"] for r in rep_list if r["confirmed"] == 0), 2
        )
        left_confirmed = round(max(0.0, item["amount"] - item["amount_repaid"]), 2)
        max_recordable = round(max(0.0, left_confirmed - pending_total), 2)
        pct = 0
        if item["amount"] > 0:
            pct = min(100, int(round((item["amount_repaid"] / item["amount"]) * 100)))

        item["repayments"] = rep_list
        item["pending_repayments"] = [r for r in rep_list if r["confirmed"] == 0]
        item["pending_total"] = pending_total
        item["left"] = left_confirmed
        item["max_recordable"] = max_recordable
        item["progress_pct"] = pct
        item["role"] = "lender" if item["lender_id"] == uid else "borrower"
        loans_data.append(item)

    incoming_requests = db.query(
        """
        SELECT r.*, u.name AS borrower_name, u.phone AS borrower_phone
        FROM loan_requests r
        JOIN users u ON u.id = r.borrower_id
        WHERE r.lender_id = ? AND r.status = 'pending'
        ORDER BY r.id DESC
        """,
        (uid,),
    )

    outgoing_requests = db.query(
        """
        SELECT r.*, u.name AS lender_name, u.phone AS lender_phone
        FROM loan_requests r
        JOIN users u ON u.id = r.lender_id
        WHERE r.borrower_id = ? AND r.status = 'pending'
        ORDER BY r.id DESC
        """,
        (uid,),
    )

    declined_requests = db.query(
        """
        SELECT r.*, u.name AS lender_name
        FROM loan_requests r
        JOIN users u ON u.id = r.lender_id
        WHERE r.borrower_id = ? AND r.status = 'declined'
        ORDER BY r.id DESC
        LIMIT 3
        """,
        (uid,),
    )

    summary = finance.summary(uid)
    return render_template(
        "loans.html",
        loans=loans_data,
        incoming_requests=incoming_requests,
        outgoing_requests=outgoing_requests,
        declined_requests=declined_requests,
        summary=summary,
    )


@loans_bp.route("/loans/lend", methods=["GET", "POST"])
@login_required
def lend():
    uid = current_user_id()
    friends = _user_friends(uid)
    safe_lend = finance.safe_to_spend_or_lend(uid)
    default_due = date.today().strftime("%Y-%m-%d")

    if request.method == "POST":
        data, err = _validate_loan_form(uid, request.form)
        if err:
            flash(err, "error")
            return render_template(
                "loan_new.html",
                mode="lend",
                friends=friends,
                safe_estimate=safe_lend,
                form_data=request.form,
                default_due=default_due,
            )

        if data["amount"] > safe_lend:
            flash(
                f"Estimate warning: lending ₹{data['amount']:.2f} is above your "
                f"estimated safe-to-lend amount of ₹{safe_lend:.2f}. Saved as requested.",
                "warning",
            )

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            INSERT INTO loans (
                lender_id, borrower_id, amount, amount_repaid, due_date, status, created_at
            )
            VALUES (?, ?, ?, 0, ?, 'active', ?)
            """,
            (uid, data["friend_id"], data["amount"], data["due_date"], now_str),
        )
        flash(f"Loan of ₹{data['amount']:.2f} recorded.", "success")
        return redirect(url_for("loans.loans_list"))

    return render_template(
        "loan_new.html",
        mode="lend",
        friends=friends,
        safe_estimate=safe_lend,
        form_data={},
        default_due=default_due,
    )


@loans_bp.route("/loans/borrow", methods=["GET", "POST"])
@login_required
def borrow():
    uid = current_user_id()
    friends = _user_friends(uid)
    safe_lend = finance.safe_to_spend_or_lend(uid)
    default_due = date.today().strftime("%Y-%m-%d")

    if request.method == "POST":
        data, err = _validate_loan_form(uid, request.form)
        if err:
            flash(err, "error")
            return render_template(
                "loan_new.html",
                mode="borrow",
                friends=friends,
                safe_estimate=safe_lend,
                form_data=request.form,
                default_due=default_due,
            )

        check = finance.can_i_repay(uid, data["amount"])
        if not check["ok"] or data["amount"] > safe_lend:
            flash(
                f"Estimate warning: borrowing ₹{data['amount']:.2f} may be hard to repay. "
                f"{check['reason']}",
                "warning",
            )

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            INSERT INTO loan_requests (
                lender_id, borrower_id, amount, due_date, status, created_at
            )
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (data["friend_id"], uid, data["amount"], data["due_date"], now_str),
        )
        lender_row = db.query("SELECT name FROM users WHERE id = ?", (data["friend_id"],), one=True)
        lender_first = lender_row["name"].split()[0] if lender_row else "Your friend"
        flash(
            f"Request sent. {lender_first} will see it on their Loans page. No balance changes until accepted.",
            "success",
        )
        return redirect(url_for("loans.loans_list"))

    return render_template(
        "loan_new.html",
        mode="borrow",
        friends=friends,
        safe_estimate=safe_lend,
        form_data={},
        default_due=default_due,
    )


@loans_bp.route("/requests/<int:req_id>/accept", methods=["POST"])
@login_required
def request_accept(req_id: int):
    uid = current_user_id()
    req = db.query("SELECT * FROM loan_requests WHERE id = ?", (req_id,), one=True)
    if req is None:
        abort(404)
    if req["lender_id"] != uid:
        abort(403)
    if req["status"] != "pending":
        flash("This borrow request is no longer pending.", "error")
        return redirect(url_for("loans.loans_list"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        "UPDATE loan_requests SET status = 'accepted' WHERE id = ?",
        (req_id,),
    )
    db.execute(
        """
        INSERT INTO loans (
            lender_id, borrower_id, amount, amount_repaid, due_date, status, created_at
        )
        VALUES (?, ?, ?, 0, ?, 'active', ?)
        """,
        (req["lender_id"], req["borrower_id"], req["amount"], req["due_date"], now_str),
    )
    flash(f"Accepted borrow request of ₹{req['amount']:.2f}. Loan is now active.", "success")
    return redirect(url_for("loans.loans_list"))


@loans_bp.route("/requests/<int:req_id>/decline", methods=["POST"])
@login_required
def request_decline(req_id: int):
    uid = current_user_id()
    req = db.query("SELECT * FROM loan_requests WHERE id = ?", (req_id,), one=True)
    if req is None:
        abort(404)
    if req["lender_id"] != uid:
        abort(403)
    if req["status"] != "pending":
        flash("This borrow request is no longer pending.", "error")
        return redirect(url_for("loans.loans_list"))

    db.execute(
        "UPDATE loan_requests SET status = 'declined' WHERE id = ?",
        (req_id,),
    )
    flash("Borrow request declined. No loan was created.", "info")
    return redirect(url_for("loans.loans_list"))


@loans_bp.route("/requests/<int:req_id>/cancel", methods=["POST"])
@login_required
def request_cancel(req_id: int):
    uid = current_user_id()
    req = db.query("SELECT * FROM loan_requests WHERE id = ?", (req_id,), one=True)
    if req is None:
        abort(404)
    if req["borrower_id"] != uid:
        abort(403)
    if req["status"] != "pending":
        flash("Only pending requests can be cancelled.", "error")
        return redirect(url_for("loans.loans_list"))

    db.execute(
        "UPDATE loan_requests SET status = 'cancelled' WHERE id = ?",
        (req_id,),
    )
    flash("Borrow request cancelled.", "info")
    return redirect(url_for("loans.loans_list"))


@loans_bp.route("/loans/<int:loan_id>/repay", methods=["POST"])
@login_required
def repay_record(loan_id: int):
    uid = current_user_id()
    loan = db.query("SELECT * FROM loans WHERE id = ?", (loan_id,), one=True)
    if loan is None:
        abort(404)
    if loan["borrower_id"] != uid:
        abort(403)
    if loan["status"] == "paid":
        flash("This loan is already fully paid.", "info")
        return redirect(url_for("loans.loans_list"))

    pending_row = db.query(
        """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM repayments
        WHERE loan_id = ? AND confirmed = 0
        """,
        (loan_id,),
        one=True,
    )
    pending_total = round(float(pending_row["total"] if pending_row else 0.0), 2)
    max_repay = round(max(0.0, loan["amount"] - loan["amount_repaid"] - pending_total), 2)

    if max_repay <= 0:
        flash(
            "You already have repayments waiting for lender confirmation covering the remaining balance.",
            "warning",
        )
        return redirect(url_for("loans.loans_list"))

    amount_raw = request.form.get("amount", "").strip()
    try:
        amount = round(float(amount_raw), 2)
    except (TypeError, ValueError):
        flash("Please enter a valid repayment amount.", "error")
        return redirect(url_for("loans.loans_list"))

    if amount <= 0 or amount > max_repay:
        flash(
            f"Repayment must be between ₹0.01 and ₹{max_repay:.2f} "
            "(remaining balance minus pending confirmations).",
            "error",
        )
        return redirect(url_for("loans.loans_list"))

    today_str = date.today().strftime("%Y-%m-%d")
    db.execute(
        """
        INSERT INTO repayments (loan_id, amount, date, confirmed)
        VALUES (?, ?, ?, 0)
        """,
        (loan_id, amount, today_str),
    )
    flash(
        f"Repayment of ₹{amount:.2f} recorded. Balance updates once the lender confirms.",
        "info",
    )
    return redirect(url_for("loans.loans_list"))


@loans_bp.route("/repayments/<int:rep_id>/confirm", methods=["POST"])
@login_required
def repay_confirm(rep_id: int):
    uid = current_user_id()
    row = db.query(
        """
        SELECT r.*, l.lender_id, l.borrower_id, l.amount AS loan_amount,
               l.amount_repaid, l.status AS loan_status
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        WHERE r.id = ?
        """,
        (rep_id,),
        one=True,
    )
    if row is None:
        abort(404)
    if row["lender_id"] != uid:
        abort(403)
    if row["confirmed"] == 1:
        flash("This repayment has already been confirmed.", "warning")
        return redirect(url_for("loans.loans_list"))

    new_repaid = round(row["amount_repaid"] + row["amount"], 2)
    if new_repaid >= round(row["loan_amount"], 2):
        new_repaid = round(row["loan_amount"], 2)
        new_status = "paid"
    else:
        new_status = "partly_paid"

    db.execute(
        "UPDATE repayments SET confirmed = 1 WHERE id = ? AND confirmed = 0",
        (rep_id,),
    )
    db.execute(
        "UPDATE loans SET amount_repaid = ?, status = ? WHERE id = ?",
        (new_repaid, new_status, row["loan_id"]),
    )
    flash(
        f"Confirmed repayment of ₹{row['amount']:.2f}. Loan status is now {new_status}.",
        "success",
    )
    return redirect(url_for("loans.loans_list"))
