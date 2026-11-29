"""Multi-turn conversation session store for RailSaathi (maps directly to telephony CallSid)."""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ConversationTurn(BaseModel):
    """Single message turn in a user session."""

    role: Literal["user", "assistant"]
    text: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SessionContext(BaseModel):
    """Active conversation memory for a caller or chat session."""

    session_id: str
    last_train_number: Optional[str] = None
    last_target_station: Optional[str] = None
    last_language: Optional[str] = None
    history: List[ConversationTurn] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SessionStore:
    """In-memory multi-turn session manager with automatic TTL expiration."""

    def __init__(self, ttl_minutes: int = 30, max_turns: int = 10):
        self.ttl_minutes = ttl_minutes
        self.max_turns = max_turns
        self._sessions: Dict[str, SessionContext] = {}

    def _is_expired(self, ctx: SessionContext) -> bool:
        return datetime.now(timezone.utc) - ctx.updated_at > timedelta(minutes=self.ttl_minutes)

    def get(self, session_id: str) -> Optional[SessionContext]:
        """Return active session if present and unexpired."""
        ctx = self._sessions.get(session_id)
        if ctx is None:
            return None
        if self._is_expired(ctx):
            self._sessions.pop(session_id, None)
            return None
        return ctx

    def get_or_create(self, session_id: str) -> SessionContext:
        """Retrieve existing unexpired session or create a fresh one."""
        ctx = self.get(session_id)
        if ctx is None:
            ctx = SessionContext(session_id=session_id)
            self._sessions[session_id] = ctx
        return ctx

    def record_turn(
        self,
        session_id: str,
        user_text: str,
        assistant_reply: str,
        train_number: Optional[str] = None,
        target_station: Optional[str] = None,
        language: Optional[str] = None,
    ) -> SessionContext:
        """Append user/assistant turns and update active train/station context."""
        ctx = self.get_or_create(session_id)
        now = datetime.now(timezone.utc)

        ctx.history.append(ConversationTurn(role="user", text=user_text, timestamp=now))
        ctx.history.append(ConversationTurn(role="assistant", text=assistant_reply, timestamp=now))

        # Keep bounded conversation window (2 messages per turn)
        max_messages = self.max_turns * 2
        if len(ctx.history) > max_messages:
            ctx.history = ctx.history[-max_messages:]

        if train_number:
            # If user switched to a different train, reset prior target station unless newly specified
            if ctx.last_train_number and ctx.last_train_number != train_number and not target_station:
                ctx.last_target_station = None
            ctx.last_train_number = train_number

        if target_station:
            ctx.last_target_station = target_station

        if language:
            ctx.last_language = language

        ctx.updated_at = now
        return ctx

    def clear(self, session_id: str) -> bool:
        """Delete a session. Returns True if it existed."""
        return self._sessions.pop(session_id, None) is not None

    def clear_all(self) -> None:
        """Remove all sessions."""
        self._sessions.clear()


_session_store: Optional[SessionStore] = None


def get_session_store(ttl_minutes: int = 30, max_turns: int = 10) -> SessionStore:
    """Return the shared singleton SessionStore."""
    global _session_store
    if _session_store is None:
        _session_store = SessionStore(ttl_minutes=ttl_minutes, max_turns=max_turns)
    return _session_store
