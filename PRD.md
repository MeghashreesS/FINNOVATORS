# Finnovators: Product Requirements Document (PRD)

**Event:** Next Gen Buildathon, Chapter 2 (VVCE) | **Team ID:** 26NGB20136 | **Domain:** 04 FinTech
**Build type:** Software, mobile-first web application
**Document status:** planning only. No application code exists yet. All code is written during the hackathon.

---

## 1. One-line summary

A mobile-first web app where friends lend, borrow and repay money with confirmation, and where the app tells each person how much they can safely spend, lend or repay. It also links parents to their children's accounts (with consent) and points users to their bank when friends cannot help.

## 2. Problem

Students and young professionals lend to and borrow from friends to get through the month. Loans, partial repayments, due dates and the cash actually left are tracked in memory or by hand. UPI apps (Google Pay, PhonePe) move money and show credits and debits. Expense-sharing apps split bills. **No single app combines individual loan tracking, personal finance and repayment affordability estimates.**

## 3. Users

| User | Needs |
|---|---|
| **Primary:** student or young professional | Record loans with friends, see what is owed, know what is safe to spend, lend or repay |
| **Secondary:** parent or guardian | See a child's money situation (read-only, with the child's consent) |
| **Judges** | A reliable demo of the core flow plus a clear explanation |

## 4. Goals and non-goals

**Goals**
1. Core flow works end to end by **Checkpoint 2**: sign up, log in with PIN, add a friend, lend or borrow, repay partly, confirm, see the updated balance, check affordability.
2. Standout features (family link, bank loan helper, money calendar, instalments) working by **Checkpoint 3**.
3. A calm, reliable 5-minute demo.

**Non-goals (do not build)**
- Real money movement, real UPI, real bank integration or real bank login
- Real SMS OTP (it costs money; phone verification is simulated)
- Native Android or iOS apps
- Collecting bank passwords or any bank credentials
- Regulated financial advice. The app only gives labelled estimates.

## 5. Product principles

1. **Estimates are labelled.** The app recommends, the user decides.
2. **Trust built in.** A repayment counts as paid only after the lender confirms it.
3. **Consent for sharing.** Nobody sees anyone else's data unless that person agreed.
4. **Demo money is labelled.** Any simulated payment says "Demo, no real money moves".
5. **Every route checks who is asking.** A user can only reach their own data, plus what others have explicitly shared.

## 6. Features by priority

### P0: Core (must work by Checkpoint 2, target about 4 hours)

**F1. Accounts and PIN login**
- Sign up with name, 10-digit phone number (unique) and a 4-digit PIN entered twice.
- The PIN is stored hashed, never as plain text.
- Log in with phone number and PIN. After 5 wrong attempts the account locks for 5 minutes.
- Phone verification is simulated: after sign up a demo OTP is shown on screen. This is clearly labelled "Demo OTP". It can be skipped if time is short.
- Logged-in sessions; log out button.
- A **Demo mode** shows 4 pre-made accounts on the login screen as quick-login buttons. It is controlled by one setting (`DEMO_MODE`) so it can be switched off. Real sign up and login always work as well.
- *Acceptance:* a new user can sign up, log out and log back in with their PIN. Five wrong PINs lock the account. No page except login and sign up opens without a session.

**F2. Friends and contacts**
- Add a friend by phone number. If the number belongs to a registered user, they become friends. (Prototype simplification: no approval step.)
- A **Contacts** screen lists simulated "phone contacts" (seeded data). Tapping a contact who is registered adds them as a friend. Tapping one who is not shows "Invite".
- *Acceptance:* a user's friend list shows only people they added. Lending and borrowing are only possible with friends.

**F3. Lend and borrow**
- **Lend:** the lender records money already given. It is saved immediately.
- **Borrow:** the borrower sends a request with amount and due date. The friend sees it and can **accept or decline**. The loan exists only after acceptance. The borrower can cancel a pending request.
- Validation: amount above 0 and at most ₹50,000 per loan; due date not in the past; cannot lend to or borrow from yourself; friend must exist.
- Warnings (still saved): the amount is larger than the user's estimated safe-to-lend amount (lending) or may be hard to repay (borrowing).
- Each loan stores amount, date and time, both people and status.
- *Acceptance:* a borrow request does not change anyone's balance until accepted. Invalid input shows a clear message and saves nothing.

**F4. Repayment with confirmation**
- The borrower records a repayment of at most the amount left (minus any pending repayment).
- The lender sees "repayment waiting" and confirms it. Only then does the balance change.
- Statuses: active, partly paid, paid. Example: ₹200 repaid on ₹500 shows ₹300 left.
- *Acceptance:* the balance changes only after confirmation. Only the lender can confirm. Only the borrower can repay.

**F5. Income, expenses and profile**
- The user sets monthly income, savings and an emergency reserve.
- Add and delete expenses with amount, category, date and an "essential" flag.
- Monthly total, based on the current month only.
- *Acceptance:* the month total changes when an expense is added or deleted.

