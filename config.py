# Package A  |  owner: Megha
# Settings only. No logic.
#   DEMO_MODE      bool   - show the 4 quick-login buttons on /login
#   SECRET_KEY     str    - Flask session key (os.environ.get with a demo fallback)
#   DATABASE       str    - path to finnovators.db

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEMO_MODE = os.environ.get("DEMO_MODE", "true").lower() in ("1", "true", "yes")
SECRET_KEY = os.environ.get("SECRET_KEY", "finnovators-demo-secret-key-26ngb20136")
DATABASE = os.environ.get("DATABASE", os.path.join(BASE_DIR, "finnovators.db"))
