# Package A  |  owner: Megha
# Demo data for the 5-minute demo script (PRD section 13).
#   4 users: Aarav, Rahul, Priya, + one parent. PIN 1234 for all, hashed.
#   Friendships between them, a few expenses, income and reserve set.
#   Aarav lends Rahul 500 so the demo has something to repay.
#   Simulated phone contacts for the Contacts screen, some registered, some not.

from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash
import db

DEMO_CONTACTS = [
    {"name": "Aarav Mehta", "phone": "9876543210"},
    {"name": "Rahul Verma", "phone": "9876543211"},
    {"name": "Priya Nair", "phone": "9876543212"},
    {"name": "Kavita (Parent)", "phone": "9876543213"},
    {"name": "Siddharth Rao", "phone": "9876543214"},
    {"name": "Neha Kulkarni", "phone": "9811223344"},
    {"name": "Kabir Sharma", "phone": "9822334455"},
    {"name": "Ishita Joshi", "phone": "9833445566"},
]


def seed_data() -> None:
    """Populate initial demo users, friendships, expenses, and sample loan."""
    existing = db.query("SELECT COUNT(*) AS cnt FROM users", one=True)
    if existing and existing["cnt"] > 0:
        return

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = date.today()
    this_month_str = today.strftime("%Y-%m-%d")
    last_month_str = (today.replace(day=1) - timedelta(days=5)).strftime("%Y-%m-%d")
    due_soon_str = (today + timedelta(days=10)).strftime("%Y-%m-%d")

    pin_hash = generate_password_hash("1234")

    users = [
        ("Aarav Mehta", "9876543210", 15000.0, 12000.0, 3000.0),
        ("Rahul Verma", "9876543211", 8000.0, 4500.0, 2000.0),
        ("Priya Nair", "9876543212", 12000.0, 18000.0, 3000.0),
        ("Kavita (Parent)", "9876543213", 45000.0, 150000.0, 15000.0),
        ("Siddharth Rao", "9876543214", 9000.0, 3000.0, 1500.0),
    ]

    user_ids = {}
    for name, phone, income, savings, reserve in users:
        uid = db.execute(
            """
            INSERT INTO users (
                name, phone, pin_hash, monthly_income, savings,
                emergency_reserve, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, phone, pin_hash, income, savings, reserve, now_str),
        )
        user_ids[phone] = uid

    aarav_id = user_ids["9876543210"]
    rahul_id = user_ids["9876543211"]
    priya_id = user_ids["9876543212"]
    parent_id = user_ids["9876543213"]

    # Mutual friendships (A->B and B->A) between Aarav, Rahul, Priya
    friend_pairs = [
        (aarav_id, rahul_id),
        (rahul_id, priya_id),
        (aarav_id, priya_id),
    ]
    for u1, u2 in friend_pairs:
        db.execute(
            "INSERT INTO friends (user_id, friend_id, created_at) VALUES (?, ?, ?)",
            (u1, u2, now_str),
        )
        db.execute(
            "INSERT INTO friends (user_id, friend_id, created_at) VALUES (?, ?, ?)",
            (u2, u1, now_str),
        )

    # Expenses: current month + at least one last month
    expenses = [
        # Aarav: 2900 this month, 1200 last month
        (aarav_id, 1800.0, "Food & Mess", this_month_str, 1),
        (aarav_id, 650.0, "Transport", this_month_str, 1),
        (aarav_id, 450.0, "Coffee & Snacks", this_month_str, 0),
        (aarav_id, 1200.0, "Books", last_month_str, 1),
        # Rahul: 3500 this month, 900 last month
        (rahul_id, 2200.0, "Hostel Mess", this_month_str, 1),
        (rahul_id, 800.0, "Mobile & Wi-Fi", this_month_str, 1),
        (rahul_id, 500.0, "Movies & Outing", this_month_str, 0),
        (rahul_id, 900.0, "Stationery", last_month_str, 1),
        # Priya: 2200 this month, 1100 last month
        (priya_id, 1500.0, "Groceries", this_month_str, 1),
        (priya_id, 700.0, "Books & Print", this_month_str, 1),
        (priya_id, 1100.0, "Weekend Travel", last_month_str, 0),
        # Kavita (Parent): 5000 this month, 4500 last month
        (parent_id, 5000.0, "Household", this_month_str, 1),
        (parent_id, 4500.0, "Utilities", last_month_str, 1),
    ]
    for uid, amt, cat, dt, essential in expenses:
        db.execute(
            """
            INSERT INTO expenses (user_id, amount, category, date, is_essential)
            VALUES (?, ?, ?, ?, ?)
            """,
            (uid, amt, cat, dt, essential),
        )

    # Aarav has already lent Rahul 500
    db.execute(
        """
        INSERT INTO loans (
            lender_id, borrower_id, amount, amount_repaid, due_date, status, created_at
        )
        VALUES (?, ?, ?, 0, ?, 'active', ?)
        """,
        (aarav_id, rahul_id, 500.0, due_soon_str, now_str),
    )