**F6. Affordability engine** (plain rules, no machine learning)
- `budget_headroom = monthly_income - this_month_expenses - emergency_reserve`
- `cash_left = max(0, min(balance - emergency_reserve, budget_headroom))` (safe cash left can never exceed money actually held)
- `safe_to_repay = min(amount_owed, max(0, cash_left))`
- `safe_to_spend_or_lend = max(0, cash_left - amount_owed)`
- Savings are shown as extra information and are not counted in cash_left.
- A "Can I repay ₹X?" check returns safe or not recommended with a plain-language reason.
- Every result is labelled "estimate".
- *Acceptance:* the numbers match a hand calculation on the demo data.

**F7. Home dashboard**
- Shows cash left, income, spent, reserve, you owe, owed to you, safe to repay, safe to spend or lend, and quick actions.

### P1: Standout features (Phase 3, build in this order)

**F8. Family link (parent view)**
- A parent sends a link request to a child's phone number. The child **accepts it with their PIN**. Nothing is shared before that.
- Once active, the parent sees a **read-only** view of the child: this month's spending total, total owed and lent, the loan list, and overdue alerts. The parent cannot edit, repay or lend for the child.
- The child sees a visible banner "Linked to [parent name]" and can **revoke the link at any time**.
- *Acceptance:* a parent cannot open a child's data until the link is accepted. After revoking, access stops immediately. A parent cannot see any user they are not linked to.

**F9. Bank loan helper** (a redirect page, no integration)
- A "Need a bank loan?" page with cards for major banks. Each card opens the bank's **official** website in a new tab so the user can log in and apply there.
- Shown prominently when a borrow request is declined, when the user's safe-to-spend is zero, and always available from the menu.
- Required notice: "You are leaving Finnovators. We do not share your data with banks and never ask for your bank password. Eligibility and rates are decided by the bank."
- Use only official bank websites. The team verifies each link from the bank's own site at build time.
- Short tips: students may need a co-applicant; compare costs before applying.
- *Acceptance:* every link opens in a new tab with `rel="noopener"`. The notice is visible. No bank credentials are ever requested or stored.

**F10. Money calendar**
- Month view of loan deadlines, colour coded: you pay, you receive, overdue.
- Projected cash per day (starting from cash_left, applying loan deadlines in date order). Overdue items count from today.
- Danger days where projected cash drops below zero (below the reserve), with a warning message.

**F11. Instalment proposals**
- When a loan cannot be repaid safely in one go, the borrower proposes "pay ₹X now, the rest by [date]". The lender accepts or declines. Accepting moves the due date.

**F12. Repayment history**
- A list of every repayment with date, amount and confirmed or pending status.

**F13. Simulated Pay**
- A "Pay" option in a friend's screen that records a transfer between two demo balances. Labelled "Demo, no real money moves".

### P2: Stretch (only if everything above is solid)

Contact import (Chrome Contact Picker on Android, or CSV or vCard upload; browser support is limited), friend trust score and lending limit, calendar export (.ics), polite reminder message generator, EMI calculator on the bank loan page, expense forecasting with Pandas, hosting online.

## 7. Suggested data model (CONTRACT.md is the final source of truth)

| Table | Main columns |
|---|---|
| `users` | id, name, phone (unique), pin_hash, failed_attempts, locked_until, monthly_income, savings, emergency_reserve, created_at |
| `friends` | id, user_id, friend_id, created_at |
| `loans` | id, lender_id, borrower_id, amount, amount_repaid, due_date, status, created_at |
| `loan_requests` | id, lender_id, borrower_id, amount, due_date, status (pending, accepted, declined, cancelled), created_at |
| `repayments` | id, loan_id, amount, date, confirmed |
| `expenses` | id, user_id, amount, category, date, is_essential |
| `instalment_plans` | id, loan_id, amount_now, rest_due_date, status, created_at |
| `family_links` | id, parent_id, child_id, status (pending, active, revoked), created_at |
| `transactions` (P1, simulated) | id, from_user_id, to_user_id, amount, created_at |

Rules: money amounts are stored as numbers rounded to 2 decimals; dates as `YYYY-MM-DD`; status values are lowercase and exactly as listed.

## 8. Screens and navigation

Mobile-first, shown as a phone-style column, with a bottom tab bar: **Home, Loans, Calendar, Spend, Plan**. Other screens open from Home quick actions or the top bar.

| Screen | Priority |
|---|---|
| Sign up / Log in (PIN) | P0 |
| Home dashboard | P0 |
| Friends and Contacts | P0 |
| Loans (cards with progress bar, requests, repay and confirm) | P0 |
| Spend (profile, expenses) | P0 |
| Repay? (affordability check) | P0 |
| Family (link requests, parent view of a child) | P1 |
| Bank loans helper | P1 |
| Calendar | P1 |
| Plan (best day to repay, instalments) | P1 |
| History | P1 |

