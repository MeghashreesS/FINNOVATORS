# Package D  |  owner: <name>
# Blueprint: family. Feature F8. Phase 3. The most privacy-sensitive file here.
#
# GET   /family                        family
# POST  /family/request                family_request   (by the child's phone number)
# POST  /family/<int:link_id>/accept   family_accept    <- child re-enters their PIN
# POST  /family/<int:link_id>/revoke   family_revoke
# GET   /family/child/<int:child_id>   family_child     READ-ONLY view
#
# Nothing is shared before status = 'active'. On /family/child, check on the server
# that an active link exists between current_user_id() and child_id, or 403.
# The parent can never edit, repay or lend. Revoking blocks access immediately.
