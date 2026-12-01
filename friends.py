# Package B  |  owner: <name>
# Blueprint: friends. Feature F2.
#
# GET   /friends                     friends_list
# POST  /friends/add                 friend_add        (by phone number)
# GET   /contacts                    contacts          (seeded fake phone contacts)
# POST  /contacts/add/<int:user_id>  contact_add
#
# A friendship is TWO rows in `friends` (A->B and B->A), inserted together.

from datetime import datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from auth import current_user, current_user_id, login_required
import db
import seed

friends_bp = Blueprint("friends", __name__)


def _add_friendship(user_a: int, user_b: int) -> None:
    """Insert both directions (A->B and B->A) of a friendship."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        "INSERT INTO friends (user_id, friend_id, created_at) VALUES (?, ?, ?)",
        (user_a, user_b, now_str),
    )
    db.execute(
        "INSERT INTO friends (user_id, friend_id, created_at) VALUES (?, ?, ?)",
        (user_b, user_a, now_str),
    )


def _are_friends(user_a: int, user_b: int) -> bool:
    row = db.query(
        "SELECT id FROM friends WHERE user_id = ? AND friend_id = ?",
        (user_a, user_b),
        one=True,
    )
    return row is not None


@friends_bp.route("/friends", methods=["GET"])
@login_required
def friends_list():
    uid = current_user_id()
    me = current_user()
    friend_rows = db.query(
        """
        SELECT u.id, u.name, u.phone, f.created_at
        FROM friends f
        JOIN users u ON u.id = f.friend_id
        WHERE f.user_id = ?
        ORDER BY u.name ASC
        """,
        (uid,),
    )
    friends = []
    for row in friend_rows:
        f = dict(row)
        lent_row = db.query(
            """
            SELECT COALESCE(SUM(MAX(0, amount - amount_repaid)), 0) AS total
            FROM loans
            WHERE lender_id = ? AND borrower_id = ? AND status != 'paid'
            """,
            (uid, f["id"]),
            one=True,
        )
        owed_row = db.query(
            """
            SELECT COALESCE(SUM(MAX(0, amount - amount_repaid)), 0) AS total
            FROM loans
            WHERE borrower_id = ? AND lender_id = ? AND status != 'paid'
            """,
            (uid, f["id"]),
            one=True,
        )
        net = round(float(lent_row["total"]) - float(owed_row["total"]), 2)
        f["net"] = net
        if net > 0:
            f["position_text"] = f"owes you ₹{net:,.2f}"
        elif net < 0:
            f["position_text"] = f"you owe ₹{abs(net):,.2f}"
        else:
            f["position_text"] = "all settled"
        friends.append(f)

    contact_rows = db.query("SELECT phone FROM contacts WHERE user_id = ?", (uid,))
    reg_phones = {r["phone"] for r in db.query("SELECT phone FROM users")}
    total_contacts = len(contact_rows)
    registered_contacts = sum(1 for c in contact_rows if c["phone"] in reg_phones)

    transactions = db.query(
        """
        SELECT t.*, sender.name AS from_name, receiver.name AS to_name
        FROM transactions t
        JOIN users sender ON sender.id = t.from_user_id
        JOIN users receiver ON receiver.id = t.to_user_id
        WHERE t.from_user_id = ? OR t.to_user_id = ?
        ORDER BY t.id DESC
        LIMIT 10
        """,
        (uid, uid),
    )
    return render_template(
        "friends.html",
        friends=friends,
        total_contacts=total_contacts,
        registered_contacts=registered_contacts,
        transactions=transactions,
        demo_balance=round(float(me["savings"]) if me else 0.0, 2),
        uid=uid,
    )


@friends_bp.route("/friends/add", methods=["POST"])
@login_required
def friend_add():
    uid = current_user_id()
    phone = request.form.get("phone", "").strip()

    if not (phone.isdigit() and len(phone) == 10):
        flash("Please enter a valid 10-digit phone number.", "error")
        return redirect(url_for("friends.friends_list"))

    target = db.query("SELECT id, name, phone FROM users WHERE phone = ?", (phone,), one=True)
    if target is None:
        flash("No registered user found with that phone number.", "error")
        return redirect(url_for("friends.friends_list"))

    if target["id"] == uid:
        flash("You cannot add yourself as a friend.", "error")
        return redirect(url_for("friends.friends_list"))

    if _are_friends(uid, target["id"]):
        flash(f"{target['name']} is already in your friends list.", "info")
        return redirect(url_for("friends.friends_list"))

    _add_friendship(uid, target["id"])
    flash(f"Added {target['name']} as a friend!", "success")
    return redirect(url_for("friends.friends_list"))


@friends_bp.route("/contacts", methods=["GET"])
@login_required
def contacts():
    uid = current_user_id()
    me = current_user()
    my_phone = me["phone"] if me else ""

    registered_rows = db.query("SELECT id, name, phone FROM users")
    by_phone = {row["phone"]: dict(row) for row in registered_rows}

    friend_rows = db.query("SELECT friend_id FROM friends WHERE user_id = ?", (uid,))
    friend_ids = {row["friend_id"] for row in friend_rows}

    saved_contacts = db.query(
        "SELECT name, phone FROM contacts WHERE user_id = ? ORDER BY name ASC",
        (uid,),
    )

    contact_items = []
    for c in saved_contacts:
        phone = c["phone"]
        if phone == my_phone:
            continue
        reg = by_phone.get(phone)
        if reg is not None:
            contact_items.append({
                "name": reg["name"],
                "phone": phone,
                "registered": True,
                "user_id": reg["id"],
                "is_friend": reg["id"] in friend_ids,
            })
        else:
            contact_items.append({
                "name": c["name"],
                "phone": phone,
                "registered": False,
                "user_id": None,
                "is_friend": False,
            })

    contact_items.sort(key=lambda item: (0 if item["registered"] else 1, item["name"].lower()))
    total_count = len(contact_items)
    registered_count = sum(1 for item in contact_items if item["registered"])

    return render_template(
        "contacts.html",
        contacts=contact_items,
        total_count=total_count,
        registered_count=registered_count,
    )


@friends_bp.route("/contacts/add/<int:user_id>", methods=["POST"])
@login_required
def contact_add(user_id: int):
    uid = current_user_id()
    target = db.query("SELECT id, name FROM users WHERE id = ?", (user_id,), one=True)
    if target is None:
        abort(404)

    if target["id"] == uid:
        flash("You cannot add yourself as a friend.", "error")
        return redirect(url_for("friends.contacts"))

    if _are_friends(uid, target["id"]):
        flash(f"{target['name']} is already your friend.", "info")
        return redirect(url_for("friends.contacts"))

    _add_friendship(uid, target["id"])
    flash(f"Added {target['name']} to your friends!", "success")
    return redirect(url_for("friends.contacts"))



@friends_bp.route("/scan", methods=["GET"])
@login_required
def scan():
    return render_template("scan.html")


@friends_bp.route("/add/<phone>", methods=["GET"])
def add_by_qr(phone: str):
    """Part 2: Landing route for Finnovators friend QR."""
    from flask import session
    uid = current_user_id()
    if uid is None:
        session["next_url"] = request.url
        flash("Please log in to add this friend.", "info")
        return redirect(url_for("auth.login"))

    if not (phone.isdigit() and len(phone) == 10):
        return render_template("add_qr.html", state="invalid", target=None, phone=phone)

    me = current_user()
    if me and me["phone"] == phone:
        return render_template("add_qr.html", state="self", target=me, phone=phone)

    target = db.query("SELECT id, name, phone FROM users WHERE phone = ?", (phone,), one=True)
    if target is None:
        return render_template("add_qr.html", state="unregistered", target=None, phone=phone)

    if _are_friends(uid, target["id"]):
        return render_template("add_qr.html", state="already_friends", target=target, phone=phone)

    return render_template("add_qr.html", state="confirm", target=target, phone=phone)
