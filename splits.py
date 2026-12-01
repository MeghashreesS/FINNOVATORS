# Blueprint: splits (Part 1 - Split a bill)
#
# GET       /splits                  splits_list
# GET, POST /splits/new              split_new
# GET       /splits/<int:split_id>   split_detail

from datetime import date, datetime
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from auth import current_user, current_user_id, login_required
import db

splits_bp = Blueprint("splits", __name__)

MAX_SPLIT_AMOUNT = 50000.0


def _user_friends(uid: int):
    return db.query(
        """
        SELECT u.id, u.name, u.phone
        FROM friends f
        JOIN users u ON u.id = f.friend_id
        WHERE f.user_id = ?
        ORDER BY u.name ASC
        """,
        (uid,),
    )


def _are_all_friends(uid: int, candidate_ids: list[int]) -> bool:
    if not candidate_ids:
        return False
    rows = db.query("SELECT friend_id FROM friends WHERE user_id = ?", (uid,))
    friend_set = {r["friend_id"] for r in rows}
    return all(cid != uid and cid in friend_set for cid in candidate_ids)


@splits_bp.route("/splits", methods=["GET"])
@login_required
def splits_list():
    uid = current_user_id()
    splits = db.query(
        """
        SELECT DISTINCT s.*, u.name AS payer_name
        FROM splits s
        JOIN users u ON u.id = s.payer_id
        LEFT JOIN split_shares ss ON ss.split_id = s.id
        WHERE s.payer_id = ? OR ss.user_id = ?
        ORDER BY s.id DESC
        """,
        (uid, uid),
    )
    return render_template("splits.html", splits=splits, detail_split=None, shares=[])


