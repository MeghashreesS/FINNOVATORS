# Package C  |  owner: <name>
# Blueprint: money. Features F5 and F6.
#
# GET        /spend                                   spend
# POST       /spend/profile                           profile_save     (income, savings, reserve)
# POST       /spend/expense/add                       expense_add
# POST       /spend/expense/<int:expense_id>/delete   expense_delete
# GET, POST  /repay                                   repay_check      (calls can_i_repay)
#
# A user may only delete their own expenses. Check ownership on the server.

from datetime import date, datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from auth import current_user, current_user_id, login_required
import db
import finance

money_bp = Blueprint("money", __name__)

CATEGORIES = [
    "Food & Mess",
    "Hostel & Rent",
    "Transport",
    "Mobile & Wi-Fi",
    "Books & Study",
    "Coffee & Snacks",
    "Entertainment",
    "Other",
]


@money_bp.route("/spend", methods=["GET"])
@login_required
def spend():
    uid = current_user_id()
    user = current_user()
    summary = finance.summary(uid)
    current_ym = date.today().strftime("%Y-%m")
    today_str = date.today().strftime("%Y-%m-%d")

    breakdown = db.query(
        """
        SELECT category, ROUND(SUM(amount), 2) AS total
        FROM expenses
        WHERE user_id = ? AND substr(date, 1, 7) = ?
        GROUP BY category
        ORDER BY total DESC
        """,
        (uid, current_ym),
    )

    expenses = db.query(
        """
        SELECT id, amount, category, date, is_essential
        FROM expenses
        WHERE user_id = ?
        ORDER BY date DESC, id DESC
        """,
        (uid,),
    )

    return render_template(
        "spend.html",
        user=user,
        summary=summary,
        breakdown=breakdown,
        expenses=expenses,
        categories=CATEGORIES,
        current_ym=current_ym,
        today_str=today_str,
    )


@money_bp.route("/spend/profile", methods=["POST"])
@login_required
def profile_save():
    uid = current_user_id()
    try:
        income = round(float(request.form.get("monthly_income", "").strip()), 2)
        savings = round(float(request.form.get("savings", "").strip()), 2)
        reserve = round(float(request.form.get("emergency_reserve", "").strip()), 2)
    except (TypeError, ValueError):
        flash("Please enter valid numbers for income, savings, and emergency reserve.", "error")
        return redirect(url_for("money.spend"))

    if income < 0 or savings < 0 or reserve < 0:
        flash("Income, savings, and emergency reserve cannot be negative.", "error")
        return redirect(url_for("money.spend"))

    db.execute(
        """
        UPDATE users
        SET monthly_income = ?, savings = ?, emergency_reserve = ?
        WHERE id = ?
        """,
        (income, savings, reserve, uid),
    )
    flash("Financial profile updated.", "success")
    return redirect(url_for("money.spend"))


@money_bp.route("/spend/expense/add", methods=["POST"])
@login_required
def expense_add():
    uid = current_user_id()
    amount_raw = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    date_raw = request.form.get("date", "").strip()
    is_essential = 1 if request.form.get("is_essential") else 0

    try:
        amount = round(float(amount_raw), 2)
    except (TypeError, ValueError):
        flash("Please enter a valid expense amount.", "error")
        return redirect(url_for("money.spend"))

    if amount <= 0:
        flash("Expense amount must be greater than ₹0.", "error")
        return redirect(url_for("money.spend"))

    if not category:
        flash("Please select or enter an expense category.", "error")
        return redirect(url_for("money.spend"))

    try:
        parsed_date = datetime.strptime(date_raw, "%Y-%m-%d").date()
    except ValueError:
        flash("Please enter a valid date (YYYY-MM-DD).", "error")
        return redirect(url_for("money.spend"))

    db.execute(
        """
        INSERT INTO expenses (user_id, amount, category, date, is_essential)
        VALUES (?, ?, ?, ?, ?)
        """,
        (uid, amount, category, parsed_date.strftime("%Y-%m-%d"), is_essential),
    )
    flash(f"Added ₹{amount:.2f} expense ({category}).", "success")
    return redirect(url_for("money.spend"))


@money_bp.route("/spend/expense/<int:expense_id>/delete", methods=["POST"])
@login_required
def expense_delete(expense_id: int):
    uid = current_user_id()
    exp = db.query("SELECT id, user_id FROM expenses WHERE id = ?", (expense_id,), one=True)
    if exp is None:
        abort(404)
    if exp["user_id"] != uid:
        abort(403)

    db.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, uid))
    flash("Expense deleted.", "info")
    return redirect(url_for("money.spend"))


@money_bp.route("/repay", methods=["GET", "POST"])
@login_required
def repay_check():
    uid = current_user_id()
    summary = finance.summary(uid)
    result = None
    checked_amount = None

    raw_amount = None
    if request.method == "POST":
        raw_amount = request.form.get("amount", "").strip()
    elif request.args.get("amount"):
        raw_amount = request.args.get("amount", "").strip()

    if raw_amount is not None and raw_amount != "":
        try:
            checked_amount = round(float(raw_amount), 2)
        except (TypeError, ValueError):
            flash("Please enter a valid amount to check.", "error")
            checked_amount = None

        if checked_amount is not None:
            if checked_amount <= 0:
                flash("Please enter an amount greater than ₹0.", "error")
                checked_amount = None
            else:
                result = finance.can_i_repay(uid, checked_amount)

    return render_template(
        "repay.html",
        summary=summary,
        result=result,
        checked_amount=checked_amount,
    )
