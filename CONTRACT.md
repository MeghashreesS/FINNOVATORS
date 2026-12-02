# Finnovators: CONTRACT.md

**Team 26NGB20136** | Source of truth for names. If this file and the PRD disagree, **this file wins**.

**The one rule:** every file has exactly **one owner**. Never edit a file you do not own. If you need
something changed in someone else's file, message them. This is what stops merge conflicts.

---

## 1. Folder and file structure

```
FINNOVATORS/
├── app.py                 # Package A  - creates the Flask app, registers blueprints
├── config.py              # Package A  - settings (DEMO_MODE, SECRET_KEY, DB path)
├── db.py                  # Package A  - database connection + query helpers
├── schema.sql             # Package A  - CREATE TABLE statements
├── seed.py                # Package A  - demo users and sample data
├── auth.py                # Package A  - signup, login, logout, login_required
├── friends.py             # Package B  - friends and contacts routes
├── loans.py               # Package B  - lend, borrow, requests, repayments
├── finance.py             # Package C  - affordability engine (pure calculations)
├── money.py               # Package C  - profile, expenses, "Can I repay?" routes
├── home.py                # Package D  - dashboard and history routes
├── extras.py              # Package D  - banks, calendar, plan, instalments, pay
├── family.py              # Package D  - family link (parent view)
├── requirements.txt       # Package A
├── templates/
│   ├── base.html          # Package A  - layout, bottom tab bar, flash messages
│   ├── login.html         # Package A
│   ├── signup.html        # Package A
│   ├── otp.html           # Package A
│   ├── friends.html       # Package B
│   ├── contacts.html      # Package B
│   ├── loans.html         # Package B
│   ├── loan_new.html      # Package B  - one form, used for both lend and borrow
│   ├── spend.html         # Package C
│   ├── repay.html         # Package C
│   ├── home.html          # Package D
│   ├── history.html       # Package D
│   ├── banks.html         # Package D
│   ├── calendar.html      # Package D
│   ├── plan.html          # Package D
│   ├── family.html        # Package D
│   └── family_child.html  # Package D
└── static/
    ├── css/style.css      # Package A
    └── js/app.js          # Package A
```

**Nobody creates files not on this list** without telling the team first.

---

## 2. Database tables

Written in `schema.sql` by Package A. Everyone else reads these names and never changes them.

```sql
CREATE TABLE users (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  name              TEXT    NOT NULL,
  phone             TEXT    NOT NULL UNIQUE,
  pin_hash          TEXT    NOT NULL,
  failed_attempts   INTEGER NOT NULL DEFAULT 0,
  locked_until      TEXT,
  monthly_income    REAL    NOT NULL DEFAULT 0,
  savings           REAL    NOT NULL DEFAULT 0,
  emergency_reserve REAL    NOT NULL DEFAULT 0,
  created_at        TEXT    NOT NULL
);

CREATE TABLE friends (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    INTEGER NOT NULL REFERENCES users(id),
  friend_id  INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT    NOT NULL
);

CREATE TABLE loans (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  lender_id     INTEGER NOT NULL REFERENCES users(id),
  borrower_id   INTEGER NOT NULL REFERENCES users(id),
  amount        REAL    NOT NULL,
  amount_repaid REAL    NOT NULL DEFAULT 0,
  due_date      TEXT    NOT NULL,
  status        TEXT    NOT NULL DEFAULT 'active',
  created_at    TEXT    NOT NULL
);

CREATE TABLE loan_requests (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  lender_id   INTEGER NOT NULL REFERENCES users(id),
  borrower_id INTEGER NOT NULL REFERENCES users(id),
  amount      REAL    NOT NULL,
  due_date    TEXT    NOT NULL,
  status      TEXT    NOT NULL DEFAULT 'pending',
  created_at  TEXT    NOT NULL
);

CREATE TABLE repayments (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id   INTEGER NOT NULL REFERENCES loans(id),
  amount    REAL    NOT NULL,
  date      TEXT    NOT NULL,
  confirmed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE expenses (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id      INTEGER NOT NULL REFERENCES users(id),
  amount       REAL    NOT NULL,
  category     TEXT    NOT NULL,
  date         TEXT    NOT NULL,
  is_essential INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE instalment_plans (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id       INTEGER NOT NULL REFERENCES loans(id),
  amount_now    REAL    NOT NULL,
  rest_due_date TEXT    NOT NULL,
  status        TEXT    NOT NULL DEFAULT 'pending',
  created_at    TEXT    NOT NULL
);

CREATE TABLE family_links (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  parent_id  INTEGER NOT NULL REFERENCES users(id),
  child_id   INTEGER NOT NULL REFERENCES users(id),
  status     TEXT    NOT NULL DEFAULT 'pending',
  created_at TEXT    NOT NULL
);

CREATE TABLE transactions (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  from_user_id INTEGER NOT NULL REFERENCES users(id),
  to_user_id   INTEGER NOT NULL REFERENCES users(id),
  amount       REAL    NOT NULL,
  created_at   TEXT    NOT NULL
);
```

