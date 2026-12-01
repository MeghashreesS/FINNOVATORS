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
  to_user_id   INTEGER NOT NULL REFERENCES users(id),
  amount       REAL    NOT NULL,
  created_at   TEXT    NOT NULL
);

CREATE INDEX idx_loans_lender_id ON loans(lender_id);
CREATE INDEX idx_loans_borrower_id ON loans(borrower_id);
CREATE INDEX idx_expenses_user_id ON expenses(user_id);
