# Package A  |  owner: <name>
# Blueprint: auth. Feature F1.
#
# Routes      /signup  /otp  /otp/verify  /login  /logout  /demo-login/<int:user_id>
# Shared      login_required(view)      decorator used by EVERY other package
#             current_user() -> dict | None
#             current_user_id() -> int | None
#
# PIN hashing with werkzeug.security. 5 failures -> locked_until = now + 5 minutes.
# Never log or print a PIN.
