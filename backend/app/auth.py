"""Account and session endpoints for a single local FastAPI process."""
import secrets
import time
from datetime import datetime, timezone
from threading import Lock
from uuid import UUID, uuid4

from .database import connect
import jwt
import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

router = APIRouter(tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
key = secrets.token_bytes(32)
lifetime = 1800
sessions: dict[str, tuple[UUID, int]] = {}
lock = Lock()


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class Registration(Login):
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("Enter a valid name")
        return value.strip()


class Profile(BaseModel):
    id: UUID
    name: str
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = lifetime


def database():
    try:
        with connect() as conn:
            yield conn
    except (psycopg.Error, RuntimeError):
        raise HTTPException(503, "Database unavailable") from None


def unauthorized():
    return HTTPException(401, "Invalid or expired credentials",
                         headers={"WWW-Authenticate": "Bearer"})


@router.post("/register", status_code=201, response_model=Profile)
def register(data: Registration, conn=Depends(database)):
    """Create an account with a password of 12 to 128 characters."""
    digest = hasher.hash(data.password.get_secret_value())
    row = conn.execute(
        """INSERT INTO users(name,email,password_hash) VALUES (%s,%s,%s)
           ON CONFLICT DO NOTHING RETURNING id,name,email""",
        (data.name, data.email.lower(), digest),
    ).fetchone()
    if not row:
        raise HTTPException(409, "Email already registered")
    conn.commit()
    return Profile(id=row[0], name=row[1], email=row[2])


@router.post("/login", response_model=Token)
def login(data: Login, response: Response, conn=Depends(database)):
    row = conn.execute(
        "SELECT id,password_hash FROM users WHERE lower(btrim(email))=lower(%s)",
        (data.email,),
    ).fetchone()
    try:
        hasher.verify(row[1] if row else dummy_hash, data.password.get_secret_value())
    except (InvalidHashError, VerificationError):
        raise unauthorized() from None
    if not row:
        raise unauthorized()
    now = int(time.time())
    sid = str(uuid4())
    claims = {"sub": str(row[0]), "jti": sid, "iat": now, "exp": now + lifetime}
    token = jwt.encode(claims, key, algorithm="HS256")
    with lock:
        for expired in [s for s, (_, end) in sessions.items() if end <= now]:
            sessions.pop(expired)
        sessions[sid] = (row[0], claims["exp"])
    response.headers["Cache-Control"] = "no-store"
    return Token(access_token=token)


def current_session(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if not credentials:
        raise unauthorized()
    try:
        claims = jwt.decode(credentials.credentials, key, algorithms=["HS256"],
                            options={"require": ["sub", "jti", "exp", "iat"]})
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized() from None
    with lock:
        if sessions.get(claims["jti"]) != (user_id, claims["exp"]):
            raise unauthorized()
    return user_id, claims["jti"]


class SessionInfo(BaseModel):
    session_id: UUID
    current: bool
    expires_at: datetime


@router.get("/sessions")
def list_sessions(session=Depends(current_session)) -> list[SessionInfo]:
    """List only your active logins, without exposing bearer tokens."""
    now = time.time()
    with lock:
        return [SessionInfo(session_id=sid, current=sid == session[1],
                            expires_at=datetime.fromtimestamp(end, timezone.utc))
                for sid, (owner, end) in sessions.items() if owner == session[0] and end > now]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke(session_id: UUID, session=Depends(current_session)):
    """Sign out a specific session belonging to the current employee."""
    sid = str(session_id)
    with lock:
        entry = sessions.get(sid)
        if not entry or entry[0] != session[0] or entry[1] <= time.time():
            raise HTTPException(404, "Session not found")
        del sessions[sid]
    return Response(status_code=204)


@router.get("/me", response_model=Profile)
def me(session=Depends(current_session), conn=Depends(database)):
    row = conn.execute("SELECT id,name,email FROM users WHERE id=%s",
                       (session[0],)).fetchone()
    if not row:
        raise unauthorized()
    return Profile(id=row[0], name=row[1], email=row[2])


@router.post("/logout", status_code=204)
def logout(session=Depends(current_session)):
    with lock:
        sessions.pop(session[1], None)
    return Response(status_code=204)
