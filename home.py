# Package D  |  owner: <name>
# Blueprint: home. Features F7 and F12, plus in-app notifications.
#
# GET  /          home      renders all 9 numbers from finance.summary(user_id)
# GET  /history   history   every repayment: date, amount, confirmed or pending

from datetime import date, datetime
from flask import Blueprint, render_template, url_for
from auth import current_user, current_user_id, login_required
import db
import finance

home_bp = Blueprint("home", __name__)


def pending_items(user_id: int) -> dict:
    """Compute counts of pending in-app items for user_id from the database."""
    today_str = date.today().strftime("%Y-%m-%d")

    br_row = db.query(
        "SELECT COUNT(*) AS cnt FROM loan_requests WHERE lender_id = ? AND status = 'pending'",
        (user_id,),
        one=True,
    )
    rep_row = db.query(
        """
        SELECT COUNT(*) AS cnt
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        WHERE l.lender_id = ? AND r.confirmed = 0
        """,
        (user_id,),
        one=True,
    )
    od_row = db.query(
        """
        SELECT COUNT(*) AS cnt
        FROM loans
        WHERE (lender_id = ? OR borrower_id = ?)
          AND status != 'paid'
          AND due_date < ?
        """,
        (user_id, user_id, today_str),
        one=True,
    )
    fam_row = db.query(
        "SELECT COUNT(*) AS cnt FROM family_links WHERE child_id = ? AND status = 'pending'",
        (user_id,),
        one=True,
    )

    borrow_requests_to_me = int(br_row["cnt"]) if br_row else 0
    repayments_to_confirm = int(rep_row["cnt"]) if rep_row else 0
    overdue_loans = int(od_row["cnt"]) if od_row else 0
    family_requests = int(fam_row["cnt"]) if fam_row else 0
    total = (
        borrow_requests_to_me
        + repayments_to_confirm
        + overdue_loans
        + family_requests
    )

    return {
        "borrow_requests_to_me": borrow_requests_to_me,
        "repayments_to_confirm": repayments_to_confirm,
        "overdue_loans": overdue_loans,
        "family_requests": family_requests,
        "total": total,
    }


def _attention_items(user_id: int) -> list[dict]:
    """Build actionable one-line notifications for the Home 'Attention needed' card."""
    items = []
    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")

    repayments = db.query(
        """
        SELECT r.amount, u.name AS borrower_name
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        JOIN users u ON u.id = l.borrower_id
        WHERE l.lender_id = ? AND r.confirmed = 0
        ORDER BY r.id DESC
        """,
        (user_id,),
    )
    for rep in repayments:
        first_name = rep["borrower_name"].split()[0]
        items.append({
            "kind": "repay",
            "text": f"{first_name} repaid ₹{rep['amount']:.2f} — confirm it",
            "url": url_for("loans.loans_list"),
        })

    borrow_reqs = db.query(
        """
        SELECT r.amount, u.name AS borrower_name
        FROM loan_requests r
        JOIN users u ON u.id = r.borrower_id
        WHERE r.lender_id = ? AND r.status = 'pending'
        ORDER BY r.id DESC
        """,
        (user_id,),
    )
    for req in borrow_reqs:
        first_name = req["borrower_name"].split()[0]
        items.append({
            "kind": "borrow",
            "text": f"{first_name} wants to borrow ₹{req['amount']:.2f} — review",
            "url": url_for("loans.loans_list"),
        })

    overdue = db.query(
        """
        SELECT l.lender_id, l.borrower_id, l.amount, l.amount_repaid, l.due_date,
               lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE (l.lender_id = ? OR l.borrower_id = ?)
          AND l.status != 'paid'
          AND l.due_date < ?
        ORDER BY l.due_date ASC
        """,
        (user_id, user_id, today_str),
    )
    for loan in overdue:
        due_dt = datetime.strptime(loan["due_date"], "%Y-%m-%d").date()
        days = (today_dt - due_dt).days
        remaining = round(max(0.0, loan["amount"] - loan["amount_repaid"]), 2)
        if loan["lender_id"] == user_id:
            other = loan["borrower_name"].split()[0]
            text = f"₹{remaining:.2f} from {other} is overdue by {days} day{'s' if days != 1 else ''}"
        else:
            other = loan["lender_name"].split()[0]
            text = f"₹{remaining:.2f} to {other} is overdue by {days} day{'s' if days != 1 else ''}"
        items.append({
            "kind": "overdue",
            "text": text,
            "url": url_for("loans.loans_list"),
        })

    fam_reqs = db.query(
        """
        SELECT u.name AS parent_name
        FROM family_links fl
        JOIN users u ON u.id = fl.parent_id
        WHERE fl.child_id = ? AND fl.status = 'pending'
        ORDER BY fl.id DESC
        """,
        (user_id,),
    )
    for freq in fam_reqs:
        first_name = freq["parent_name"].split()[0]
        items.append({
            "kind": "family",
            "text": f"{first_name} wants to link as your parent — review",
            "url": url_for("family.family"),
        })

    return items


@home_bp.route("/", methods=["GET"])
@login_required
def home():
    uid = current_user_id()
    user = current_user()
    summary = finance.summary(uid)
    attention_items = _attention_items(uid)
    active_parents = db.query(
        """
        SELECT fl.id, u.name AS parent_name
        FROM family_links fl
        JOIN users u ON u.id = fl.parent_id
        WHERE fl.child_id = ? AND fl.status = 'active'
        ORDER BY fl.id DESC
        """,
        (uid,),
    )
    return render_template(
        "home.html",
        user=user,
        summary=summary,
        attention_items=attention_items,
        active_parents=active_parents,
    )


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
