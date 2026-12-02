# Blueprint: profile (Part 1 & 2)
#
# GET /profile -> profile

from flask import Blueprint, render_template, request, url_for
from auth import current_user, current_user_id, login_required
import db
import finance
import wallet

profile_bp = Blueprint("profile", __name__)


@profile_bp.route("/profile", methods=["GET"])
@login_required
def profile():
    uid = current_user_id()
    user = current_user()
    balance_display, balance_visible, balance_seconds_left = wallet.balance_display_for(uid)
    summary = finance.summary(uid)
    cash_left_display = f"{summary['cash_left']:,.2f}" if balance_visible else "••••••"
    cash_left_explain = finance.cash_left_explanation(uid) if balance_visible else ""

    friends_count = int(
        db.query("SELECT COUNT(*) AS cnt FROM friends WHERE user_id = ?", (uid,), one=True)["cnt"]
    )
    active_loans_count = int(
        db.query(
            "SELECT COUNT(*) AS cnt FROM loans WHERE (lender_id = ? OR borrower_id = ?) AND status != 'paid'",
            (uid, uid),
            one=True,
        )["cnt"]
    )
    total_lent_count = int(
        db.query("SELECT COUNT(*) AS cnt FROM loans WHERE lender_id = ?", (uid,), one=True)["cnt"]
    )
    total_borrowed_count = int(
        db.query("SELECT COUNT(*) AS cnt FROM loans WHERE borrower_id = ?", (uid,), one=True)["cnt"]
    )

    qr_url = request.host_url.rstrip("/") + url_for("friends.add_by_qr", phone=user["phone"])

    return render_template(
        "profile.html",
        user=user,
        balance=wallet.get_balance(uid),
        balance_display=balance_display,
        cash_left_display=cash_left_display,
        cash_left_explain=cash_left_explain,
        balance_visible=balance_visible,
        balance_seconds_left=balance_seconds_left,
        summary=summary,
        friends_count=friends_count,
        active_loans_count=active_loans_count,
        total_lent_count=total_lent_count,
        total_borrowed_count=total_borrowed_count,
        qr_url=qr_url,
    )
