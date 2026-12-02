# Package D  |  owner: <name>
# Blueprint: home. Features F7 and F12, plus in-app notifications.
#
# GET  /          home      renders all 9 numbers from finance.summary(user_id)
# GET  /history   history   every repayment: date, amount, confirmed or pending

from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, request, url_for
from auth import current_user, current_user_id, login_required
import db
import finance
import wallet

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
    due_allowances = _due_allowances(user_id)

    borrow_requests_to_me = int(br_row["cnt"]) if br_row else 0
    repayments_to_confirm = int(rep_row["cnt"]) if rep_row else 0
    overdue_loans = int(od_row["cnt"]) if od_row else 0
    family_requests = int(fam_row["cnt"]) if fam_row else 0
    allowances_due = len(due_allowances)
    total = (
        borrow_requests_to_me
        + repayments_to_confirm
        + overdue_loans
        + family_requests
        + allowances_due
        + len(db.query(
            "SELECT r.id FROM repayments r JOIN loans l ON l.id = r.loan_id WHERE l.borrower_id = ? AND r.confirmed = 1 AND r.method = 'cash'",
            (user_id,),
        ))
    )

    return {
        "borrow_requests_to_me": borrow_requests_to_me,
        "repayments_to_confirm": repayments_to_confirm,
        "overdue_loans": overdue_loans,
        "family_requests": family_requests,
        "allowances_due": allowances_due,
        "total": total,
    }