### Fixed values

| Column | Allowed values (lowercase, exact) |
|---|---|
| `loans.status` | `active`, `partly_paid`, `paid` |
| `loan_requests.status` | `pending`, `accepted`, `declined`, `cancelled` |
| `instalment_plans.status` | `pending`, `accepted`, `declined` |
| `family_links.status` | `pending`, `active`, `revoked` |
| `repayments.confirmed` | `0` = waiting, `1` = confirmed |
| `expenses.is_essential` | `0` or `1` |

- Money: `REAL`, always rounded to 2 decimals before saving.
- Dates: text, `YYYY-MM-DD`. Timestamps: text, `YYYY-MM-DD HH:MM:SS`.
- `friends` holds **two rows per friendship** (A to B and B to A), inserted together.

---

## 3. Routes

Blueprints are registered with **no url_prefix**, so the paths below are the full paths.
Use `url_for('blueprint.function')` in templates, never a hand-typed path.

### auth.py — Package A
| Method | Path | Function | Does |
|---|---|---|---|
| GET, POST | `/signup` | `signup` | Create account, redirect to `/otp` |
| GET | `/otp` | `otp` | Shows the demo OTP, labelled "Demo OTP" |
| POST | `/otp/verify` | `otp_verify` | Accept any 6 digits, redirect to `/` |
| GET, POST | `/login` | `login` | Phone + PIN. 5 failures locks for 5 minutes |
| GET | `/logout` | `logout` | Clear session, redirect to `/login` |
| POST | `/demo-login/<int:user_id>` | `demo_login` | Only when `DEMO_MODE` is True |

### friends.py — Package B
| Method | Path | Function |
|---|---|---|
| GET | `/friends` | `friends_list` |
| POST | `/friends/add` | `friend_add` |
| GET | `/contacts` | `contacts` |
| POST | `/contacts/add/<int:user_id>` | `contact_add` |

### loans.py — Package B
| Method | Path | Function |
|---|---|---|
| GET | `/loans` | `loans_list` |
| GET, POST | `/loans/lend` | `lend` |
| GET, POST | `/loans/borrow` | `borrow` |
| POST | `/requests/<int:req_id>/accept` | `request_accept` |
| POST | `/requests/<int:req_id>/decline` | `request_decline` |
| POST | `/requests/<int:req_id>/cancel` | `request_cancel` |
| POST | `/loans/<int:loan_id>/repay` | `repay_record` |
| POST | `/repayments/<int:rep_id>/confirm` | `repay_confirm` |

### money.py — Package C
| Method | Path | Function |
|---|---|---|
| GET | `/spend` | `spend` |
| POST | `/spend/profile` | `profile_save` |
| POST | `/spend/expense/add` | `expense_add` |
| POST | `/spend/expense/<int:expense_id>/delete` | `expense_delete` |
| GET, POST | `/repay` | `repay_check` |

### home.py — Package D
| Method | Path | Function |
|---|---|---|
| GET | `/` | `home` |
| GET | `/history` | `history` |

### extras.py — Package D (P1)
| Method | Path | Function |
|---|---|---|
| GET | `/banks` | `banks` |
| GET | `/calendar` | `calendar_view` |
| GET | `/plan` | `plan` |
| POST | `/plan/instalment` | `instalment_propose` |
| POST | `/instalments/<int:plan_id>/accept` | `instalment_accept` |
| POST | `/instalments/<int:plan_id>/decline` | `instalment_decline` |
| POST | `/pay` | `pay` |

### family.py — Package D (P1)
| Method | Path | Function |
|---|---|---|
| GET | `/family` | `family` |
| POST | `/family/request` | `family_request` |
| POST | `/family/<int:link_id>/accept` | `family_accept` |
| POST | `/family/<int:link_id>/revoke` | `family_revoke` |
| GET | `/family/child/<int:child_id>` | `family_child` |

**Every route except `/login`, `/signup`, `/otp` and `/demo-login` carries `@login_required`.**

---

## 4. Shared functions

These signatures are frozen. Changing one breaks the other three packages, so message the team first.

