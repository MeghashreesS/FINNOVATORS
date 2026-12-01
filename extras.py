# Package D  |  owner: <name>
# Blueprint: extras. Phase 3 only. Features F9, F10, F11, F13.
#
# GET   /banks                              banks              F9
# GET   /calendar                           calendar_view      F10
# GET   /plan                               plan               F11
# POST  /plan/instalment                    instalment_propose
# POST  /instalments/<int:plan_id>/accept   instalment_accept  <- moves the due date
# POST  /instalments/<int:plan_id>/decline  instalment_decline
# POST  /pay                                pay                F13, simulated only
#
# Bank links: official bank sites only, verified by hand at build time,
# target="_blank" rel="noopener", and the leaving-Finnovators notice on the page.
# Never request or store a bank credential.
