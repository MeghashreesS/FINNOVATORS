# Package B  |  owner: <name>
# Blueprint: friends. Feature F2.
#
# GET   /friends                     friends_list
# POST  /friends/add                 friend_add        (by phone number)
# GET   /contacts                    contacts          (seeded fake phone contacts)
# POST  /contacts/add/<int:user_id>  contact_add
#
# A friendship is TWO rows in `friends` (A->B and B->A), inserted together.
