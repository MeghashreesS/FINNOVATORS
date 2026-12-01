# Package D  |  owner: <name>
# Blueprint: family. Feature F8. The most privacy-sensitive file here.
#
# GET   /family                        family
# POST  /family/request                family_request   (by the child's phone number)
# POST  /family/<int:link_id>/accept   family_accept    <- child re-enters their PIN
# POST  /family/<int:link_id>/revoke   family_revoke
# GET   /family/child/<int:child_id>   family_child     READ-ONLY view
#
# Nothing is shared before status = 'active'. On /family/child, check on the server
# that an active link exists between current_user_id() and child_id, or 403.
# The parent can never edit, repay or lend. Revoking blocks access immediately.

from datetime import date, datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash
from auth import current_user_id, login_required, verify_user_pin
import db
import finance
import wallet

family_bp = Blueprint("family", __name__)


@family_bp.route("/family", methods=["GET"])
@login_required
def family():
    uid = current_user_id()

    incoming_requests = db.query(
        """
        SELECT fl.*, u.name AS parent_name, u.phone AS parent_phone
        FROM family_links fl
        JOIN users u ON u.id = fl.parent_id
        WHERE fl.child_id = ? AND fl.status = 'pending'
        ORDER BY fl.id DESC
        """,
        (uid,),
    )

    active_parents = db.query(
        """
        SELECT fl.*, u.name AS parent_name, u.phone AS parent_phone
        FROM family_links fl
        JOIN users u ON u.id = fl.parent_id
        WHERE fl.child_id = ? AND fl.status = 'active'
        ORDER BY fl.id DESC
        """,
        (uid,),
    )

    linked_children = db.query(
        """
        SELECT fl.*, u.name AS child_name, u.phone AS child_phone
        FROM family_links fl
        JOIN users u ON u.id = fl.child_id
        WHERE fl.parent_id = ? AND fl.status IN ('pending', 'active')
        ORDER BY CASE fl.status WHEN 'active' THEN 0 ELSE 1 END, fl.id DESC
        """,
        (uid,),
    )

    active_allowances = db.query(
        """
        SELECT a.*, g.name AS giver_name, r.name AS receiver_name
        FROM allowances a
        JOIN users g ON g.id = a.giver_id
        JOIN users r ON r.id = a.receiver_id
        WHERE (a.giver_id = ? OR a.receiver_id = ?) AND a.active = 1
        ORDER BY a.id DESC
        """,
        (uid, uid),
    )

    active_receivers = db.query(
        """
        SELECT u.id, u.name, u.phone
        FROM family_links fl
        JOIN users u ON u.id = CASE WHEN fl.parent_id = ? THEN fl.child_id ELSE fl.parent_id END
        WHERE (fl.parent_id = ? OR fl.child_id = ?) AND fl.status = 'active'
        ORDER BY u.name ASC
        """,
        (uid, uid, uid),
    )

    private_reminders = db.query(
        "SELECT * FROM allowance_reminders WHERE giver_id = ? AND active = 1 ORDER BY id DESC",
        (uid,),
    )

    return render_template(
        "family.html",
        incoming_requests=incoming_requests,
        active_parents=active_parents,
        linked_children=linked_children,
        active_allowances=active_allowances,
        active_receivers=active_receivers,
        private_reminders=private_reminders,
        show_allowance_form=False,
        uid=uid,
    )


@family_bp.route("/family/request", methods=["POST"])
@login_required
def family_request():
    uid = current_user_id()
    phone = request.form.get("phone", "").strip()

    if not (phone.isdigit() and len(phone) == 10):
        flash("Please enter a valid 10-digit phone number.", "error")
        return redirect(url_for("family.family"))

    child = db.query("SELECT id, name, phone FROM users WHERE phone = ?", (phone,), one=True)
    if child is None:
        flash("No registered user found with that phone number.", "error")
        return redirect(url_for("family.family"))

    if child["id"] == uid:
        flash("You cannot send a family link request to yourself.", "error")
        return redirect(url_for("family.family"))

    existing = db.query(
        """
        SELECT id, status FROM family_links
        WHERE parent_id = ? AND child_id = ? AND status IN ('pending', 'active')
        """,
        (uid, child["id"]),
        one=True,
    )
    if existing is not None:
        if existing["status"] == "active":
            flash(f"You are already linked to {child['name']}.", "info")
        else:
            flash(f"A link request to {child['name']} is already pending.", "info")
        return redirect(url_for("family.family"))

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """
        INSERT INTO family_links (parent_id, child_id, status, created_at)
        VALUES (?, ?, 'pending', ?)
        """,
        (uid, child["id"], now_str),
    )
    child_first = child["name"].split()[0]
    flash(
        f"Link request sent. {child_first} will see it on their Family page.",
        "success",
    )
    return redirect(url_for("family.family"))


