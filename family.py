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
from auth import current_user_id, login_required
import db
import finance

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

    return render_template(
        "family.html",
        incoming_requests=incoming_requests,
        active_parents=active_parents,
        linked_children=linked_children,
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
