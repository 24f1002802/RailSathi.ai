"""Authentication, subscription plan, and entitlement Pydantic models."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    """User registration payload."""

    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=4, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    """User login payload."""

    email: str = Field(..., min_length=4, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfile(BaseModel):
    """Public user account & subscription summary."""

    id: str
    name: str
    email: str
    auth_provider: str = "email"
    plan: Literal["free", "pro"] = "free"
    subscription_status: str = "inactive"
    subscription_expires_at: Optional[str] = None
    ai_queries_used: int = 0
    ai_queries_limit: Optional[int] = 3


class GoogleAuthRequest(BaseModel):
    """Google Sign-In payload (Google OAuth access/id token, or verified Google email + password in dev)."""

    id_token: Optional[str] = None
    access_token: Optional[str] = None
    email: Optional[str] = Field(None, max_length=160)
    password: Optional[str] = Field(None, max_length=128)
    name: Optional[str] = Field(None, max_length=80)


class GoogleAuthConfigResponse(BaseModel):
    """Client Google Sign-In configuration and optional dev account chooser list."""

    oauth_configured: bool
    google_client_id: Optional[str] = None
    dev_chooser_enabled: bool = False
    accounts: List[Dict[str, str]] = Field(default_factory=list)


class AuthResponse(BaseModel):
    """Auth response with signed bearer token and user profile."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class SubscriptionPlanInfo(BaseModel):
    """Available RailSaathi subscription tier."""

    plan_id: str
    name: str
    price_inr: int
    billing_cycle: str
    badge: Optional[str] = None
    features: List[str] = Field(default_factory=list)


class PaymentConfigResponse(BaseModel):
    """Public payment gateway availability and supported methods."""

    real_payment_required: bool = True
    gateway_configured: bool = False
    gateway: str = "razorpay"
    razorpay_key_id: Optional[str] = None
    supported_methods: List[str] = Field(default_factory=lambda: ["upi", "card", "netbanking", "wallet"])


class CreateOrderRequest(BaseModel):
    """Payload to create a real Razorpay payment order before checkout verification."""

    plan_id: Literal["pro_monthly", "pro_annual"]
    payment_method: str = Field("upi", description="Preferred checkout method: upi, card, netbanking, wallet")


class PaymentOrderResponse(BaseModel):
    """Razorpay order details returned to frontend Checkout."""

    order_id: str
    amount_paise: int
    amount_inr: int
    currency: str = "INR"
    plan_id: str
    plan_name: str
    razorpay_key_id: str
    user_name: str
    user_email: str
    payment_method: str


class CheckoutRequest(BaseModel):
    """Subscription activation / verified real payment checkout payload."""

    plan_id: Literal["pro_monthly", "pro_annual"]
    payment_method: str = Field("upi", description="Payment method identifier (upi, card, netbanking, wallet)")
    razorpay_order_id: Optional[str] = None
    razorpay_payment_id: Optional[str] = None
    razorpay_signature: Optional[str] = None


class EntitlementStatus(BaseModel):
    """Current AI Voice Chatbot access status for a guest or signed-in user."""

    authenticated: bool
    plan: Literal["free", "pro"] = "free"
    ai_voice_allowed: bool
    ai_queries_used: int = 0
    ai_queries_limit: Optional[int] = None
    ai_queries_remaining: Optional[int] = None
    user: Optional[UserProfile] = None