@family_bp.route("/family/<int:link_id>/accept", methods=["POST"])
@login_required
def family_accept(link_id: int):
    uid = current_user_id()
    link = db.query("SELECT * FROM family_links WHERE id = ?", (link_id,), one=True)
    if link is None:
        abort(404)
    if link["child_id"] != uid:
        abort(403)
    if link["status"] != "pending":
        flash("This link request is no longer pending.", "error")
        return redirect(url_for("family.family"))

    pin = request.form.get("pin", "").strip()
    if not (pin.isdigit() and len(pin) == 4):
        flash("Please enter your 4-digit Finnovators PIN to accept.", "error")
        return redirect(url_for("family.family"))

    child_row = db.query("SELECT pin_hash FROM users WHERE id = ?", (uid,), one=True)
    if child_row is None or not check_password_hash(child_row["pin_hash"], pin):
        flash("Incorrect Finnovators PIN. Link was not activated.", "error")
        return redirect(url_for("family.family"))

    db.execute(
        "UPDATE family_links SET status = 'active' WHERE id = ? AND child_id = ?",
        (link_id, uid),
    )
    db.execute(
        """
        UPDATE allowances SET active = 1
        WHERE giver_id = ? AND receiver_id = ? AND active = 0
        """,
        (link["parent_id"], uid),
    )
    flash("Family link activated. Parent can now view your summary (read-only).", "success")
    return redirect(url_for("family.family"))


@family_bp.route("/family/<int:link_id>/revoke", methods=["POST"])
@login_required
def family_revoke(link_id: int):
    uid = current_user_id()
    link = db.query("SELECT * FROM family_links WHERE id = ?", (link_id,), one=True)
    if link is None:
        abort(404)
    if link["child_id"] != uid and link["parent_id"] != uid:
        abort(403)
    if link["status"] == "revoked":
        flash("This family link is already revoked.", "info")
        return redirect(url_for("family.family"))

    db.execute(
        "UPDATE family_links SET status = 'revoked' WHERE id = ?",
        (link_id,),
    )
    flash("Family link revoked. Read-only access has stopped immediately.", "info")
    return redirect(url_for("family.family"))


@family_bp.route("/family/child/<int:child_id>", methods=["GET"])
@login_required
def family_child(child_id: int):
    uid = current_user_id()
    active_link = db.query(
        """
        SELECT id FROM family_links
        WHERE parent_id = ? AND child_id = ? AND status = 'active'
        """,
        (uid, child_id),
        one=True,
    )
    if active_link is None:
        abort(403)

    child = db.query(
        "SELECT id, name, phone FROM users WHERE id = ?",
        (child_id,),
        one=True,
    )
    if child is None:
        abort(404)

    summary = finance.summary(child_id)
    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")

    loan_rows = db.query(
        """
        SELECT l.*, lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        ORDER BY
            CASE l.status WHEN 'active' THEN 0 WHEN 'partly_paid' THEN 1 ELSE 2 END,
            l.due_date ASC,
            l.id DESC
        """,
        (child_id, child_id),
    )

    loans_list = []
    overdue_alerts = []
    for row in loan_rows:
        item = dict(row)
        item["left"] = round(max(0.0, item["amount"] - item["amount_repaid"]), 2)
        item["role"] = "lender" if item["lender_id"] == child_id else "borrower"
        item["is_overdue"] = item["status"] != "paid" and item["due_date"] < today_str
        loans_list.append(item)
        if item["is_overdue"]:
            due_dt = datetime.strptime(item["due_date"], "%Y-%m-%d").date()
            days = (today_dt - due_dt).days
            other = item["borrower_name"] if item["role"] == "lender" else item["lender_name"]
            overdue_alerts.append({
                "role": item["role"],
                "other_name": other,
                "amount": item["left"],
                "days": days,
                "due_date": item["due_date"],
            })

    return render_template(
        "family_child.html",
        child=child,
        summary=summary,
        loans=loans_list,
        overdue_alerts=overdue_alerts,
    )