### db.py — Package A
```python
get_db() -> sqlite3.Connection      # row_factory = sqlite3.Row, so rows work like dicts
query(sql, args=(), one=False)      # -> list[Row], or a single Row / None when one=True
execute(sql, args=()) -> int        # runs INSERT/UPDATE/DELETE, commits, returns lastrowid
init_db() -> None                   # runs schema.sql, then seed.py, if the DB file is missing
```

### auth.py — Package A
```python
login_required(view)                # decorator; redirects to /login when no session
current_user() -> dict | None       # the logged-in user's row as a dict
current_user_id() -> int | None
```

### finance.py — Package C (the affordability engine)
All amounts are floats rounded to 2 decimals. No route logic, no printing, pure calculation.

```python
month_expenses(user_id) -> float           # current calendar month only
amount_owed(user_id) -> float              # what this user still owes others
amount_lent(user_id) -> float              # what others still owe this user
budget_headroom(user_id) -> float          # monthly_income - month_expenses - emergency_reserve
cash_left(user_id) -> float                # max(0, min(balance - emergency_reserve, budget_headroom)) -- safe cash left can never exceed money actually held
safe_to_repay(user_id) -> float            # min(amount_owed, max(0, cash_left))
safe_to_spend_or_lend(user_id) -> float    # max(0, cash_left - amount_owed)

can_i_repay(user_id, amount) -> dict
# {"ok": bool, "reason": str, "safe_to_repay": float, "shortfall": float}

summary(user_id) -> dict
# {"income", "spent", "reserve", "savings", "cash_left",
#  "owed", "lent", "safe_to_repay", "safe_to_spend_or_lend"}
```

`summary()` is what `home.py` calls for the dashboard. **Package C writes this first** and pushes it
early, because Packages C and D both depend on it.

Savings are reported but never subtracted in `cash_left`.
Every number shown to a user is labelled **"estimate"** in the template.

---

## 5. Work packages

### Package A — Foundation and Auth  (Megha)
`app.py`, `config.py`, `db.py`, `schema.sql`, `seed.py`, `auth.py`,
`templates/base.html`, `login.html`, `signup.html`, `otp.html`,
`static/css/style.css`, `static/js/app.js`, `requirements.txt`

Features F1. **Everyone is blocked until `base.html` and `db.py` are pushed, so push those first,
within the first 45 minutes, even if login is not finished.**

### Package B — Friends and Loans
`friends.py`, `loans.py`, `templates/friends.html`, `contacts.html`, `loans.html`, `loan_new.html`

Features F2, F3, F4. The heaviest package: take the strongest coder.

### Package C — Money and the affordability engine
`finance.py`, `money.py`, `templates/spend.html`, `repay.html`

Features F5, F6. Write and push `finance.py` first, before the templates.

### Package D — Dashboard, history and P1 extras
`home.py`, `extras.py`, `family.py`, `templates/home.html`, `history.html`,
`banks.html`, `calendar.html`, `plan.html`, `family.html`, `family_child.html`

Features F7, F12 in P0; then F8, F9, F10, F11, F13 in Phase 3.
D has the lightest P0 load on purpose, because D carries most of Phase 3.

---

## 6. Build order

```
Hour 1   A: schema.sql, db.py, base.html, style.css  --> PUSH IMMEDIATELY
         B, C, D: read the PRD, sketch your screens, wait for the push

Hour 2   A: auth.py, login, signup        |  B: friends.py + templates
         C: finance.py --> PUSH EARLY     |  D: home.py with hard-coded zeros

Hour 3   A: seed.py, demo mode, polish    |  B: loans.py, lend and borrow
         C: money.py, spend.html          |  D: swap in finance.summary(), history

Hour 4   B: repayments and confirmation   |  C: repay.html
         A + D: wire everything together, test the full flow
```

Packages B, C and D run **in parallel** once Hour 1 is pushed. Only two dependencies exist:
everyone needs A's `base.html` and `db.py`; D needs C's `finance.py`.

Phase 3: D leads on F8 to F11 while A, B and C test, fix bugs and rehearse the demo.

---

## 7. Definition of done

A package is done when the box below is ticked **and the work is pushed to `main`**.

**Package A**
- [ ] `python app.py` starts with no errors on a fresh laptop, no database file present
- [ ] Sign up, log out, log back in with the PIN works
- [ ] 5 wrong PINs locks the account for 5 minutes
- [ ] Opening any other page while logged out redirects to `/login`
- [ ] `DEMO_MODE = True` shows 4 quick-login buttons; `False` hides them and normal login still works
- [ ] PINs are hashed in the database; grepping the DB finds no plain PIN

