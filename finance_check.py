"""Verify finance.py calculations by hand against all seeded demo users."""

import sys
import app as app_module
import db
import finance


def main() -> int:
    flask_app = app_module.create_app()
    mismatches = 0

    with flask_app.app_context():
        users = db.query(
            "SELECT id, name, phone, monthly_income, savings, emergency_reserve FROM users ORDER BY id"
        )
        for u in users:
            uid = u["id"]
            income = round(float(u["monthly_income"]), 2)
            spent = finance.month_expenses(uid)
            reserve = round(float(u["emergency_reserve"]), 2)
            owed = finance.amount_owed(uid)
            lent = finance.amount_lent(uid)

            hand_cash_left = round(income - spent - reserve, 2)
            fn_cash_left = finance.cash_left(uid)

            hand_safe_repay = round(min(owed, max(0.0, hand_cash_left)), 2)
            fn_safe_repay = finance.safe_to_repay(uid)

            hand_safe_spend = round(max(0.0, hand_cash_left - owed), 2)
            fn_safe_spend = finance.safe_to_spend_or_lend(uid)

            s = finance.summary(uid)

            print(
                f"{u['name']:<16} income {income:.2f}  spent {spent:.2f}  "
                f"reserve {reserve:.2f}  owed {owed:.2f}  lent {lent:.2f}"
            )
            checks = [
                ("cash_left", f"{income:.2f} - {spent:.2f} - {reserve:.2f}", hand_cash_left, fn_cash_left),
                ("safe_to_repay", f"min({owed:.2f}, max(0, {hand_cash_left:.2f}))", hand_safe_repay, fn_safe_repay),
                ("safe_to_spend_or_lend", f"max(0, {hand_cash_left:.2f} - {owed:.2f})", hand_safe_spend, fn_safe_spend),
                ("summary.cash_left", "matches cash_left()", hand_cash_left, s["cash_left"]),
            ]
            for label, expr, hand_val, fn_val in checks:
                status = "OK" if abs(hand_val - fn_val) < 0.005 else "MISMATCH"
                if status != "OK":
                    mismatches += 1
                print(f"    {label:<22} = {expr:<34} = {hand_val:>9.2f}   fn: {fn_val:>9.2f}   {status}")

    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
