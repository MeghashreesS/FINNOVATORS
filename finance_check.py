"""Verify finance.py calculations by hand against all seeded demo users."""

import sys
import app as app_module
import db
import finance
import wallet


def main() -> int:
    flask_app = app_module.create_app()
    mismatches = 0

    with flask_app.app_context():
        users = db.query(
            "SELECT id, name, phone, monthly_income, savings, emergency_reserve FROM users ORDER BY id"
        )
        for u in users:
            uid = u["id"]
            bal = wallet.get_balance(uid)
            income = round(float(u["monthly_income"]), 2)
            spent = finance.month_expenses(uid)
            reserve = round(float(u["emergency_reserve"]), 2)
            owed = finance.amount_owed(uid)
            lent = finance.amount_lent(uid)

            hand_headroom = round(income - spent - reserve, 2)
            fn_headroom = finance.budget_headroom(uid)

            hand_cash_left = round(max(0.0, min(bal - reserve, hand_headroom)), 2)
            fn_cash_left = finance.cash_left(uid)

            if fn_cash_left > bal:
                mismatches += 1
                print(f"FAIL: {u['name']} cash_left ({fn_cash_left:.2f}) > balance ({bal:.2f})!")

            s = finance.summary(uid)
            print(
                f"{u['name']:<16} bal {bal:>8.2f}  res {reserve:>8.2f}  "
                f"inc {income:>8.2f}  spent {spent:>7.2f}  headroom {fn_headroom:>8.2f}  "
                f"cash_left {fn_cash_left:>8.2f} (hand {hand_cash_left:>8.2f})  "
                f"{'OK' if abs(hand_cash_left - fn_cash_left) < 0.005 and fn_cash_left <= bal and s['cash_left'] == fn_cash_left else 'MISMATCH'}"
            )

    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
