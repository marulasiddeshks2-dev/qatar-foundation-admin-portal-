import os
import uuid
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, request, jsonify, session,
    redirect, url_for, render_template, flash
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------------------------------------------------------------------
# App & Config
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"sqlite:///{os.path.join(BASE_DIR, 'qatar_portal.db')}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# Session lifetime when "Remember Me" is checked
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=30)

db = SQLAlchemy(app)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class Admin(db.Model):
    __tablename__ = "admins"

    id       = db.Column(db.Integer, primary_key=True)
    name     = db.Column(db.String(120), nullable=False)
    email    = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    opportunities = db.relationship(
        "Opportunity", backref="admin", lazy=True, cascade="all, delete-orphan"
    )
    password_reset_tokens = db.relationship(
        "PasswordResetToken", backref="admin", lazy=True, cascade="all, delete-orphan"
    )

    def to_dict(self):
        return {"id": self.id, "name": self.name, "email": self.email}


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"

    id         = db.Column(db.Integer, primary_key=True)
    admin_id   = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    token      = db.Column(db.String(64), unique=True, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    used       = db.Column(db.Boolean, default=False)

    @property
    def is_expired(self):
        return datetime.utcnow() > self.expires_at


class Opportunity(db.Model):
    __tablename__ = "opportunities"

    id                  = db.Column(db.Integer, primary_key=True)
    admin_id            = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    name                = db.Column(db.String(200), nullable=False)
    duration            = db.Column(db.String(100), nullable=False)
    start_date          = db.Column(db.String(50),  nullable=False)
    description         = db.Column(db.Text,        nullable=False)
    skills              = db.Column(db.Text,        nullable=False)   # comma-separated
    category            = db.Column(db.String(50),  nullable=False)
    future_opportunities = db.Column(db.Text,       nullable=False)
    max_applicants      = db.Column(db.Integer,     nullable=True)    # optional
    created_at          = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at          = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    VALID_CATEGORIES = {
        "Technology", "Business", "Design", "Marketing", "Data Science", "Other"
    }

    def to_dict(self):
        return {
            "id":                   self.id,
            "name":                 self.name,
            "duration":             self.duration,
            "start_date":           self.start_date,
            "description":          self.description,
            "skills":               self.skills,
            "category":             self.category,
            "future_opportunities": self.future_opportunities,
            "max_applicants":       self.max_applicants,
            "created_at":           self.created_at.isoformat() if self.created_at else None,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def login_required(f):
    """Decorator that enforces a logged-in session."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if "admin_id" not in session:
            return jsonify({"error": "Unauthorized. Please log in."}), 401
        return f(*args, **kwargs)
    return decorated


def current_admin():
    return Admin.query.get(session["admin_id"])


def validate_email(email: str) -> bool:
    import re
    pattern = r"^[\w\.-]+@[\w\.-]+\.\w{2,}$"
    return bool(re.match(pattern, email))


def validate_opportunity_payload(data: dict) -> list[str]:
    """Return a list of validation error messages (empty = OK)."""
    errors = []
    required = ["name", "duration", "start_date", "description",
                "skills", "category", "future_opportunities"]
    for field in required:
        if not data.get(field, "").strip():
            errors.append(f"'{field}' is required.")
    if data.get("category") and data["category"] not in Opportunity.VALID_CATEGORIES:
        errors.append(
            f"Category must be one of: {', '.join(sorted(Opportunity.VALID_CATEGORIES))}."
        )
    if data.get("max_applicants"):
        try:
            val = int(data["max_applicants"])
            if val < 1:
                raise ValueError
        except (ValueError, TypeError):
            errors.append("max_applicants must be a positive integer.")
    return errors


# ---------------------------------------------------------------------------
# Page Routes (serve existing HTML UI)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    """Root — redirect to dashboard if logged in, else login page."""
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login_page"))


@app.route("/login")
def login_page():
    return render_template("login.html")


@app.route("/signup")
def signup_page():
    return render_template("signup.html")


@app.route("/forgot-password")
def forgot_password_page():
    return render_template("forgot_password.html")


@app.route("/reset-password")
def reset_password_page():
    token = request.args.get("token", "")
    return render_template("reset_password.html", token=token)


@app.route("/dashboard")
def dashboard():
    if "admin_id" not in session:
        return redirect(url_for("login_page"))
    return render_template("dashboard.html")


# ---------------------------------------------------------------------------
# Auth API  (US-1.1 / US-1.2 / US-1.3)
# ---------------------------------------------------------------------------

# US-1.1 — Admin Sign Up
@app.route("/api/auth/signup", methods=["POST"])
def api_signup():
    data = request.get_json(force=True) or {}
    name     = (data.get("name")             or "").strip()
    email    = (data.get("email")            or "").strip().lower()
    password = (data.get("password")         or "")
    confirm  = (data.get("confirm_password") or "")

    errors = []
    if not name:
        errors.append("Full name is required.")
    if not email or not validate_email(email):
        errors.append("A valid email address is required.")
    if len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    if password != confirm:
        errors.append("Password and confirm password do not match.")

    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    if Admin.query.filter_by(email=email).first():
        return jsonify({"success": False, "errors": ["An account with this email already exists."]}), 409

    admin = Admin(
        name=name,
        email=email,
        password=generate_password_hash(password),
    )
    db.session.add(admin)
    db.session.commit()

    return jsonify({"success": True, "message": "Account created. Please log in."}), 201


# US-1.2 — Admin Login
@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data        = request.get_json(force=True) or {}
    email       = (data.get("email")    or "").strip().lower()
    password    = (data.get("password") or "")
    remember_me = bool(data.get("remember_me", False))

    admin = Admin.query.filter_by(email=email).first()

    if not admin or not check_password_hash(admin.password, password):
        return jsonify({"success": False, "error": "Invalid email or password."}), 401

    # Set session
    session.permanent = remember_me
    session["admin_id"] = admin.id

    return jsonify({"success": True, "admin": admin.to_dict()}), 200


# Logout
@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True, "message": "Logged out successfully."}), 200


# US-1.3 — Forgot Password
@app.route("/api/auth/forgot-password", methods=["POST"])
def api_forgot_password():
    data  = request.get_json(force=True) or {}
    email = (data.get("email") or "").strip().lower()

    # Always show success to protect privacy
    generic_response = jsonify({
        "success": True,
        "message": "If this email is registered, a password reset link has been sent."
    })

    if not email or not validate_email(email):
        return generic_response, 200

    admin = Admin.query.filter_by(email=email).first()
    if admin:
        token_str  = secrets.token_urlsafe(32)
        expires_at = datetime.utcnow() + timedelta(hours=1)
        reset_token = PasswordResetToken(
            admin_id=admin.id,
            token=token_str,
            expires_at=expires_at,
        )
        db.session.add(reset_token)
        db.session.commit()

        # Log internally instead of sending email
        reset_url = url_for("reset_password_page", token=token_str, _external=True)
        app.logger.info(
            f"[PASSWORD RESET] Admin '{admin.email}' (id={admin.id}) — "
            f"Reset URL: {reset_url} — Expires: {expires_at.isoformat()}"
        )

    return generic_response, 200


# US-1.3 — Reset Password (consume token)
@app.route("/api/auth/reset-password", methods=["POST"])
def api_reset_password():
    data     = request.get_json(force=True) or {}
    token_str = (data.get("token")    or "").strip()
    password  = (data.get("password") or "")
    confirm   = (data.get("confirm_password") or "")

    if not token_str:
        return jsonify({"success": False, "error": "Reset token is missing."}), 400

    reset_token = PasswordResetToken.query.filter_by(token=token_str, used=False).first()
    if not reset_token:
        return jsonify({"success": False, "error": "Invalid or already-used reset link."}), 400
    if reset_token.is_expired:
        return jsonify({"success": False, "error": "This reset link has expired. Please request a new one."}), 400

    if len(password) < 8:
        return jsonify({"success": False, "error": "Password must be at least 8 characters."}), 400
    if password != confirm:
        return jsonify({"success": False, "error": "Passwords do not match."}), 400

    admin = reset_token.admin
    admin.password = generate_password_hash(password)
    reset_token.used = True
    db.session.commit()

    return jsonify({"success": True, "message": "Password reset successfully. Please log in."}), 200


# Session status check (useful for JS to verify auth state)
@app.route("/api/auth/me", methods=["GET"])
@login_required
def api_me():
    return jsonify({"success": True, "admin": current_admin().to_dict()}), 200


# ---------------------------------------------------------------------------
# Opportunity API  (US-2.1 – US-2.6)
# ---------------------------------------------------------------------------

# US-2.1 — View all opportunities for the logged-in admin
@app.route("/api/opportunities", methods=["GET"])
@login_required
def api_list_opportunities():
    admin = current_admin()
    opps  = Opportunity.query.filter_by(admin_id=admin.id)\
                             .order_by(Opportunity.created_at.desc())\
                             .all()
    return jsonify({"success": True, "opportunities": [o.to_dict() for o in opps]}), 200


# US-2.2 — Add a new opportunity
@app.route("/api/opportunities", methods=["POST"])
@login_required
def api_create_opportunity():
    data   = request.get_json(force=True) or {}
    errors = validate_opportunity_payload(data)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    admin = current_admin()
    opp   = Opportunity(
        admin_id            = admin.id,
        name                = data["name"].strip(),
        duration            = data["duration"].strip(),
        start_date          = data["start_date"].strip(),
        description         = data["description"].strip(),
        skills              = data["skills"].strip(),
        category            = data["category"].strip(),
        future_opportunities = data["future_opportunities"].strip(),
        max_applicants      = int(data["max_applicants"]) if data.get("max_applicants") else None,
    )
    db.session.add(opp)
    db.session.commit()

    return jsonify({"success": True, "opportunity": opp.to_dict()}), 201


# US-2.4 — View opportunity details
@app.route("/api/opportunities/<int:opp_id>", methods=["GET"])
@login_required
def api_get_opportunity(opp_id):
    admin = current_admin()
    opp   = Opportunity.query.filter_by(id=opp_id, admin_id=admin.id).first()
    if not opp:
        return jsonify({"success": False, "error": "Opportunity not found."}), 404
    return jsonify({"success": True, "opportunity": opp.to_dict()}), 200


# US-2.5 — Edit an opportunity
@app.route("/api/opportunities/<int:opp_id>", methods=["PUT"])
@login_required
def api_update_opportunity(opp_id):
    admin = current_admin()
    opp   = Opportunity.query.filter_by(id=opp_id, admin_id=admin.id).first()
    if not opp:
        return jsonify({"success": False, "error": "Opportunity not found."}), 404

    data   = request.get_json(force=True) or {}
    errors = validate_opportunity_payload(data)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    opp.name                 = data["name"].strip()
    opp.duration             = data["duration"].strip()
    opp.start_date           = data["start_date"].strip()
    opp.description          = data["description"].strip()
    opp.skills               = data["skills"].strip()
    opp.category             = data["category"].strip()
    opp.future_opportunities = data["future_opportunities"].strip()
    opp.max_applicants       = int(data["max_applicants"]) if data.get("max_applicants") else None
    opp.updated_at           = datetime.utcnow()

    db.session.commit()
    return jsonify({"success": True, "opportunity": opp.to_dict()}), 200


# US-2.6 — Delete an opportunity
@app.route("/api/opportunities/<int:opp_id>", methods=["DELETE"])
@login_required
def api_delete_opportunity(opp_id):
    admin = current_admin()
    opp   = Opportunity.query.filter_by(id=opp_id, admin_id=admin.id).first()
    if not opp:
        return jsonify({"success": False, "error": "Opportunity not found."}), 404

    db.session.delete(opp)
    db.session.commit()
    return jsonify({"success": True, "message": "Opportunity deleted."}), 200


# ---------------------------------------------------------------------------
# Bootstrap DB and run
# ---------------------------------------------------------------------------
with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
