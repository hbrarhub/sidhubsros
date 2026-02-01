from __future__ import annotations

import enum
import datetime as dt

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class Role(str, enum.Enum):
    OWNER = "owner"
    ACCOUNTANT = "accountant"


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, index=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(32), nullable=False, default=Role.OWNER.value)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=dt.datetime.utcnow, nullable=False)

    def get_id(self):
        return str(self.id)


class AppSetting(db.Model):
    __tablename__ = "app_settings"
    key = db.Column(db.String(120), primary_key=True)
    value = db.Column(db.Text, nullable=False, default="")


class Invoice(db.Model):
    __tablename__ = "invoices"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=dt.datetime.utcnow, nullable=False)

    bill_no = db.Column(db.String(64), index=True, nullable=False)
    account_no = db.Column(db.String(64), nullable=True)
    invoice_date = db.Column(db.String(32), nullable=False)

    # PDF A2 (uppercase in renderer)
    customer_name = db.Column(db.String(255), nullable=False)
    customer_email = db.Column(db.String(255), nullable=True)

    # PDF A1
    pan_no = db.Column(db.String(32), nullable=True)

    # Snapshot / settings
    customer_address = db.Column(db.String(500), nullable=True)
    customer_gstin = db.Column(db.String(64), nullable=True)
    hsn_code = db.Column(db.String(64), nullable=True)
    to_name = db.Column(db.String(255), nullable=True)

    total_amount = db.Column(db.Float, nullable=False, default=0.0)

    items = db.relationship(
        "InvoiceItem",
        backref="invoice",
        lazy=True,
        cascade="all, delete-orphan",
        primaryjoin="Invoice.id==InvoiceItem.invoice_id",
    )


class InvoiceItem(db.Model):
    __tablename__ = "invoice_items"

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoices.id"), nullable=False, index=True)

    s_no = db.Column(db.Integer, nullable=False, default=1)
    particulars = db.Column(db.String(500), nullable=False, default="-")

    qty_qtl = db.Column(db.Float, nullable=False, default=0.0)
    rate = db.Column(db.Float, nullable=False, default=0.0)
    amount = db.Column(db.Float, nullable=False, default=0.0)


class PasswordResetToken(db.Model):
    __tablename__ = "password_reset_tokens"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    token_hash = db.Column(db.String(64), unique=True, index=True, nullable=False)  # sha256 hex
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
    used_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=dt.datetime.utcnow, nullable=False)

    user = db.relationship("User", backref="reset_tokens")
