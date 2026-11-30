"""Authentication, subscription plan, and entitlement Pydantic models."""

from typing import List, Literal, Optional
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
    plan: Literal["free", "pro"] = "free"
    subscription_status: str = "inactive"
    subscription_expires_at: Optional[str] = None
    ai_queries_used: int = 0
    ai_queries_limit: Optional[int] = 3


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


class CheckoutRequest(BaseModel):
    """Subscription activation / checkout payload."""

    plan_id: Literal["pro_monthly", "pro_annual"]
    payment_method: str = Field("upi_instant", description="Payment method identifier (e.g. upi_instant, card, razorpay)")


class EntitlementStatus(BaseModel):
    """Current AI Voice Chatbot access status for a guest or signed-in user."""

    authenticated: bool
    plan: Literal["free", "pro"] = "free"
    ai_voice_allowed: bool
    ai_queries_used: int = 0
    ai_queries_limit: Optional[int] = None
    ai_queries_remaining: Optional[int] = None
    user: Optional[UserProfile] = None
