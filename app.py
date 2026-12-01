# Package A  |  owner: <name>
# Creates the Flask app and registers every blueprint. Keep this file thin.
#
#   app = Flask(__name__), load config.py, init_db()
#   register: auth, friends, loans, money, home, extras, family
#   if __name__ == "__main__": app.run(debug=True)
#
# The whole project must start with:  python app.py
