# Package C  |  owner: <name>
# The affordability engine. Feature F6. Pure calculation: no routes, no printing.
# PUSH THIS EARLY. Package D's dashboard cannot be built without summary().
#
#   month_expenses(user_id)        -> float   current calendar month only
#   amount_owed(user_id)           -> float
#   amount_lent(user_id)           -> float
#   cash_left(user_id)             -> float   income - month_expenses - emergency_reserve
#   safe_to_repay(user_id)         -> float   min(amount_owed, max(0, cash_left))
#   safe_to_spend_or_lend(user_id) -> float   max(0, cash_left - amount_owed)
#   can_i_repay(user_id, amount)   -> {"ok", "reason", "safe_to_repay", "shortfall"}
#   summary(user_id)               -> {"income", "spent", "reserve", "savings",
#                                      "cash_left", "owed", "lent",
#                                      "safe_to_repay", "safe_to_spend_or_lend"}
#
# Savings are reported but NEVER subtracted in cash_left.
# Round every returned amount to 2 decimals.

from datetime import date
import db
import wallet


def _r(value: float) -> float:
    return round(float(value or 0.0), 2)


def _user_profile(user_id: int) -> dict:
    row = db.query(
        "SELECT monthly_income, savings, emergency_reserve FROM users WHERE id = ?",
        (user_id,),
        one=True,
    )
    if row is None:
        return {"monthly_income": 0.0, "savings": 0.0, "emergency_reserve": 0.0}
    return {
        "monthly_income": _r(row["monthly_income"]),
        "savings": _r(row["savings"]),
        "emergency_reserve": _r(row["emergency_reserve"]),
    }


def month_expenses(user_id: int) -> float:
    """Sum expenses for the current calendar month only."""
    current_ym = date.today().strftime("%Y-%m")
    row = db.query(
        """
        SELECT COALESCE(SUM(amount), 0) AS total
        FROM expenses
        WHERE user_id = ? AND substr(date, 1, 7) = ?
        """,
        (user_id, current_ym),
        one=True,
    )
    return _r(row["total"] if row else 0.0)


def amount_owed(user_id: int) -> float:
    """Remaining unpaid balance on loans where user_id is the borrower."""
    row = db.query(
        """
        SELECT COALESCE(SUM(MAX(0, amount - amount_repaid)), 0) AS total
        FROM loans
        WHERE borrower_id = ? AND status != 'paid'
        """,
        (user_id,),
        one=True,
    )
    return _r(row["total"] if row else 0.0)


def amount_lent(user_id: int) -> float:
    """Remaining unpaid balance on loans where user_id is the lender."""
    row = db.query(
        """
        SELECT COALESCE(SUM(MAX(0, amount - amount_repaid)), 0) AS total
        FROM loans
        WHERE lender_id = ? AND status != 'paid'
        """,
        (user_id,),
        one=True,
    )
    return _r(row["total"] if row else 0.0)


def budget_headroom(user_id: int) -> float:
    """What is left of this month's income after spending and the reserve."""
    p = _user_profile(user_id)
    return _r(p["monthly_income"] - month_expenses(user_id) - p["emergency_reserve"])


def cash_left(user_id: int) -> float:
    """Safe to spend now: never more than you actually hold, minus your reserve,
    and never more than this month's budget allows."""
    p = _user_profile(user_id)
    in_account = _r(wallet.get_balance(user_id) - p["emergency_reserve"])
    return _r(max(0.0, min(in_account, budget_headroom(user_id))))


def cash_left_explanation(user_id: int) -> str:
    """One-line explanation of which limit (account balance or monthly budget) capped cash_left."""
    p = _user_profile(user_id)
    bal = _r(wallet.get_balance(user_id))
    res = p["emergency_reserve"]
    inc = p["monthly_income"]
    spent = month_expenses(user_id)
    in_account = _r(bal - res)
    headroom = _r(inc - spent - res)
    if in_account <= headroom:
        return f"Limited by your balance of ₹{bal:,.2f} minus your ₹{res:,.2f} reserve."
    return f"Limited by this month's budget: ₹{inc:,.2f} income − ₹{spent:,.2f} spent − ₹{res:,.2f} reserve."


def safe_to_repay(user_id: int) -> float:
    """min(amount_owed, max(0, cash_left))."""
    owed = amount_owed(user_id)
    left = cash_left(user_id)
    return _r(min(owed, max(0.0, left)))


def safe_to_spend_or_lend(user_id: int) -> float:
    """max(0, cash_left - amount_owed)."""
    left = cash_left(user_id)
    owed = amount_owed(user_id)
    return _r(max(0.0, left - owed))


def can_i_repay(user_id: int, amount: float) -> dict:
    """Evaluate whether repaying `amount` fits within estimated cash_left."""
    amt = _r(amount)
    left = cash_left(user_id)
    safe_repay_amt = safe_to_repay(user_id)

    if amt <= 0:
        return {
            "ok": False,
            "reason": "Enter an amount above ₹0 to check repayment affordability.",
            "safe_to_repay": safe_repay_amt,
            "shortfall": 0.0,
        }

    available = max(0.0, left)
    if left <= 0:
        shortfall = _r(amt)
        return {
            "ok": False,
            "reason": (
                f"Not recommended right now: your estimated cash left after expenses "
                f"and emergency reserve is ₹{left:.2f}, so paying ₹{amt:.2f} would dip into your reserve."
            ),
            "safe_to_repay": safe_repay_amt,
            "shortfall": shortfall,
        }

    if amt <= available:
        remaining = _r(available - amt)
        return {
            "ok": True,
            "reason": (
                f"Estimated safe to repay ₹{amt:.2f}: you keep ₹{remaining:.2f} "
                f"in cash left above your emergency reserve."
            ),
            "safe_to_repay": safe_repay_amt,
            "shortfall": 0.0,
        }

    shortfall = _r(amt - available)
    return {
        "ok": False,
        "reason": (
            f"Not recommended right now: ₹{amt:.2f} exceeds your estimated cash left "
            f"(₹{available:.2f}) by ₹{shortfall:.2f} and would cut into your emergency reserve."
        ),
        "safe_to_repay": safe_repay_amt,
        "shortfall": shortfall,
    }


def summary(user_id: int) -> dict:
    """Return all 9 financial summary figures rounded to 2 decimals."""
    profile = _user_profile(user_id)
    spent = month_expenses(user_id)
    left = cash_left(user_id)
    owed = amount_owed(user_id)
    lent = amount_lent(user_id)
    return {
        "income": profile["monthly_income"],
        "spent": spent,
        "reserve": profile["emergency_reserve"],
        "savings": profile["savings"],
        "cash_left": left,
        "owed": owed,
        "lent": lent,
        "safe_to_repay": _r(min(owed, max(0.0, left))),
        "safe_to_spend_or_lend": _r(max(0.0, left - owed)),
    }
