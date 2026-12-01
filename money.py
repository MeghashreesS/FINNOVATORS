# Package C  |  owner: <name>
# Blueprint: money. Features F5 and F6.
#
# GET        /spend                                   spend
# POST       /spend/profile                           profile_save     (income, savings, reserve)
# POST       /spend/expense/add                       expense_add
# POST       /spend/expense/<int:expense_id>/delete   expense_delete
# GET, POST  /repay                                   repay_check      (calls can_i_repay)
#
# A user may only delete their own expenses. Check ownership on the server.
