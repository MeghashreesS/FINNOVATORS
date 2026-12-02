# Package A  |  owner: Megha
# Creates the Flask app and registers every blueprint. Keep this file thin.
#
#   app = Flask(__name__), load config.py, init_db()
#   register: auth, friends, loans, money, home
#   if __name__ == "__main__": app.run(debug=True)
#
# The whole project must start with:  python app.py

import time
from flask import Flask, flash, redirect, render_template_string, session, url_for
from auth import auth_bp, current_user, current_user_id
import db
from extras import extras_bp
from family import family_bp
from friends import friends_bp
from home import home_bp, pending_items
from loans import loans_bp
from money import money_bp
from profile import profile_bp
from splits import splits_bp
from wallet import format_money, wallet_bp


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_pyfile("config.py")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

    db.init_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(friends_bp)
    app.register_blueprint(loans_bp)
    app.register_blueprint(money_bp)
    app.register_blueprint(home_bp)
    app.register_blueprint(extras_bp)
    app.register_blueprint(family_bp)
    app.register_blueprint(splits_bp)
    app.register_blueprint(wallet_bp)
    app.register_blueprint(profile_bp)

    @app.context_processor
    def inject_pending_items():
        uid = current_user_id()
        visible = bool(session.get("amounts_visible", False))
        base_ctx = {
            "current_user": current_user,
            "money_visible": visible,
            "money": lambda v: format_money(v, visible),
        }
        if uid is None:
            return {**base_ctx, "pending_items": None}
        return {**base_ctx, "pending_items": pending_items(uid)}

    @app.errorhandler(413)
    def file_too_large(err):
        flash("Receipt image is too large (maximum 5 MB).", "error")
        return redirect(url_for("loans.loans_list"))

    @app.errorhandler(403)
    def forbidden(err):
        back = url_for("home.home") if session.get("user_id") else url_for("auth.login")
        return render_template_string(
            '{% extends "base.html" %}{% block title %}Access Denied{% endblock %}'
            '{% block content %}<div class="fin-card text-center py-4 mt-3">'
            '<h1 class="page-title">Access denied</h1>'
            '<p class="text-muted small">You do not have permission to view or change that item.</p>'
            '<a href="{{ back }}" class="btn btn-teal btn-sm">Go back</a>'
            '</div>{% endblock %}',
            back=back,
        ), 403

    @app.errorhandler(404)
    def not_found(err):
        back = url_for("home.home") if session.get("user_id") else url_for("auth.login")
        return render_template_string(
            '{% extends "base.html" %}{% block title %}Not Found{% endblock %}'
            '{% block content %}<div class="fin-card text-center py-4 mt-3">'
            '<h1 class="page-title">Not found</h1>'
            '<p class="text-muted small">That page or record does not exist.</p>'
            '<a href="{{ back }}" class="btn btn-teal btn-sm">Go back</a>'
            '</div>{% endblock %}',
            back=back,
        ), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