@family_bp.route("/family/allowance/new", methods=["GET", "POST"])
@login_required
def allowance_new():
    uid = current_user_id()
    active_receivers = db.query(
        """
        SELECT u.id, u.name, u.phone
        FROM family_links fl
        JOIN users u ON u.id = CASE WHEN fl.parent_id = ? THEN fl.child_id ELSE fl.parent_id END
        WHERE (fl.parent_id = ? OR fl.child_id = ?) AND fl.status = 'active'
        ORDER BY u.name ASC
        """,
        (uid, uid, uid),
    )

    if request.method == "POST":
        recv_raw = request.form.get("receiver_id", "").strip()
        label = request.form.get("label", "").strip()
        amt_raw = request.form.get("amount", "").strip()
        day_raw = request.form.get("day_of_month", "").strip()

        try:
            receiver_id = int(recv_raw)
        except (TypeError, ValueError):
            flash("Please select a linked family member.", "error")
            return redirect(url_for("family.allowance_new"))

        active_link = db.query(
            """
            SELECT id FROM family_links
            WHERE ((parent_id = ? AND child_id = ?) OR (parent_id = ? AND child_id = ?))
              AND status = 'active'
            """,
            (uid, receiver_id, receiver_id, uid),
            one=True,
        )
        if active_link is None:
            flash("An active accepted family link is required before setting up an allowance.", "error")
            return redirect(url_for("family.allowance_new"))

        if not label:
            flash("Please enter a label (e.g. Monthly pocket money).", "error")
            return redirect(url_for("family.allowance_new"))

        try:
            amount = round(float(amt_raw), 2)
        except (TypeError, ValueError):
            flash("Please enter a valid allowance amount.", "error")
            return redirect(url_for("family.allowance_new"))

        if amount <= 0 or amount > 50000:
            flash("Allowance amount must be above ₹0 and at most ₹50,000.", "error")
            return redirect(url_for("family.allowance_new"))

        try:
            day_of_month = int(day_raw)
        except (TypeError, ValueError):
            flash("Day of month must be a whole number between 1 and 28.", "error")
            return redirect(url_for("family.allowance_new"))

        if day_of_month < 1 or day_of_month > 28:
            flash("Day of month must be between 1 and 28 so every month has that day.", "error")
            return redirect(url_for("family.allowance_new"))

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """
            INSERT INTO allowances (
                giver_id, receiver_id, amount, day_of_month, label, active, created_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?)
            """,
            (uid, receiver_id, amount, day_of_month, label, now_str),
        )
        flash(f"Allowance '{label}' (₹{amount:.2f} on day {day_of_month}) saved.", "success")
        return redirect(url_for("family.family"))

    return render_template(
        "family.html",
        incoming_requests=[],
        active_parents=[],
        linked_children=[],
        active_allowances=[],
        active_receivers=active_receivers,
        show_allowance_form=True,
        uid=uid,
    )


@family_bp.route("/family/allowance/<int:a_id>/stop", methods=["POST"])
@login_required
def allowance_stop(a_id: int):
    uid = current_user_id()
    row = db.query("SELECT * FROM allowances WHERE id = ?", (a_id,), one=True)
    if row is None:
        abort(404)
    if row["giver_id"] != uid and row["receiver_id"] != uid:
        abort(403)

    db.execute("UPDATE allowances SET active = 0 WHERE id = ?", (a_id,))
    flash("Family allowance stopped.", "info")
    return redirect(url_for("family.family"))


@family_bp.route("/family/allowance/<int:a_id>/mark-sent", methods=["POST"])
@login_required
def allowance_mark_sent(a_id: int):
    uid = current_user_id()
    row = db.query(
        """
        SELECT a.*, r.name AS receiver_name
        FROM allowances a
        JOIN users r ON r.id = a.receiver_id
        WHERE a.id = ?
        """,
        (a_id,),
        one=True,
    )
    if row is None:
        abort(404)
    if row["giver_id"] != uid:
        abort(403)
    if row["active"] != 1:
        flash("This allowance is no longer active.", "warning")
        return redirect(url_for("family.family"))

    if not verify_user_pin(uid, request.form.get("pin", "")):
        flash("Incorrect or missing Finnovators PIN. Allowance was not marked as sent.", "error")
        return redirect(request.referrer or url_for("family.family"))

    if row["amount"] > wallet.get_balance(uid):
        flash("That would leave your balance below ₹0.", "error")
        return redirect(request.referrer or url_for("family.family"))

    wallet.adjust_balance(uid, -row["amount"], "allowance", row["label"], other_user_id=row["receiver_id"])
    wallet.adjust_balance(row["receiver_id"], row["amount"], "allowance_in", row["label"], other_user_id=uid)
    flash(
        f"DEMO — no real money moves: marked {row['label']} (₹{row['amount']:.2f}) as sent to {row['receiver_name']}.",
        "success",
    )
    return redirect(request.referrer or url_for("family.family"))



