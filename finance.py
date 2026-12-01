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
