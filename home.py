# Package D  |  owner: <name>
# Blueprint: home. Features F7 and F12.
#
# GET  /          home      renders all 9 numbers from finance.summary(user_id)
# GET  /history   history   every repayment: date, amount, confirmed or pending
#
# Until Package C pushes finance.py, build the page against a hard-coded dict
# with the same 9 keys, then swap in the real call.