def _due_allowances(user_id: int) -> list[dict]:
    """Find active allowances due within 3 days or passed this month without being marked sent."""
    today_dt = date.today()
    current_ym = today_dt.strftime("%Y-%m")
    rows = db.query(
        """
        SELECT a.*, g.name AS giver_name, r.name AS receiver_name
        FROM allowances a
        JOIN users g ON g.id = a.giver_id
        JOIN users r ON r.id = a.receiver_id
        WHERE a.active = 1 AND (a.giver_id = ? OR a.receiver_id = ?)
        ORDER BY a.day_of_month ASC, a.id DESC
        """,
        (user_id, user_id),
    )
    due_list = []
    for row in rows:
        due_dt = today_dt.replace(day=int(row["day_of_month"]))
        days_until = (due_dt - today_dt).days
        if days_until > 3:
            continue
        sent_row = db.query(
            """
            SELECT id FROM transactions
            WHERE from_user_id = ? AND to_user_id = ?
              AND amount = ? AND substr(created_at, 1, 7) = ?
            LIMIT 1
            """,
            (row["giver_id"], row["receiver_id"], row["amount"], current_ym),
            one=True,
        )
        if sent_row is not None:
            continue
        due_date_label = due_dt.strftime("%d %B").lstrip("0")
        due_list.append({
            "id": row["id"],
            "giver_id": row["giver_id"],
            "receiver_id": row["receiver_id"],
            "giver_name": row["giver_name"],
            "receiver_name": row["receiver_name"],
            "amount": row["amount"],
            "label": row["label"],
            "due_date_label": due_date_label,
        })
    for rem in db.query(
        "SELECT * FROM allowance_reminders WHERE giver_id = ? AND active = 1 ORDER BY day_of_month ASC",
        (user_id,),
    ):
        due_dt = today_dt.replace(day=int(rem["day_of_month"]))
        if (due_dt - today_dt).days <= 3:
            due_date_label = due_dt.strftime("%d %B").lstrip("0")
            due_list.append({
                "id": None,
                "reminder_id": rem["id"],
                "giver_id": user_id,
                "receiver_id": None,
                "giver_name": "",
                "receiver_name": rem["person_name"],
                "amount": rem["amount"],
                "label": "Private reminder",
                "due_date_label": due_date_label,
            })

    return due_list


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

    for al in _due_allowances(user_id):
        if al.get("reminder_id"):
            items.append({
                "kind": "allowance_reminder",
                "text": f"Reminder: send ₹{al['amount']:,.2f} to {al['receiver_name']} on {al['due_date_label']}",
                "url": url_for("family.family"),
            })
        elif al["giver_id"] == user_id:
            recv_first = al["receiver_name"].split()[0]
            items.append({
                "kind": "allowance_giver",
                "allowance_id": al["id"],
                "text": f"{al['label']} for {recv_first} — ₹{al['amount']:,.2f} due on {al['due_date_label']}",
                "url": url_for("family.family"),
            })
        else:
            giver_first = al["giver_name"].split()[0]
            items.append({
                "kind": "allowance_receiver",
                "text": f"{al['label']} of ₹{al['amount']:,.2f} from {giver_first}, expected {al['due_date_label']}.",
                "url": url_for("family.family"),
            })

    cash_settled = db.query(
        """
        SELECT r.amount, r.date, u.name AS lender_name
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        JOIN users u ON u.id = l.lender_id
        WHERE l.borrower_id = ? AND r.confirmed = 1 AND r.method = 'cash'
        ORDER BY r.id DESC
        LIMIT 3
        """,
        (user_id,),
    )
    for cs in cash_settled:
        try:
            d_lbl = datetime.strptime(cs["date"], "%Y-%m-%d").strftime("%d %b").lstrip("0")
        except ValueError:
            d_lbl = cs["date"]
        amt_txt = f"₹{cs['amount']:,.2f}" if wallet.is_balance_visible() else "₹••••••"
        items.append({
            "kind": "cash_settled",
            "text": f"{cs['lender_name']} marked {amt_txt} as settled in cash · {d_lbl}",
            "url": url_for("home.history"),
        })

    recent_txs = db.query(
        """
        SELECT t.id, t.from_user_id, t.amount, t.note, t.created_at, t.receipt_file,
               u.name AS other_name
        FROM transactions t
        JOIN users u ON u.id = t.from_user_id
        WHERE t.to_user_id = ? AND t.direction = 'in' AND t.receipt_file IS NOT NULL
        ORDER BY t.id DESC
        LIMIT 3
        """,
        (user_id,),
    )
    for tx in recent_txs:
        amt_txt = f"₹{tx['amount']:,.2f}" if wallet.is_balance_visible() else "₹••••••"
        items.append({
            "kind": "tx_received",
            "other_id": tx["from_user_id"],
            "other_name": tx["other_name"],
            "text": f"{tx['other_name']} sent you {amt_txt}",
            "sub": tx["note"] or tx["created_at"][:10],
            "url": url_for("home.history"),
            "receipt_url": url_for("wallet.tx_receipt", tx_id=tx["id"]),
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

    today_str = date.today().strftime("%Y-%m-%d")
    loan_rows = db.query(
        """
        SELECT l.id, l.lender_id, l.borrower_id, l.amount, l.amount_repaid, l.due_date, l.status,
               lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        ORDER BY l.id DESC
        LIMIT 3
        """,
        (uid, uid),
    )
    recent_loans = []
    for row in loan_rows:
        is_lender = row["lender_id"] == uid
        left = round(max(0.0, row["amount"] - row["amount_repaid"]), 2)
        pct = min(100, int(round((row["amount_repaid"] / row["amount"]) * 100))) if row["amount"] > 0 else 0
        try:
            due_label = datetime.strptime(row["due_date"], "%Y-%m-%d").strftime("%d %b").lstrip("0")
        except ValueError:
            due_label = row["due_date"]
        recent_loans.append({
            "id": row["id"],
            "role": "lender" if is_lender else "borrower",
            "other_name": row["borrower_name"] if is_lender else row["lender_name"],
            "amount": row["amount"],
            "left": left,
            "status": row["status"],
            "progress_pct": pct,
            "due_label": due_label,
            "is_overdue": row["status"] != "paid" and row["due_date"] < today_str,
        })

    if summary["income"] > 0:
        spend_pct = min(100, int(round((summary["spent"] / summary["income"]) * 100)))
    else:
        spend_pct = 100 if summary["spent"] > 0 else 0

    repayments_net = (
        round(float(finance.repayments_net_this_month(uid)), 2)
        if hasattr(finance, "repayments_net_this_month")
        else 0.0
    )
    net_debt = round(summary["lent"] - summary["owed"], 2)
    fc_row = db.query("SELECT COUNT(*) AS cnt FROM friends WHERE user_id = ?", (uid,), one=True)
    friend_count = int(fc_row["cnt"]) if fc_row else 0

    balance_display, balance_visible, balance_seconds_left = wallet.balance_display_for(uid)
    cash_left_display = f"{summary['cash_left']:,.2f}" if balance_visible else "••••••"
    cash_left_explain = finance.cash_left_explanation(uid) if balance_visible else ""

    return render_template(
        "home.html",
        user=user,
        summary=summary,
        balance=wallet.get_balance(uid),
        cash_left_explain=finance.cash_left_explanation(uid) if balance_visible else "",
        balance_visible=balance_visible,
        balance_seconds_left=balance_seconds_left,
        attention_items=attention_items,
        active_parents=active_parents,
        recent_loans=recent_loans,
        spend_pct=spend_pct,
        repayments_net=repayments_net,
        net_debt=net_debt,
        friend_count=friend_count,
    )


@home_bp.route("/history", methods=["GET"])
@login_required
def history():
    uid = current_user_id()
    active_filter = request.args.get("filter", "all").strip().lower()
    if active_filter not in ("all", "lent", "borrowed", "repayments", "payments"):
        active_filter = "all"

    events = []

    def _fmt_date(dt_str: str) -> str:
        try:
            return datetime.strptime(dt_str[:10], "%Y-%m-%d").strftime("%d %b").lstrip("0")
        except ValueError:
            return dt_str[:10]

    # 1. Loans given & received
    loan_rows = db.query(
        """
        SELECT l.id, l.lender_id, l.borrower_id, l.amount, l.created_at, l.receipt_file,
               lender.name AS lender_name, borrower.name AS borrower_name
        FROM loans l
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        """,
        (uid, uid),
    )
    for l in loan_rows:
        if l["lender_id"] == uid:
            events.append({
                "sort_ts": l["created_at"],
                "id": l["id"],
                "date_label": _fmt_date(l["created_at"]),
                "category": "lent",
                "direction": "out",
                "amount": round(float(l["amount"]), 2),
                "description": f"You lent {l['borrower_name']}",
                "url": url_for("loans.loans_list"),
                "url_label": "View loan",
                "receipt_url": url_for("loans.loan_receipt", loan_id=l["id"]) if l["receipt_file"] else None,
            })
        else:
            events.append({
                "sort_ts": l["created_at"],
                "id": l["id"],
                "date_label": _fmt_date(l["created_at"]),
                "category": "borrowed",
                "direction": "in",
                "amount": round(float(l["amount"]), 2),
                "description": f"{l['lender_name']} lent you",
                "url": url_for("loans.loans_list"),
                "url_label": "View loan",
                "receipt_url": url_for("loans.loan_receipt", loan_id=l["id"]) if l["receipt_file"] else None,
            })

    # 2. Repayments
    rep_rows = db.query(
        """
        SELECT r.id, r.loan_id, r.amount, r.date, r.confirmed, r.method, r.receipt_file,
               l.lender_id, l.borrower_id,
               lender.name AS lender_name, borrower.name AS borrower_name
        FROM repayments r
        JOIN loans l ON l.id = r.loan_id
        JOIN users lender ON lender.id = l.lender_id
        JOIN users borrower ON borrower.id = l.borrower_id
        WHERE l.lender_id = ? OR l.borrower_id = ?
        """,
        (uid, uid),
    )
    for r in rep_rows:
        status_txt = "confirmed" if r["confirmed"] == 1 else "pending"
        if r["borrower_id"] == uid:
            events.append({
                "sort_ts": r["date"] + " 23:59:59",
                "id": r["id"],
                "date_label": _fmt_date(r["date"]),
                "category": "repayments",
                "direction": "out",
                "amount": round(float(r["amount"]), 2),
                "description": (
                    f"{r['lender_name']} marked {wallet.format_money(r['amount'], wallet.is_balance_visible())} as settled in cash"
                    if r["method"] == "cash"
                    else f"You repaid {r['lender_name']} ({status_txt})"
                ),
                "url": url_for("loans.loans_list"),
                "url_label": "View loan",
                "receipt_url": url_for("loans.receipt", rep_id=r["id"]) if r["receipt_file"] else None,
            })
        else:
            events.append({
                "sort_ts": r["date"] + " 23:59:59",
                "id": r["id"],
                "date_label": _fmt_date(r["date"]),
                "category": "repayments",
                "direction": "in",
                "amount": round(float(r["amount"]), 2),
                "description": (
                    f"You marked {wallet.format_money(r['amount'], wallet.is_balance_visible())} from {r['borrower_name']} as settled in cash"
                    if r["method"] == "cash"
                    else f"{r['borrower_name']} repaid you ({status_txt})"
                ),
                "url": url_for("loans.loans_list"),
                "url_label": "View loan",
                "receipt_url": url_for("loans.receipt", rep_id=r["id"]) if r["receipt_file"] else None,
            })

    # 3. Simulated & external payments + allowances marked sent
    tx_rows = db.query(
        """
        SELECT t.*, sender.name AS from_name, receiver.name AS to_name
        FROM transactions t
        JOIN users sender ON sender.id = t.from_user_id
        LEFT JOIN users receiver ON receiver.id = t.to_user_id
        WHERE t.from_user_id = ? OR t.to_user_id = ?
        """,
        (uid, uid),
    )
    for t in tx_rows:
        if t["to_user_id"] is None and t["external_name"]:
            d_dir = t["direction"] if t["direction"] in ("in", "out") else "out"
            desc = (
                f"Received from {t['external_name']} (recorded)"
                if d_dir == "in"
                else f"Paid {t['external_name']} (recorded)"
            )
            events.append({
                "sort_ts": t["created_at"],
                "id": t["id"],
                "date_label": _fmt_date(t["created_at"]),
                "category": "payments",
                "direction": d_dir,
                "amount": round(float(t["amount"]), 2),
                "description": desc,
                "url": None,
                "url_label": None,
            })
        elif t["from_user_id"] == uid:
            events.append({
                "sort_ts": t["created_at"],
                "id": t["id"],
                "date_label": _fmt_date(t["created_at"]),
                "category": "payments",
                "direction": "out",
                "amount": round(float(t["amount"]), 2),
                "description": f"Paid {t['to_name']} (demo)",
                "url": url_for("friends.friends_list"),
                "url_label": "Friends",
                "receipt_url": url_for("wallet.tx_receipt", tx_id=t["id"]) if t["receipt_file"] else None,
            })
        else:
            events.append({
                "sort_ts": t["created_at"],
                "id": t["id"],
                "date_label": _fmt_date(t["created_at"]),
                "category": "payments",
                "direction": "in",
                "amount": round(float(t["amount"]), 2),
                "description": f"Received from {t['from_name']} (demo)",
                "url": url_for("friends.friends_list"),
                "url_label": "Friends",
                "receipt_url": url_for("wallet.tx_receipt", tx_id=t["id"]) if t["receipt_file"] else None,
            })

    # 4. Splits
    split_rows = db.query(
        """
        SELECT DISTINCT s.*,
               (SELECT COUNT(*) FROM split_shares ss2 WHERE ss2.split_id = s.id) AS people_cnt,
               ss_me.amount AS my_share
        FROM splits s
        JOIN split_shares ss_me ON ss_me.split_id = s.id AND ss_me.user_id = ?
        """,
        (uid,),
    )
    for sp in split_rows:
        amt = sp["total_amount"] if sp["payer_id"] == uid else sp["my_share"]
        events.append({
            "sort_ts": sp["created_at"],
            "id": sp["id"],
            "date_label": _fmt_date(sp["created_at"]),
            "category": "lent" if sp["payer_id"] == uid else "borrowed",
            "direction": "out",
            "amount": round(float(amt), 2),
            "description": f"Split: {sp['description']}, {sp['people_cnt']} people",
            "url": url_for("splits.split_detail", split_id=sp["id"]),
            "url_label": "View split",
        })

    events.sort(key=lambda e: (e["sort_ts"], e["id"]), reverse=True)
    if active_filter != "all":
        events = [e for e in events if e["category"] == active_filter]

    return render_template("history.html", events=events, active_filter=active_filter)