@family_bp.route("/onboarding/family", methods=["GET", "POST"])
@login_required
def onboarding_family():
    """Part 5 & 7: Optional multi-person earning-member onboarding."""
    uid = current_user_id()

    if request.method == "POST":
        names = request.form.getlist("person_name")
        phones = request.form.getlist("person_phone")
        amounts = request.form.getlist("amount")
        days = request.form.getlist("day_of_month")

        rows_data = []
        for idx in range(len(names)):
            p_name = (names[idx] or "").strip()
            p_phone = (phones[idx] if idx < len(phones) else "").strip()
            p_amt_raw = (amounts[idx] if idx < len(amounts) else "").strip()
            p_day_raw = (days[idx] if idx < len(days) else "").strip()

            if not p_name and not p_phone and not p_amt_raw:
                continue

            if not p_name:
                flash("Please enter a name for every person.", "error")
                return render_template("onboarding_family.html", form_data=request.form)
            if not (p_phone.isdigit() and len(p_phone) == 10):
                flash(f"Phone number for {p_name} must be exactly 10 digits.", "error")
                return render_template("onboarding_family.html", form_data=request.form)
            try:
                p_amt = round(float(p_amt_raw), 2)
            except (TypeError, ValueError):
                flash(f"Enter a valid amount for {p_name}.", "error")
                return render_template("onboarding_family.html", form_data=request.form)
            if p_amt <= 0 or p_amt > 50000:
                flash(f"Amount for {p_name} must be above ₹0 and at most ₹50,000.", "error")
                return render_template("onboarding_family.html", form_data=request.form)
            try:
                p_day = int(p_day_raw)
            except (TypeError, ValueError):
                flash(f"Day of month for {p_name} must be between 1 and 28.", "error")
                return render_template("onboarding_family.html", form_data=request.form)
            if p_day < 1 or p_day > 28:
                flash(f"Day of month for {p_name} must be between 1 and 28.", "error")
                return render_template("onboarding_family.html", form_data=request.form)

            rows_data.append((p_name, p_phone, p_amt, p_day))

        if not rows_data:
            flash("Add at least one person or click Skip for now.", "error")
            return render_template("onboarding_family.html", form_data=request.form)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        saved_count = 0
        for p_name, p_phone, p_amt, p_day in rows_data:
            target = db.query("SELECT id, name FROM users WHERE phone = ?", (p_phone,), one=True)
            if target is not None:
                if target["id"] == uid:
                    flash("You cannot set up a family allowance for yourself.", "error")
                    return render_template("onboarding_family.html", form_data=request.form)

                existing = db.query(
                    """
                    SELECT id, status FROM family_links
                    WHERE parent_id = ? AND child_id = ? AND status IN ('pending', 'active')
                    """,
                    (uid, target["id"]),
                    one=True,
                )
                if existing is None:
                    db.execute(
                        """
                        INSERT INTO family_links (parent_id, child_id, status, created_at)
                        VALUES (?, ?, 'pending', ?)
                        """,
                        (uid, target["id"], now_str),
                    )
                    is_active = 0
                else:
                    is_active = 1 if existing["status"] == "active" else 0

                db.execute(
                    """
                    INSERT INTO allowances (
                        giver_id, receiver_id, amount, day_of_month, label, active, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (uid, target["id"], p_amt, p_day, "Monthly family support", is_active, now_str),
                )
            else:
                db.execute(
                    """
                    INSERT INTO allowance_reminders (
                        giver_id, person_name, person_phone, amount, day_of_month, active, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, 1, ?)
                    """,
                    (uid, p_name, p_phone, p_amt, p_day, now_str),
                )
            saved_count += 1

        flash(f"Saved {saved_count} family allowance(s). Registered users must accept with their PIN.", "success")
        return redirect(url_for("family.family"))

    return render_template("onboarding_family.html", form_data={})


@family_bp.route("/family/reminder/<int:rem_id>/stop", methods=["POST"])
@login_required
def reminder_stop(rem_id: int):
    uid = current_user_id()
    row = db.query("SELECT * FROM allowance_reminders WHERE id = ?", (rem_id,), one=True)
    if row is None:
        abort(404)
    if row["giver_id"] != uid:
        abort(403)
    db.execute("UPDATE allowance_reminders SET active = 0 WHERE id = ?", (rem_id,))
    flash("Private allowance reminder stopped.", "info")
    return redirect(url_for("family.family"))
