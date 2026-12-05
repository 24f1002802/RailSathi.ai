"""SQLite-backed authentication, AI trial tracking, and Pro subscription management."""

import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from uuid import uuid4

import httpx

from app.config import Settings, get_settings
from app.models.auth import (
    AuthResponse,
    CheckoutRequest,
    EntitlementStatus,
    PaymentOrderResponse,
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
                    auth_provider TEXT NOT NULL DEFAULT 'email',
                    plan TEXT NOT NULL DEFAULT 'free',
                    subscription_status TEXT NOT NULL DEFAULT 'inactive',
                    subscription_expires_at TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "auth_provider" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'email'")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    plan_id TEXT NOT NULL,
                    amount_inr INTEGER NOT NULL,
                    payment_method TEXT NOT NULL,
                    status TEXT NOT NULL,
                    gateway_order_id TEXT,
                    gateway_payment_id TEXT,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            sub_cols = {r[1] for r in conn.execute("PRAGMA table_info(subscriptions)").fetchall()}
            if "gateway_order_id" not in sub_cols:
                conn.execute("ALTER TABLE subscriptions ADD COLUMN gateway_order_id TEXT")
            if "gateway_payment_id" not in sub_cols:
                conn.execute("ALTER TABLE subscriptions ADD COLUMN gateway_payment_id TEXT")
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
        auth_provider = row["auth_provider"] if "auth_provider" in row.keys() and row["auth_provider"] else "email"
        return UserProfile(
            id=row["id"],
            name=row["name"],
            email=row["email"],
            auth_provider=auth_provider,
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

    def get_google_auth_config(self) -> Dict[str, object]:
        """Return Google Sign-In OAuth settings and non-production account chooser list."""
        client_id = (self.settings.GOOGLE_CLIENT_ID or "").strip()
        oauth_configured = bool(client_id)
        is_dev = (self.settings.ENVIRONMENT or "development").strip().lower() != "production"
        dev_chooser_enabled = (not oauth_configured) and is_dev

        accounts: List[Dict[str, str]] = []
        if dev_chooser_enabled:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM users ORDER BY created_at DESC LIMIT 50"
                ).fetchall()
            accounts = [
                {
                    "name": row["name"],
                    "email": row["email"],
                    "auth_provider": row["auth_provider"] or "email",
                    "plan": self._row_to_profile(row).plan,
                }
                for row in rows
            ]

        return {
            "oauth_configured": oauth_configured,
            "google_client_id": client_id or None,
            "dev_chooser_enabled": dev_chooser_enabled,
            "accounts": accounts,
        }

    _EMAIL_SYNTAX_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
    _GMAIL_LOCAL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.]*[a-z0-9])?$")

    async def validate_google_email(
        self,
        email: str,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> str:
        """Validate email syntax, Google/Gmail username rules, and live Google MX routing for custom domains."""
        normalized_email = (email or "").strip().lower()
        if (
            not normalized_email
            or len(normalized_email) > 160
            or ".." in normalized_email
            or not self._EMAIL_SYNTAX_RE.match(normalized_email)
        ):
            raise AuthServiceError(
                "Please enter a valid email address (e.g. yourname@gmail.com).",
                code="INVALID_GOOGLE_EMAIL",
                status_code=400,
            )

        local_part, domain = normalized_email.split("@", 1)
        if local_part.startswith(".") or local_part.endswith(".") or domain.startswith("-") or domain.endswith("-"):
            raise AuthServiceError(
                "Please enter a properly formatted Google email address.",
                code="INVALID_GOOGLE_EMAIL",
                status_code=400,
            )

        if domain in {"gmail.com", "googlemail.com"}:
            base_local = local_part.split("+", 1)[0]
            if not self._GMAIL_LOCAL_RE.match(base_local) or not (4 <= len(base_local) <= 30):
                raise AuthServiceError(
                    "Invalid Gmail address: username must be 4-30 characters using only letters, numbers, or dots.",
                    code="INVALID_GOOGLE_EMAIL",
                    status_code=400,
                )
            return normalized_email

        # Non-gmail.com domains must have active Google Workspace MX servers (google.com / googlemail.com)
        close_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=4.0)
        has_google_mx = False
        try:
            res = await client.get("https://dns.google/resolve", params={"name": domain, "type": "MX"})
            if res.status_code == 200:
                payload = res.json()
                answers = payload.get("Answer") or []
                for ans in answers:
                    mx_data = str(ans.get("data", "")).lower()
                    if "google.com" in mx_data or "googlemail.com" in mx_data:
                        has_google_mx = True
                        break
        except Exception:
            has_google_mx = False
        finally:
            if close_client:
                await client.aclose()

        if not has_google_mx:
            raise AuthServiceError(
                f"'{normalized_email}' is not a verified working Google / Gmail address (no Google MX server found for '{domain}'). Please use @gmail.com or a Google Workspace email.",
                code="INVALID_GOOGLE_EMAIL",
                status_code=400,
            )
        return normalized_email

    def _login_or_create_google_user(
        self,
        email: str,
        name: Optional[str] = None,
        password: Optional[str] = None,
        require_password: bool = False,
    ) -> AuthResponse:
        """Sign in an existing user by Google email (checking password in dev mode) or register a new account."""
        normalized_email = (email or "").strip().lower()
        if "@" not in normalized_email or "." not in normalized_email.split("@", 1)[1]:
            raise AuthServiceError("Please enter a valid Google email address.", code="INVALID_EMAIL", status_code=400)

        if require_password:
            if not password or len(password) < 6:
                raise AuthServiceError(
                    "Please enter a password (at least 6 characters) after entering your email.",
                    code="PASSWORD_REQUIRED",
                    status_code=400,
                )

        fallback_name = normalized_email.split("@", 1)[0].replace(".", " ").replace("_", " ").title() or "RailSaathi User"
        display_name = (name or "").strip() or fallback_name

        with self._connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()
            if row is not None:
                if require_password and not _verify_password(password or "", row["password_hash"]):
                    raise InvalidCredentialsError("Incorrect password for this email account.")
                user = self._row_to_profile(row)
                return AuthResponse(access_token=self._sign_token(user.id, user.email), user=user)

            now_iso = datetime.now(timezone.utc).isoformat()
            user_id = uuid4().hex
            pw_hash = _hash_password(password if require_password and password else secrets.token_urlsafe(32))
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, auth_provider, plan, subscription_status, created_at)
                VALUES (?, ?, ?, ?, 'google', 'free', 'inactive', ?)
                """,
                (user_id, display_name, normalized_email, pw_hash, now_iso),
            )
            conn.commit()

        user = self.get_user_by_id(user_id)
        assert user is not None
        return AuthResponse(access_token=self._sign_token(user.id, user.email), user=user)

    async def login_with_google(
        self,
        *,
        id_token: Optional[str] = None,
        access_token: Optional[str] = None,
        email: Optional[str] = None,
        password: Optional[str] = None,
        name: Optional[str] = None,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> AuthResponse:
        """Authenticate via verified Google OAuth token or validated Google email + password in dev."""
        client_id = (self.settings.GOOGLE_CLIENT_ID or "").strip()
        verified_email: Optional[str] = None
        verified_name: Optional[str] = name
        require_password = False

        if id_token or access_token:
            close_client = http_client is None
            client = http_client or httpx.AsyncClient(timeout=8.0)
            try:
                if id_token:
                    res = await client.get(
                        "https://oauth2.googleapis.com/tokeninfo",
                        params={"id_token": id_token},
                    )
                    if res.status_code != 200:
                        raise InvalidCredentialsError("Invalid Google ID token.")
                    info = res.json()
                    if client_id and info.get("aud") != client_id:
                        raise InvalidCredentialsError("Google token audience mismatch.")
                    if str(info.get("email_verified", "")).lower() not in {"true", "1"}:
                        raise InvalidCredentialsError("Google account email is not verified.")
                    verified_email = info.get("email")
                    verified_name = info.get("name") or verified_name
                elif access_token:
                    res = await client.get(
                        "https://www.googleapis.com/oauth2/v3/userinfo",
                        headers={"Authorization": f"Bearer {access_token}"},
                    )
                    if res.status_code != 200:
                        raise InvalidCredentialsError("Invalid Google access token.")
                    info = res.json()
                    if not info.get("email_verified", False):
                        raise InvalidCredentialsError("Google account email is not verified.")
                    verified_email = info.get("email")
                    verified_name = info.get("name") or verified_name
            finally:
                if close_client:
                    await client.aclose()
        else:
            is_dev = (self.settings.ENVIRONMENT or "development").strip().lower() != "production"
            if client_id or not is_dev:
                raise InvalidCredentialsError("Google OAuth verification is required.")
            verified_email = await self.validate_google_email(email or "", http_client=http_client)
            require_password = True

        if not verified_email:
            raise AuthServiceError("Google email is required to sign in.", code="GOOGLE_EMAIL_REQUIRED", status_code=400)

        return self._login_or_create_google_user(
            email=verified_email,
            name=verified_name,
            password=password,
            require_password=require_password,
        )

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
                    "3 AM 'Wake Me Before My Station' GPS + ETA Voice Alarm",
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
                    "3 AM 'Wake Me Before My Station' GPS + ETA Voice Alarm",
                    "Early access to PNR & Coach Position alerts",
                ],
            ),
        ]

    def _get_plan_pricing(self, plan_id: str) -> tuple[int, int, str]:
        if plan_id == "pro_annual":
            return 365, self.settings.PRO_ANNUAL_PRICE_INR, "RailSaathi Pro Annual"
        return 30, self.settings.PRO_MONTHLY_PRICE_INR, "RailSaathi Pro Monthly"

    def get_payment_config(self) -> Dict[str, object]:
        """Return payment gateway readiness and supported Razorpay payment methods."""
        key_id = (self.settings.RAZORPAY_KEY_ID or "").strip()
        key_secret = (self.settings.RAZORPAY_KEY_SECRET or "").strip()
        return {
            "real_payment_required": bool(self.settings.REQUIRE_REAL_PAYMENT),
            "gateway_configured": bool(key_id and key_secret),
            "gateway": "razorpay",
            "razorpay_key_id": key_id or None,
            "supported_methods": ["upi", "card", "netbanking", "wallet"],
        }

    async def create_payment_order(
        self,
        *,
        user: UserProfile,
        plan_id: str,
        payment_method: str = "upi",
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> PaymentOrderResponse:
        """Create a verified Razorpay payment order before granting Pro access."""
        key_id = (self.settings.RAZORPAY_KEY_ID or "").strip()
        key_secret = (self.settings.RAZORPAY_KEY_SECRET or "").strip()
        if not key_id or not key_secret:
            raise AuthServiceError(
                "Real payment gateway is not configured yet. Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET to .env to process UPI/Card/NetBanking payments.",
                code="PAYMENT_GATEWAY_NOT_CONFIGURED",
                status_code=503,
            )

        _, amount_inr, plan_name = self._get_plan_pricing(plan_id)
        amount_paise = amount_inr * 100
        close_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=10.0)
        try:
            res = await client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(key_id, key_secret),
                json={
                    "amount": amount_paise,
                    "currency": "INR",
                    "receipt": f"rs_{user.id[:8]}_{uuid4().hex[:8]}",
                    "notes": {
                        "user_id": user.id,
                        "email": user.email,
                        "plan_id": plan_id,
                        "payment_method": payment_method,
                    },
                },
            )
        except Exception as exc:
            raise AuthServiceError(
                f"Unable to reach payment gateway: {exc}",
                code="PAYMENT_GATEWAY_ERROR",
                status_code=502,
            ) from exc
        finally:
            if close_client:
                await client.aclose()

        if res.status_code not in (200, 201):
            raise AuthServiceError(
                "Payment gateway rejected order creation. Check RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET.",
                code="PAYMENT_GATEWAY_ERROR",
                status_code=502,
            )
        order_data = res.json()
        return PaymentOrderResponse(
            order_id=order_data["id"],
            amount_paise=int(order_data.get("amount", amount_paise)),
            amount_inr=amount_inr,
            currency=order_data.get("currency", "INR"),
            plan_id=plan_id,
            plan_name=plan_name,
            razorpay_key_id=key_id,
            user_name=user.name,
            user_email=user.email,
            payment_method=payment_method,
        )

    async def verify_and_activate_subscription(
        self,
        *,
        user_id: str,
        payload: CheckoutRequest,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> UserProfile:
        """Verify real Razorpay signature & captured payment before granting Pro access."""
        if self.settings.REQUIRE_REAL_PAYMENT:
            key_id = (self.settings.RAZORPAY_KEY_ID or "").strip()
            key_secret = (self.settings.RAZORPAY_KEY_SECRET or "").strip()
            if not key_id or not key_secret:
                raise AuthServiceError(
                    "Real payment gateway (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET) is required in .env before unlocking Pro.",
                    code="PAYMENT_GATEWAY_NOT_CONFIGURED",
                    status_code=503,
                )

            if not payload.razorpay_order_id or not payload.razorpay_payment_id or not payload.razorpay_signature:
                raise AuthServiceError(
                    "Real payment verification is required before activating RailSaathi Pro.",
                    code="PAYMENT_REQUIRED",
                    status_code=402,
                )

            expected_sig = hmac.new(
                key_secret.encode("utf-8"),
                f"{payload.razorpay_order_id}|{payload.razorpay_payment_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected_sig, payload.razorpay_signature):
                raise AuthServiceError(
                    "Payment signature verification failed. Pro access was not granted.",
                    code="PAYMENT_VERIFICATION_FAILED",
                    status_code=402,
                )

            with self._connect() as conn:
                dup = conn.execute(
                    "SELECT id FROM subscriptions WHERE gateway_payment_id = ? LIMIT 1",
                    (payload.razorpay_payment_id,),
                ).fetchone()
                if dup is not None:
                    raise AuthServiceError(
                        "This payment ID has already been redeemed for a subscription.",
                        code="PAYMENT_ALREADY_REDEEMED",
                        status_code=409,
                    )

            _, expected_inr, _ = self._get_plan_pricing(payload.plan_id)
            expected_paise = expected_inr * 100
            close_client = http_client is None
            client = http_client or httpx.AsyncClient(timeout=10.0)
            try:
                pay_res = await client.get(
                    f"https://api.razorpay.com/v1/payments/{payload.razorpay_payment_id}",
                    auth=(key_id, key_secret),
                )
            except Exception as exc:
                raise AuthServiceError(
                    f"Unable to verify payment status with gateway: {exc}",
                    code="PAYMENT_GATEWAY_ERROR",
                    status_code=502,
                ) from exc
            finally:
                if close_client:
                    await client.aclose()

            if pay_res.status_code != 200:
                raise AuthServiceError(
                    "Payment could not be verified with Razorpay.",
                    code="PAYMENT_VERIFICATION_FAILED",
                    status_code=402,
                )
            pay_info = pay_res.json()
            if (
                pay_info.get("status") not in {"captured", "authorized"}
                or pay_info.get("order_id") != payload.razorpay_order_id
                or int(pay_info.get("amount", 0)) != expected_paise
            ):
                raise AuthServiceError(
                    "Payment was not completed for the selected plan amount.",
                    code="PAYMENT_NOT_COMPLETED",
                    status_code=402,
                )

        return self.activate_subscription(
            user_id=user_id,
            plan_id=payload.plan_id,
            payment_method=payload.payment_method,
            gateway_order_id=payload.razorpay_order_id,
            gateway_payment_id=payload.razorpay_payment_id,
        )

    def activate_subscription(
        self,
        user_id: str,
        plan_id: str,
        payment_method: str = "upi",
        gateway_order_id: Optional[str] = None,
        gateway_payment_id: Optional[str] = None,
    ) -> UserProfile:
        days, amount, _ = self._get_plan_pricing(plan_id)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat()
        sub_id = uuid4().hex

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO subscriptions (id, user_id, plan_id, amount_inr, payment_method, status, gateway_order_id, gateway_payment_id, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
                """,
                (sub_id, user_id, plan_id, amount, payment_method, gateway_order_id, gateway_payment_id, now.isoformat(), expires_at),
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