@splits_bp.route("/splits/new", methods=["GET", "POST"])
@login_required
def split_new():
    uid = current_user_id()
    me = current_user()
    friends = _user_friends(uid)
    default_due = date.today().strftime("%Y-%m-%d")

    if request.method == "POST":
        description = request.form.get("description", "").strip()
        total_raw = request.form.get("total_amount", "").strip()
        due_raw = request.form.get("due_date", "").strip()
        split_type = request.form.get("split_type", "equal").strip().lower()
        selected_raw = request.form.getlist("friend_ids")

        def _render_err(msg: str):
            flash(msg, "error")
            return render_template(
                "split_new.html",
                friends=friends,
                me=me,
                default_due=default_due,
                form_data=request.form,
                selected_ids=set(selected_raw),
            )

        if not description:
            return _render_err("Please enter a description (e.g. Dinner at Truffles).")

        if split_type not in ("equal", "custom"):
            split_type = "equal"

        try:
            total_amount = round(float(total_raw), 2)
        except (TypeError, ValueError):
            return _render_err("Please enter a valid total amount.")

        if total_amount <= 0 or total_amount > MAX_SPLIT_AMOUNT:
            return _render_err("Total amount must be greater than ₹0 and at most ₹50,000.")

        try:
            due_dt = datetime.strptime(due_raw, "%Y-%m-%d").date()
        except ValueError:
            return _render_err("Please enter a valid due date (YYYY-MM-DD).")

        if due_dt < date.today():
            return _render_err("Due date cannot be in the past.")

        try:
            friend_ids = list(dict.fromkeys(int(x) for x in selected_raw))
        except (TypeError, ValueError):
            return _render_err("Invalid friend selection.")

        if not friend_ids:
            return _render_err("Select at least one friend to split the bill with.")

        if not _are_all_friends(uid, friend_ids):
            return _render_err("Everyone selected must already be in your friends list.")

        total_paise = int(round(total_amount * 100))

        if split_type == "equal":
            n = len(friend_ids) + 1
            base_paise = total_paise // n
            remainder_paise = total_paise % n
            payer_amount = round((base_paise + remainder_paise) / 100.0, 2)
            friend_amounts = {fid: round(base_paise / 100.0, 2) for fid in friend_ids}
        else:
            try:
                payer_amt_raw = request.form.get("custom_payer", "0").strip() or "0"
                payer_amount = round(float(payer_amt_raw), 2)
            except (TypeError, ValueError):
                return _render_err("Enter a valid custom amount for your own share.")

            if payer_amount < 0:
                return _render_err("Custom shares cannot be negative.")

            friend_amounts = {}
            for fid in friend_ids:
                raw_val = request.form.get(f"custom_{fid}", "0").strip() or "0"
                try:
                    amt = round(float(raw_val), 2)
                except (TypeError, ValueError):
                    return _render_err("Enter valid custom amounts for every selected friend.")
                if amt < 0:
                    return _render_err("Custom shares cannot be negative.")
                friend_amounts[fid] = amt

            sum_paise = int(round(payer_amount * 100)) + sum(
                int(round(a * 100)) for a in friend_amounts.values()
            )
            if sum_paise != total_paise:
                diff_paise = sum_paise - total_paise
                direction = "over" if diff_paise > 0 else "short of"
                return _render_err(
                    f"Custom shares sum to ₹{sum_paise / 100:.2f}, which is "
                    f"₹{abs(diff_paise) / 100:.2f} {direction} ₹{total_amount:.2f}."
                )

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        due_str = due_dt.strftime("%Y-%m-%d")
        conn = db.get_db()
        try:
            cur = conn.execute(
                """
                INSERT INTO splits (
                    payer_id, description, total_amount, split_type, due_date, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, description, total_amount, split_type, due_str, now_str),
            )
            split_id = cur.lastrowid

            conn.execute(
                """
                INSERT INTO split_shares (split_id, user_id, amount, loan_id)
                VALUES (?, ?, ?, NULL)
                """,
                (split_id, uid, payer_amount),
            )

            for fid in friend_ids:
                share_amt = friend_amounts[fid]
                loan_id = None
                if share_amt > 0:
                    lcur = conn.execute(
                        """
                        INSERT INTO loans (
                            lender_id, borrower_id, amount, amount_repaid,
                            due_date, status, created_at
                        )
                        VALUES (?, ?, ?, 0, ?, 'active', ?)
                        """,
                        (uid, fid, share_amt, due_str, now_str),
                    )
                    loan_id = lcur.lastrowid

                conn.execute(
                    """
                    INSERT INTO split_shares (split_id, user_id, amount, loan_id)
                    VALUES (?, ?, ?, ?)
                    """,
                    (split_id, fid, share_amt, loan_id),
                )

            conn.commit()
        except Exception:
            conn.rollback()
            raise

        flash(f"Split '{description}' (₹{total_amount:.2f}) saved and loans created.", "success")
        return redirect(url_for("splits.split_detail", split_id=split_id))

    return render_template(
        "split_new.html",
        friends=friends,
        me=me,
        default_due=default_due,
        form_data={},
        selected_ids=set(),
    )


@splits_bp.route("/splits/<int:split_id>", methods=["GET"])
@login_required
def split_detail(split_id: int):
    uid = current_user_id()
    split = db.query(
        """
        SELECT s.*, u.name AS payer_name
        FROM splits s
        JOIN users u ON u.id = s.payer_id
        WHERE s.id = ?
        """,
        (split_id,),
        one=True,
    )
    if split is None:
        abort(404)

    shares_raw = db.query(
        """
        SELECT ss.*, u.name AS user_name,
               l.status AS loan_status, l.amount_repaid AS loan_repaid,
               l.amount AS loan_amount, l.due_date AS loan_due_date
        FROM split_shares ss
        JOIN users u ON u.id = ss.user_id
        LEFT JOIN loans l ON l.id = ss.loan_id
        WHERE ss.split_id = ?
        ORDER BY CASE WHEN ss.user_id = ? THEN 0 ELSE 1 END, u.name ASC
        """,
        (split_id, split["payer_id"]),
    )

    participant_ids = {s["user_id"] for s in shares_raw}
    if split["payer_id"] != uid and uid not in participant_ids:
        abort(403)

    today_dt = date.today()
    today_str = today_dt.strftime("%Y-%m-%d")
    shares = []
    friends_total = 0.0
    friends_settled = 0.0

    for row in shares_raw:
        item = dict(row)
        is_payer = item["user_id"] == split["payer_id"]
        item["is_payer"] = is_payer
        if not is_payer and item["loan_id"]:
            loan_amt = round(float(item["loan_amount"] or item["amount"]), 2)
            repaid = round(float(item["loan_repaid"] or 0.0), 2)
            left = round(max(0.0, loan_amt - repaid), 2)
            friends_total = round(friends_total + loan_amt, 2)
            friends_settled = round(friends_settled + min(loan_amt, repaid), 2)
            days_overdue = 0
            if item["loan_status"] != "paid" and item["loan_due_date"] and item["loan_due_date"] < today_str:
                due_dt = datetime.strptime(item["loan_due_date"], "%Y-%m-%d").date()
                days_overdue = max(0, (today_dt - due_dt).days)
            first_name = item["user_name"].split()[0]
            amt_str = f"₹{left:,.2f}"
            desc = split["description"]
            default_tone = "firm" if days_overdue >= 3 else ("neutral" if days_overdue >= 1 else "gentle")
            item["left"] = left
            item["default_tone"] = default_tone
            item["reminders"] = {
                "gentle": f"Hey {first_name}, no rush at all — just a nudge about the {amt_str} from {desc}, whenever suits you.",
                "neutral": f"Hi {first_name}, quick reminder about the {amt_str} from {desc} due on {split['due_date']}. Let me know when works.",
                "firm": (
                    f"Hi {first_name}, the {amt_str} from {desc} was due on {split['due_date']}"
                    + (f" ({days_overdue} day{'s' if days_overdue != 1 else ''} ago)" if days_overdue > 0 else "")
                    + ". Please settle it soon or propose an instalment on Finnovators."
                ),
            }
        else:
            item["left"] = 0.0
        shares.append(item)

    settle_pct = min(100, int(round((friends_settled / friends_total) * 100))) if friends_total > 0 else 100

    return render_template(
        "splits.html",
        splits=[],
        detail_split=split,
        shares=shares,
        friends_total=friends_total,
        friends_settled=friends_settled,
        settle_pct=settle_pct,
        is_payer_viewing=(split["payer_id"] == uid),
    )