**Package B**
- [ ] A friend added by phone appears for that user only
- [ ] Lending saves straight away and appears as a card
- [ ] A borrow request changes **no** balance until the lender accepts
- [ ] Declining and cancelling both work and leave no loan behind
- [ ] Amount 0, amount above 50000, a past due date, and lending to yourself are all rejected with a clear message and nothing saved
- [ ] 500 lent, 200 repaid, lender confirms, card shows 300 left and status `partly_paid`
- [ ] The borrower cannot confirm their own repayment; the lender cannot record one

**Package C**
- [ ] `cash_left`, `safe_to_repay` and `safe_to_spend_or_lend` match a hand calculation on the demo data
- [ ] Adding and deleting an expense changes the month total immediately
- [ ] Only the current month counts towards the total
- [ ] `can_i_repay()` returns a plain-language reason in both the safe and the not-recommended case
- [ ] Every figure on screen carries the word "estimate"
- [ ] Savings never change `cash_left`

**Package D**
- [ ] Home shows all 9 numbers from `summary()`, and they match the Spend and Loans screens
- [ ] History lists every repayment with date, amount and confirmed or pending
- [ ] (P1) A parent sees nothing until the child accepts with their PIN
- [ ] (P1) After revoking, the parent's view is blocked immediately
- [ ] (P1) A parent cannot open `/family/child/<id>` for a child they are not linked to
- [ ] (P1) The child's banner "Linked to [parent]" is visible
- [ ] (P1) Every bank link opens a new tab with `rel="noopener"`, and the notice is on the page

---

## 8. Git rules

1. One branch per person: `megha-auth`, `b-loans`, `c-money`, `d-dashboard`.
2. **Pull before you start, every single time:** Source Control → `...` → Pull.
3. Commit small and often. Message format: `A: add login route`.
4. Push and open a pull request **at least once an hour**. Do not sit on 3 hours of work.
5. **Never push code that crashes.** Run `python app.py` and open the page before you push.
6. Never commit `finnovators.db` — `.gitignore` already blocks `*.db`.
7. Conflicts are almost always two people editing one file. Check this contract: one of you did not own it.


---

## 9. Extensions: bill splitting, family allowance, loan notes

Added alongside the frozen contract above. No existing table, column, route, or function was renamed or altered.

### New tables

```sql
CREATE TABLE splits (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  payer_id     INTEGER NOT NULL REFERENCES users(id),
  description  TEXT    NOT NULL,
  total_amount REAL    NOT NULL,
  split_type   TEXT    NOT NULL DEFAULT 'equal',   -- 'equal' or 'custom'
  due_date     TEXT    NOT NULL,
  created_at   TEXT    NOT NULL
);

CREATE TABLE split_shares (
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  split_id INTEGER NOT NULL REFERENCES splits(id),
  user_id  INTEGER NOT NULL REFERENCES users(id),
  amount   REAL    NOT NULL,
  loan_id  INTEGER REFERENCES loans(id)
);

CREATE TABLE allowances (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  giver_id     INTEGER NOT NULL REFERENCES users(id),
  receiver_id  INTEGER NOT NULL REFERENCES users(id),
  amount       REAL    NOT NULL,
  day_of_month INTEGER NOT NULL,                   -- 1 to 28
  label        TEXT    NOT NULL,
  active       INTEGER NOT NULL DEFAULT 1,
  created_at   TEXT    NOT NULL
);

CREATE TABLE loan_notes (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  loan_id    INTEGER NOT NULL REFERENCES loans(id),
  user_id    INTEGER NOT NULL REFERENCES users(id),
  body       TEXT    NOT NULL,
  created_at TEXT    NOT NULL
);
```

### New routes

#### `splits.py` (blueprint `splits`)
| Method | Path | Function |
|---|---|---|
| GET | `/splits` | `splits_list` |
| GET, POST | `/splits/new` | `split_new` |
| GET | `/splits/<int:split_id>` | `split_detail` |

#### `family.py` (blueprint `family`)
| Method | Path | Function |
|---|---|---|
| GET, POST | `/family/allowance/new` | `allowance_new` |
| POST | `/family/allowance/<int:a_id>/stop` | `allowance_stop` |
| POST | `/family/allowance/<int:a_id>/mark-sent` | `allowance_mark_sent` |

#### `loans.py` (blueprint `loans`)
| Method | Path | Function |
|---|---|---|
| POST | `/loans/<int:loan_id>/note` | `loan_note_add` |
