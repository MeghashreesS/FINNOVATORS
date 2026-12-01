# Package B  |  owner: <name>
# Blueprint: loans. Features F3 and F4. The heaviest file in the project.
#
# GET        /loans                            loans_list
# GET, POST  /loans/lend                       lend      (saves immediately)
# GET, POST  /loans/borrow                     borrow    (creates a loan_request)
# POST       /requests/<int:req_id>/accept     request_accept   <- loan is created HERE
# POST       /requests/<int:req_id>/decline    request_decline
# POST       /requests/<int:req_id>/cancel     request_cancel
# POST       /loans/<int:loan_id>/repay        repay_record     (confirmed = 0)
# POST       /repayments/<int:rep_id>/confirm  repay_confirm    <- balance changes HERE
#
# Validate on the server: 0 < amount <= 50000, due_date not in the past,
# not yourself, friend must exist. Reject with a message and save nothing.
# Only the borrower may record a repayment. Only the lender may confirm one.
# Status moves active -> partly_paid -> paid.