**Design direction:** deep teal (#0d9488 family) with a warm amber accent, rounded cards, a big "safe cash left" hero card on Home. It must look like a modern payments app but must not copy PhonePe or Google Pay.

## 9. Key flows

1. **Sign up and log in.** Sign up, demo OTP, set PIN, land on Home.
2. **Lend.** Loans, pick friend, enter amount and due date, saved, appears as a card.
3. **Borrow.** Borrower sends a request, friend accepts or declines, loan appears only if accepted. If declined, the borrower sees the Bank loan helper.
4. **Repay.** Borrower enters amount, lender confirms, balance and status update.
5. **Check affordability.** Repay? screen, enter amount, see safe or not recommended with a reason.
6. **Link a parent.** Parent requests, child accepts with PIN, parent sees the read-only view, child can revoke.

## 10. Technical constraints

- Frontend: HTML, CSS, JavaScript, Bootstrap. Backend: Python and Flask. Database: SQLite. Only these.
- No React, no extra services, no paid APIs. The app must run with `python app.py`.
- Flask `session` for login. PIN hashing with `werkzeug.security`.
- Pages are server-rendered Jinja templates. Shared layout in `base.html`.
- The app must work with sample data on a fresh database (the database file is created and seeded on first run).

## 11. Security, privacy and safety

- Hash PINs. Lock accounts after 5 failed attempts. Never log PINs.
- Every route checks that a session exists and that the user may access the requested record. Parents see only active, accepted links and only read-only data.
- Validate every input on the server (type, range, ownership). Do not trust the form.
- Keep the Flask secret key out of the repository for any real deployment (read it from an environment variable; a fixed value is acceptable only for the demo).
- Do not request or store bank credentials, card numbers or government IDs.
- Do not claim real money moves. All payments are simulated and labelled.
- Family link is consent-based and visible to the child. No hidden monitoring.

## 12. Event schedule and targets

| Time | Phase | Target |
|---|---|---|
| Day 1, 10:30 AM to 1:00 PM | Phase 1, design | Finalize this PRD, write `CONTRACT.md`, create the repo skeleton, split the work |
| 2:00 to 3:00 PM | Checkpoint 1 | Problem, solution, screen designs, feasibility, plan |
| 3:00 to 7:00 PM | Phase 2, implementation | All P0 features working together |
| 7:00 to 8:00 PM | Checkpoint 2 | Show the core flow running |
| 9:00 PM to 8:00 AM | Phase 3, final prototype | P1 features in order, polish, testing, rehearse the demo |
| Day 2, 9:00 to 10:30 AM | Checkpoint 3 | Final demo and explanation |

**Rule:** do not start P1 until P0 passes its acceptance checks. Merge everyone's work at least once an hour. Never push code that crashes.

## 13. Demo script (5 minutes)

1. Sign up a new user with a PIN, then log in (30 s).
2. Aarav lends Rahul ₹500. Rahul repays ₹200. Aarav confirms. The balance shows ₹300 (60 s).
3. Rahul checks "Can I repay the rest?" and sees the estimate and reason (30 s).
4. Rahul requests ₹4,000 from Priya. A warning appears; Priya declines; the Bank loan helper appears (45 s).
5. The calendar shows the danger day. Rahul proposes instalments; the lender accepts; the calendar updates (60 s).
6. Family link: a parent links to a child and sees the read-only view; the child revokes it (45 s).
7. Close: what is real, what is simulated, and what comes next (30 s).

## 14. Success measures

- Outstanding balances match hand-verified results on the demo data.
- All P0 flows complete without errors in a full run-through.
- Invalid input never crashes the app and never saves bad data.
- The demo runs end to end, twice in a row, on the presentation laptop.

## 15. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Parts do not fit together | `CONTRACT.md` with fixed table, column and route names; one owner per file |
| Too much scope for the time | Strict P0, P1, P2 order; stop adding features after the second hour of Phase 3 |
| Wrong or unsafe repayment records | Confirmation step; server-side checks |
| Privacy concerns about family link | Consent, read-only view, visible banner, easy revoke |
| Users mistake bank links for endorsement | Official sites only; clear notice; no data shared |
| Demo fails live | Demo accounts, seeded data, a rehearsed script, a recorded backup of the demo |
| Wi-Fi or tool outages | Keep a plain editor and the terminal workflow as a fallback |

## 16. Instructions for the AI agent (planning step only)

Read this PRD. **Do not write application code yet.** Produce `CONTRACT.md` containing:
1. The folder and file structure.
2. Every table and column name.
3. Every page address and its allowed methods.
4. Inputs and outputs of each shared function (for example the affordability engine).
5. Four work packages for four people, where **each file belongs to exactly one package**.
6. The build order and which packages can run in parallel.
7. A definition of done for each package, based on the acceptance criteria above.

Use only Flask, SQLite, Bootstrap and the standard library. The P0 core must be achievable in 4 hours by four people.
