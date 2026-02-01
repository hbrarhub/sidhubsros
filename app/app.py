from __future__ import annotations

import os
import sqlite3
import datetime as dt
import secrets
import hashlib
from functools import wraps
from io import BytesIO

from flask import Flask, render_template, redirect, url_for, request, flash, send_file, abort, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from .models import db, User, Invoice, InvoiceItem, Role, AppSetting, PasswordResetToken
from .security import hash_password, verify_password
from .mailer import send_email
from .pdf_renderer import build_invoice_pdf_bytes


APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def create_app() -> Flask:
    app = Flask(__name__)

    # ---------- CONFIG ----------
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-change-me")

    os.makedirs(os.path.join(APP_DIR, "instance"), exist_ok=True)
    db_path = os.path.join(APP_DIR, "instance", "app.sqlite")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", f"sqlite:///{db_path}")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    secure_cookie = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=secure_cookie,
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_SECURE=secure_cookie,
        WTF_CSRF_TIME_LIMIT=3600,
        WTF_CSRF_HEADERS=["X-CSRFToken", "X-CSRF-Token"],
    )

    db.init_app(app)
    CSRFProtect(app)
    limiter = Limiter(get_remote_address, app=app, default_limits=[])

    login_manager = LoginManager(app)
    login_manager.login_view = "login"

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # ---------- SQLITE PRAGMAS ----------
    def enable_sqlite_wal():
        con = sqlite3.connect(db_path)
        try:
            con.execute("PRAGMA journal_mode=WAL;")
            con.execute("PRAGMA synchronous=NORMAL;")
            con.execute("PRAGMA foreign_keys=ON;")
            con.commit()
        finally:
            con.close()

    # ---------- SETTINGS ----------
    def get_setting(key: str, default: str = "") -> str:
        s = AppSetting.query.filter_by(key=key).first()
        return s.value if s else default

    def set_setting(key: str, value: str):
        s = AppSetting.query.filter_by(key=key).first()
        if not s:
            db.session.add(AppSetting(key=key, value=value))
        else:
            s.value = value

    # ---------- COMMERCIAL SETUP CHECK ----------
    def has_any_users() -> bool:
        return db.session.query(db.exists().where(User.id != None)).scalar()  # noqa: E711

    # ---------- CLI init-db (NO SEEDED USERS) ----------
    @app.cli.command("init-db")
    def init_db():
        enable_sqlite_wal()
        with app.app_context():
            db.create_all()
            # default invoice fixed settings
            if not AppSetting.query.filter_by(key="fixed_address").first():
                set_setting("fixed_address", "RAMANDI ROAD, BHAMMA KALAN (MANSA)")
            if not AppSetting.query.filter_by(key="fixed_gstin").first():
                set_setting("fixed_gstin", "UDYAM-PB-13-0028088")
            if not AppSetting.query.filter_by(key="fixed_to_name").first():
                set_setting("fixed_to_name", "Sidhu Brothers")
            if not AppSetting.query.filter_by(key="fixed_hsn").first():
                set_setting("fixed_hsn", "")
            if not AppSetting.query.filter_by(key="fixed_pan").first():
                set_setting("fixed_pan", "")
            db.session.commit()
        print("DB initialized. Visit /setup to create the first Owner account.")

    # ---------- ROLE GUARD ----------
    def require_role(*roles):
        def deco(fn):
            @wraps(fn)
            def wrapper(*a, **k):
                if not current_user.is_authenticated:
                    return redirect(url_for("login"))
                if current_user.role not in roles:
                    abort(403)
                return fn(*a, **k)
            return wrapper
        return deco

    # =========================
    # ROUTES
    # =========================

    @app.get("/")
    def home():
        if not has_any_users():
            return redirect(url_for("setup_get"))
        return redirect(url_for("invoices_list"))

    # ---------- SETUP (first owner only) ----------
    @app.get("/setup")
    def setup_get():
        if has_any_users():
            abort(404)
        return render_template("setup.html")

    @app.post("/setup")
    @limiter.limit("5 per minute")
    def setup_post():
        if has_any_users():
            abort(404)

        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        password2 = request.form.get("password2") or ""

        if not email or "@" not in email:
            flash("Enter a valid email.", "error")
            return redirect(url_for("setup_get"))
        if len(password) < 10:
            flash("Password must be at least 10 characters.", "error")
            return redirect(url_for("setup_get"))
        if password != password2:
            flash("Passwords do not match.", "error")
            return redirect(url_for("setup_get"))

        u = User(email=email, password_hash=hash_password(password), role=Role.OWNER.value, is_active=True)
        db.session.add(u)
        db.session.commit()

        flash("Owner account created. Please log in.", "success")
        return redirect(url_for("login"))

    # ---------- AUTH ----------
    @app.get("/login")
    def login():
        if not has_any_users():
            return redirect(url_for("setup_get"))
        if current_user.is_authenticated:
            return redirect(url_for("invoices_list"))
        return render_template("login.html")

    @app.post("/login")
    @limiter.limit("5 per minute")
    @limiter.limit("10 per hour", key_func=lambda: (request.form.get("email") or "").strip().lower())
    def login_post():
        if not has_any_users():
            return redirect(url_for("setup_get"))

        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        user = User.query.filter_by(email=email).first()

        if not user or not user.is_active or not verify_password(user.password_hash, password):
            flash("Invalid credentials", "error")
            return redirect(url_for("login"))

        login_user(user)
        return redirect(url_for("invoices_list"))

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("login"))

    # ---------- CHANGE PASSWORD ----------
    @app.get("/account/password")
    @login_required
    def change_password_get():
        return render_template("change_password.html")

    @app.post("/account/password")
    @login_required
    @limiter.limit("5 per minute")
    def change_password_post():
        current_pw = request.form.get("current") or ""
        pw1 = request.form.get("password") or ""
        pw2 = request.form.get("password2") or ""

        if not verify_password(current_user.password_hash, current_pw):
            flash("Current password is incorrect.", "error")
            return redirect(url_for("change_password_get"))
        if len(pw1) < 10:
            flash("New password must be at least 10 characters.", "error")
            return redirect(url_for("change_password_get"))
        if pw1 != pw2:
            flash("Passwords do not match.", "error")
            return redirect(url_for("change_password_get"))

        current_user.password_hash = hash_password(pw1)
        db.session.commit()
        flash("Password updated.", "success")
        return redirect(url_for("invoices_list"))

    # ---------- FORGOT / RESET ----------
    @app.get("/forgot-password")
    def forgot_password():
        if not has_any_users():
            return redirect(url_for("setup_get"))
        return render_template("forgot_password.html")

    @app.post("/forgot-password")
    @limiter.limit("5 per minute")
    def forgot_password_post():
        email = (request.form.get("email") or "").strip().lower()

        flash("If your email exists, you’ll receive a reset link.", "success")

        user = User.query.filter_by(email=email).first()
        if not user or not user.is_active:
            return redirect(url_for("forgot_password"))

        token_plain = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token_plain.encode("utf-8")).hexdigest()

        PasswordResetToken.query.filter_by(user_id=user.id, used_at=None).delete()

        t = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=dt.datetime.utcnow() + dt.timedelta(minutes=30),
        )
        db.session.add(t)
        db.session.commit()

        reset_link = url_for("reset_password", token=token_plain, _external=True)
        body = (
            "Sidhu Brothers Password Reset\n\n"
            "Use this link to reset your password (valid for 30 minutes):\n"
            f"{reset_link}\n\n"
            "If you did not request this, ignore this email.\n"
        )

        try:
            send_email(user.email, "Password reset link", body)
        except RuntimeError as e:
            flash(str(e), "error")

        return redirect(url_for("forgot_password"))

    @app.get("/reset-password/<token>")
    def reset_password(token: str):
        return render_template("reset_password.html", token=token)

    @app.post("/reset-password/<token>")
    @limiter.limit("5 per minute")
    def reset_password_post(token: str):
        pw1 = request.form.get("password") or ""
        pw2 = request.form.get("password2") or ""

        if len(pw1) < 10:
            flash("Password must be at least 10 characters.", "error")
            return redirect(url_for("reset_password", token=token))
        if pw1 != pw2:
            flash("Passwords do not match.", "error")
            return redirect(url_for("reset_password", token=token))

        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        t = PasswordResetToken.query.filter_by(token_hash=token_hash, used_at=None).first()

        if (not t) or (t.expires_at < dt.datetime.utcnow()):
            flash("Reset link is invalid or expired.", "error")
            return redirect(url_for("login"))

        user = User.query.get(t.user_id)
        if not user or not user.is_active:
            flash("Reset link is invalid or expired.", "error")
            return redirect(url_for("login"))

        user.password_hash = hash_password(pw1)
        t.used_at = dt.datetime.utcnow()
        db.session.commit()

        flash("Password updated. Please log in.", "success")
        return redirect(url_for("login"))

    # ---------- USERS (OWNER) ----------
    @app.get("/users")
    @login_required
    @require_role(Role.OWNER.value)
    def users_list():
        users = User.query.order_by(User.created_at.desc()).all()
        return render_template("users_list.html", users=users)

    @app.get("/users/new")
    @login_required
    @require_role(Role.OWNER.value)
    def users_new():
        return render_template("users_new.html")

    @app.post("/users/new")
    @login_required
    @require_role(Role.OWNER.value)
    @limiter.limit("10 per minute")
    def users_new_post():
        email = (request.form.get("email") or "").strip().lower()
        role = (request.form.get("role") or "").strip()
        pw1 = request.form.get("password") or ""
        pw2 = request.form.get("password2") or ""

        if role not in (Role.OWNER.value, Role.ACCOUNTANT.value):
            flash("Invalid role.", "error")
            return redirect(url_for("users_new"))
        if not email or "@" not in email:
            flash("Enter a valid email.", "error")
            return redirect(url_for("users_new"))
        if User.query.filter_by(email=email).first():
            flash("Email already exists.", "error")
            return redirect(url_for("users_new"))
        if len(pw1) < 10:
            flash("Password must be at least 10 characters.", "error")
            return redirect(url_for("users_new"))
        if pw1 != pw2:
            flash("Passwords do not match.", "error")
            return redirect(url_for("users_new"))

        db.session.add(User(email=email, password_hash=hash_password(pw1), role=role, is_active=True))
        db.session.commit()
        flash("User created.", "success")
        return redirect(url_for("users_list"))

    @app.post("/users/<int:user_id>/toggle")
    @login_required
    @require_role(Role.OWNER.value)
    def users_toggle(user_id: int):
        u = User.query.get_or_404(user_id)
        if u.id == current_user.id:
            flash("You cannot disable your own account.", "error")
            return redirect(url_for("users_list"))
        u.is_active = not u.is_active
        db.session.commit()
        flash("User updated.", "success")
        return redirect(url_for("users_list"))

    # ---------- SETTINGS API (Owner only) ----------
    @app.get("/api/settings")
    @login_required
    @require_role(Role.OWNER.value)
    def api_get_settings():
        return jsonify(
            {
                "fixed_address": get_setting("fixed_address", ""),
                "fixed_gstin": get_setting("fixed_gstin", ""),
                "fixed_to_name": get_setting("fixed_to_name", "Sidhu Brothers"),
                "fixed_hsn": get_setting("fixed_hsn", ""),
                "fixed_pan": get_setting("fixed_pan", ""),
            }
        )

    @app.post("/api/settings")
    @login_required
    @require_role(Role.OWNER.value)
    def api_save_settings():
        data = request.get_json(force=True, silent=True) or {}
        set_setting("fixed_address", (data.get("fixed_address") or "").strip())
        set_setting("fixed_gstin", (data.get("fixed_gstin") or "").strip())
        set_setting("fixed_to_name", (data.get("fixed_to_name") or "").strip() or "Sidhu Brothers")
        set_setting("fixed_hsn", (data.get("fixed_hsn") or "").strip())
        set_setting("fixed_pan", (data.get("fixed_pan") or "").strip())
        db.session.commit()
        return jsonify({"ok": True})

    # ---------- INVOICES ----------
    @app.get("/invoices")
    @login_required
    def invoices_list():
        invoices = Invoice.query.order_by(Invoice.created_at.desc()).limit(300).all()

        # Totals for list view
        rows = (
            db.session.query(
                InvoiceItem.invoice_id,
                db.func.coalesce(db.func.sum(InvoiceItem.qty_qtl), 0.0),
            )
            .group_by(InvoiceItem.invoice_id)
            .all()
        )
        qty_totals = {invoice_id: float(total_qty or 0.0) for invoice_id, total_qty in rows}

        return render_template("invoices_list.html", invoices=invoices, qty_totals=qty_totals)

    @app.get("/invoices/new")
    @login_required
    @require_role(Role.OWNER.value)
    def invoice_new():
        return render_template("invoice_new.html")

    @app.post("/invoices/new")
    @login_required
    @require_role(Role.OWNER.value)
    def invoice_new_post():
        data = request.get_json(force=True, silent=True) or {}
        meta = data.get("meta") or {}
        items = data.get("items") or []

        inv = Invoice(
            bill_no="",
            account_no=(meta.get("account_no") or "").strip(),
            invoice_date=(meta.get("invoice_date") or "").strip(),
            customer_name=(meta.get("customer_name") or "").strip().upper(),
            customer_email=(meta.get("customer_email") or "").strip(),
            pan_no=(meta.get("pan_no") or "").strip().upper(),
            customer_address=get_setting("fixed_address", "RAMANDI ROAD, BHAMMA KALAN (MANSA)").upper(),
            customer_gstin=get_setting("fixed_gstin", "UDYAM-PB-13-0028088").upper(),
            hsn_code=get_setting("fixed_hsn", "").upper(),
            to_name=get_setting("fixed_to_name", "Sidhu Brothers").upper(),
            total_amount=0.0,
        )
        db.session.add(inv)
        db.session.flush()
        inv.bill_no = f"SB-{inv.id:05d}"

        total = 0.0
        for idx, it in enumerate(items, start=1):
            p = (it.get("particulars") or "").strip() or "-"
            qty = float(it.get("qty_qtl") or 0)
            rate = float(it.get("rate") or 0)
            amt = float(it.get("amount") or round(qty * rate, 2))
            amt = round(amt, 2)
            total += amt
            db.session.add(InvoiceItem(invoice_id=inv.id, s_no=idx, particulars=p, qty_qtl=qty, rate=rate, amount=amt))

        inv.total_amount = round(total, 2)
        db.session.commit()

        return jsonify({"redirect": url_for("invoice_view", invoice_id=inv.id)})

    @app.get("/invoices/<int:invoice_id>")
    @login_required
    def invoice_view(invoice_id: int):
        inv = Invoice.query.get_or_404(invoice_id)
        items = InvoiceItem.query.filter_by(invoice_id=inv.id).order_by(InvoiceItem.s_no.asc()).all()
        return render_template("invoice_view.html", inv=inv, items=items)

    @app.get("/invoices/<int:invoice_id>/pdf")
    @login_required
    def invoice_pdf(invoice_id: int):
        inv = Invoice.query.get_or_404(invoice_id)
        pdf_bytes = build_invoice_pdf_bytes(inv)
        return send_file(BytesIO(pdf_bytes), mimetype="application/pdf", as_attachment=True, download_name=f"invoice_{inv.bill_no}.pdf")

    @app.post("/invoices/<int:invoice_id>/delete")
    @login_required
    @require_role(Role.OWNER.value)
    def invoice_delete(invoice_id: int):
        inv = Invoice.query.get_or_404(invoice_id)
        InvoiceItem.query.filter_by(invoice_id=inv.id).delete()
        db.session.delete(inv)
        db.session.commit()
        flash("Invoice deleted.", "success")
        return redirect(url_for("invoices_list"))

    return app


app = create_app()
