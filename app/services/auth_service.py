"""SQLite-backed authentication, AI trial tracking, and Pro subscription management."""

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from uuid import uuid4

from app.config import Settings, get_settings
from app.models.auth import (
    AuthResponse,
    EntitlementStatus,
    SubscriptionPlanInfo,
    UserProfile,
)


class AuthServiceError(Exception):
    """Base error for auth & subscription operations."""

    def __init__(self, message: str, code: str = "AUTH_ERROR", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class InvalidCredentialsError(AuthServiceError):
    """Raised on bad email/password or invalid bearer token."""

    def __init__(self, message: str = "Invalid email or password."):
        super().__init__(message, code="INVALID_CREDENTIALS", status_code=401)


class UserExistsError(AuthServiceError):
    """Raised when registering an already existing email."""

    def __init__(self, message: str = "An account with this email already exists."):
        super().__init__(message, code="USER_ALREADY_EXISTS", status_code=409)


class SubscriptionRequiredError(AuthServiceError):
    """Raised when free AI Voice Chatbot trial quota is exhausted."""

    def __init__(
        self,
        message: str = (
            "Your free AI Voice Chatbot trial is complete. "
            "Upgrade to RailSaathi Pro for unlimited Hindi, Hinglish & English voice queries."
        ),
    ):
        super().__init__(message, code="SUBSCRIPTION_REQUIRED", status_code=402)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return f"{salt_val}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt_val, _ = stored_hash.split("$", 1)
    candidate = _hash_password(password, salt=salt_val)
    return hmac.compare_digest(candidate, stored_hash)


class AuthService:
    """Manages optional user accounts, HMAC bearer tokens, and paid Pro subscriptions."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()
        self.db_path = self.settings.DATABASE_PATH
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    plan TEXT NOT NULL DEFAULT 'free',
                    subscription_status TEXT NOT NULL DEFAULT 'inactive',
                    subscription_expires_at TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    plan_id TEXT NOT NULL,
                    amount_inr INTEGER NOT NULL,
                    payment_method TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ai_usage (
                    subject_key TEXT PRIMARY KEY,
                    used_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _sign_token(self, user_id: str, email: str) -> str:
        exp = int((datetime.now(timezone.utc) + timedelta(hours=self.settings.AUTH_TOKEN_EXPIRE_HOURS)).timestamp())
        payload = {"sub": user_id, "email": email, "exp": exp}
        payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        sig = hmac.new(
            self.settings.AUTH_SECRET_KEY.encode("utf-8"),
            payload_b64.encode("ascii"),
            hashlib.sha256,
        ).digest()
        return f"{payload_b64}.{_b64url_encode(sig)}"

    def verify_token(self, token: str) -> Optional[UserProfile]:
        """Validate bearer token and return active UserProfile, or None if invalid/expired."""
        if not token or "." not in token:
            return None
        try:
            payload_b64, sig_b64 = token.split(".", 1)
            expected_sig = hmac.new(
                self.settings.AUTH_SECRET_KEY.encode("utf-8"),
                payload_b64.encode("ascii"),
                hashlib.sha256,
            ).digest()
            if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
                return None
            payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
            if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
                return None
            user_id = payload.get("sub")
            if not user_id:
                return None
            return self.get_user_by_id(user_id)
        except Exception:
            return None

    def _row_to_profile(self, row: sqlite3.Row) -> UserProfile:
        plan = row["plan"]
        sub_status = row["subscription_status"]
        expires_at = row["subscription_expires_at"]

        # Automatically expire Pro if past expiration timestamp
        if plan == "pro" and expires_at:
            try:
                exp_dt = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
                if exp_dt < datetime.now(timezone.utc):
                    plan = "free"
                    sub_status = "expired"
            except ValueError:
                pass

        used = self.get_usage_count(f"user:{row['id']}")
        return UserProfile(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            plan="pro" if plan == "pro" and sub_status == "active" else "free",
            subscription_status=sub_status,
            subscription_expires_at=expires_at,
            ai_queries_used=used,
            ai_queries_limit=None if (plan == "pro" and sub_status == "active") else self.settings.FREE_AI_TRIAL_LIMIT,
        )

    def get_user_by_id(self, user_id: str) -> Optional[UserProfile]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._row_to_profile(row) if row else None

    def register(self, name: str, email: str, password: str) -> AuthResponse:
        normalized_email = email.strip().lower()
        if "@" not in normalized_email:
            raise AuthServiceError("Please enter a valid email address.", code="INVALID_EMAIL", status_code=400)

        now_iso = datetime.now(timezone.utc).isoformat()
        user_id = uuid4().hex
        pw_hash = _hash_password(password)

        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (id, name, email, password_hash, plan, subscription_status, created_at)
                    VALUES (?, ?, ?, ?, 'free', 'inactive', ?)
                    """,
                    (user_id, name.strip(), normalized_email, pw_hash, now_iso),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise UserExistsError() from exc

        user = self.get_user_by_id(user_id)
        assert user is not None
        return AuthResponse(access_token=self._sign_token(user.id, user.email), user=user)

    def login(self, email: str, password: str) -> AuthResponse:
        normalized_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()

        if not row or not _verify_password(password, row["password_hash"]):
            raise InvalidCredentialsError()

        user = self._row_to_profile(row)
        return AuthResponse(access_token=self._sign_token(user.id, user.email), user=user)

    def get_plans(self) -> List[SubscriptionPlanInfo]:
        return [
            SubscriptionPlanInfo(
                plan_id="free",
                name="Free Passenger",
                price_inr=0,
                billing_cycle="forever",
                features=[
                    "Unlimited Train Between Stations search",
                    "Unlimited Live Train Tracking & Route Timeline",
                    "Interactive Live GPS Map",
                    f"{self.settings.FREE_AI_TRIAL_LIMIT} Free AI Voice Chatbot trial queries",
                ],
            ),
            SubscriptionPlanInfo(
                plan_id="pro_monthly",
                name="RailSaathi Pro Monthly",
                price_inr=self.settings.PRO_MONTHLY_PRICE_INR,
                billing_cycle="month",
                badge="MOST POPULAR",
                features=[
                    "Unlimited AI Voice Chatbot (Hindi, Hinglish & English)",
                    "Unlimited Sarvam AI Bulbul voice replies & STT mic",
                    "Multi-turn journey memory & priority NLU",
                    "Everything in Free Passenger included",
                ],
            ),
            SubscriptionPlanInfo(
                plan_id="pro_annual",
                name="RailSaathi Pro Annual",
                price_inr=self.settings.PRO_ANNUAL_PRICE_INR,
                billing_cycle="year",
                badge="SAVE 44%",
                features=[
                    "Full 12 months of Unlimited AI Voice Chatbot",
                    "Unlimited Sarvam AI voice queries & live GPS tracking",
                    "Early access to PNR & Coach Position alerts",
                ],
            ),
        ]

    def activate_subscription(self, user_id: str, plan_id: str, payment_method: str = "upi_instant") -> UserProfile:
        days = 365 if plan_id == "pro_annual" else 30
        amount = self.settings.PRO_ANNUAL_PRICE_INR if plan_id == "pro_annual" else self.settings.PRO_MONTHLY_PRICE_INR
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat()
        sub_id = uuid4().hex

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO subscriptions (id, user_id, plan_id, amount_inr, payment_method, status, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (sub_id, user_id, plan_id, amount, payment_method, now.isoformat(), expires_at),
            )
            conn.execute(
                """
                UPDATE users
                SET plan = 'pro', subscription_status = 'active', subscription_expires_at = ?
                WHERE id = ?
                """,
                (expires_at, user_id),
            )
            conn.commit()

        user = self.get_user_by_id(user_id)
        if user is None:
            raise InvalidCredentialsError("User not found.")
        return user

    def cancel_subscription(self, user_id: str) -> UserProfile:
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET plan = 'free', subscription_status = 'cancelled' WHERE id = ?",
                (user_id,),
            )
            conn.commit()
        user = self.get_user_by_id(user_id)
        if user is None:
            raise InvalidCredentialsError("User not found.")
        return user

    def get_usage_count(self, subject_key: str) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT used_count FROM ai_usage WHERE subject_key = ?", (subject_key,)).fetchone()
            return int(row["used_count"]) if row else 0

    def increment_usage(self, subject_key: str) -> int:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_usage (subject_key, used_count, updated_at)
                VALUES (?, 1, ?)
                ON CONFLICT(subject_key) DO UPDATE SET
                    used_count = used_count + 1,
                    updated_at = excluded.updated_at
                """,
                (subject_key, now_iso),
            )
            conn.commit()
        return self.get_usage_count(subject_key)

    def clear_usage(self) -> None:
        """Reset tracked AI trial usage (used by tests)."""
        with self._connect() as conn:
            conn.execute("DELETE FROM ai_usage")
            conn.commit()

    def get_entitlement(self, user: Optional[UserProfile], guest_key: str) -> EntitlementStatus:
        if user and user.plan == "pro" and user.subscription_status == "active":
            return EntitlementStatus(
                authenticated=True,
                plan="pro",
                ai_voice_allowed=True,
                ai_queries_used=user.ai_queries_used,
                ai_queries_limit=None,
                ai_queries_remaining=None,
                user=user,
            )

        subject_key = f"user:{user.id}" if user else f"guest:{guest_key}"
        used = self.get_usage_count(subject_key)
        limit = self.settings.FREE_AI_TRIAL_LIMIT
        remaining = max(0, limit - used)
        allowed = (not self.settings.SUBSCRIPTION_ENFORCEMENT_ENABLED) or (used < limit)

        return EntitlementStatus(
            authenticated=user is not None,
            plan="free",
            ai_voice_allowed=allowed,
            ai_queries_used=used,
            ai_queries_limit=limit,
            ai_queries_remaining=remaining,
            user=user,
        )

    def ensure_ai_voice_allowed(self, user: Optional[UserProfile], guest_key: str) -> EntitlementStatus:
        """Verify Pro subscription or remaining free trial quota without consuming yet."""
        entitlement = self.get_entitlement(user, guest_key)
        if not entitlement.ai_voice_allowed:
            raise SubscriptionRequiredError()
        return entitlement

    def record_ai_voice_usage(self, user: Optional[UserProfile], guest_key: str) -> EntitlementStatus:
        """Record one consumed free AI/voice query after successful execution."""
        entitlement = self.get_entitlement(user, guest_key)
        if entitlement.plan != "pro" and self.settings.SUBSCRIPTION_ENFORCEMENT_ENABLED:
            subject_key = f"user:{user.id}" if user else f"guest:{guest_key}"
            self.increment_usage(subject_key)
            return self.get_entitlement(user, guest_key)
        return entitlement

    def require_and_consume_ai_voice(self, user: Optional[UserProfile], guest_key: str) -> EntitlementStatus:
        """Verify Pro subscription or remaining free trial quota, incrementing usage if free."""
        self.ensure_ai_voice_allowed(user, guest_key)
        return self.record_ai_voice_usage(user, guest_key)


_auth_services: Dict[str, AuthService] = {}


def get_auth_service(settings: Optional[Settings] = None) -> AuthService:
    """Return cached AuthService keyed by DATABASE_PATH."""
    cfg = settings or get_settings()
    svc = _auth_services.get(cfg.DATABASE_PATH)
    if svc is None:
        svc = AuthService(settings=cfg)
        _auth_services[cfg.DATABASE_PATH] = svc
    return svc
