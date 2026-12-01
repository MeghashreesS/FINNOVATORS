# Package D  |  owner: <name>
# Blueprint: home. Features F7 and F12.
#
# GET  /          home      renders all 9 numbers from finance.summary(user_id)
# GET  /history   history   every repayment: date, amount, confirmed or pending
#
# Until Package C pushes finance.py, build the page against a hard-coded dict
# with the same 9 keys, then swap in the real call.

from flask import Blueprint, render_template
from auth import current_user, current_user_id, login_required
import db
import finance

home_bp = Blueprint("home", __name__)


@home_bp.route("/", methods=["GET"])
@login_required
def home():
    uid = current_user_id()
    user = current_user()
    summary = finance.summary(uid)
    return render_template("home.html", user=user, summary=summary)


@home_bp.route("/history", methods=["GET"])
@login_required
def history():
    uid = current_user_id()
    repayments = db.query(
        """
        SELECT r.id, r.loan_id, r.amount, r.date, r.confirmed,
               l.lender_id, l.borrower_id, l.amount AS loan_amount, l.status AS loan_status,
               lender.name AS lender_name,
               borrower.name AS borrower_name
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        ORDER BY r.date DESC, r.id DESC
        """,
        (uid, uid),
    )
    return render_template("history.html", repayments=repayments, uid=uid)
