# Package A  |  owner: <name>
# Database helpers. Every other package calls these and nothing else.
#
#   get_db()  -> sqlite3.Connection      row_factory = sqlite3.Row
#   query(sql, args=(), one=False)       -> list[Row], or Row/None when one=True
#   execute(sql, args=()) -> int         commits, returns lastrowid
#   init_db() -> None                    runs schema.sql then seed.py if the DB is missing
#
# PUSH THIS IN THE FIRST 45 MINUTES. Packages B, C and D are blocked without it.
