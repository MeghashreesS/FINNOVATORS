-- Package A  |  owner: Megha
-- All 9 CREATE TABLE statements, copied exactly from CONTRACT.md section 2.
-- Tables: users, friends, loans, loan_requests, repayments,
--         expenses, instalment_plans, family_links, transactions
-- Do not rename a single column. Three other people are typing these names.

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
  to_user_id   INTEGER REFERENCES users(id),
  amount       REAL    NOT NULL,
  created_at   TEXT    NOT NULL
);

CREATE INDEX idx_loans_lender_id ON loans(lender_id);
CREATE INDEX idx_loans_borrower_id ON loans(borrower_id);
CREATE INDEX idx_expenses_user_id ON expenses(user_id);


CREATE TABLE splits (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  payer_id     INTEGER NOT NULL REFERENCES users(id),
  description  TEXT    NOT NULL,
  total_amount REAL    NOT NULL,
  split_type   TEXT    NOT NULL DEFAULT 'equal',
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
  day_of_month INTEGER NOT NULL,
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


ALTER TABLE transactions ADD COLUMN external_name  TEXT;
ALTER TABLE transactions ADD COLUMN external_phone TEXT;
ALTER TABLE transactions ADD COLUMN note           TEXT;
ALTER TABLE transactions ADD COLUMN direction      TEXT NOT NULL DEFAULT 'out';
ALTER TABLE transactions ADD COLUMN count_in_cash  INTEGER NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS allowance_reminders (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  giver_id     INTEGER NOT NULL REFERENCES users(id),
  person_name  TEXT    NOT NULL,
  person_phone TEXT    NOT NULL,
  amount       REAL    NOT NULL,
  day_of_month INTEGER NOT NULL,
  active       INTEGER NOT NULL DEFAULT 1,
  created_at   TEXT    NOT NULL
);

ALTER TABLE users ADD COLUMN balance REAL NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS contacts (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id),
  name    TEXT    NOT NULL,
  phone   TEXT    NOT NULL
);

ALTER TABLE repayments ADD COLUMN note         TEXT;
ALTER TABLE repayments ADD COLUMN receipt_file TEXT;

ALTER TABLE transactions ADD COLUMN receipt_file TEXT;
ALTER TABLE loans        ADD COLUMN receipt_file TEXT;
ALTER TABLE loans        ADD COLUMN note         TEXT;

ALTER TABLE repayments ADD COLUMN method TEXT DEFAULT 'app';
