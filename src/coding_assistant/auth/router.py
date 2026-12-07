from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from coding_assistant.auth.db import create_user, get_user_by_email, get_user_by_id
from coding_assistant.auth.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

router = APIRouter()
security_scheme = HTTPBearer(auto_error=False)

EMAIL_REGEX = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class UserRegisterRequest(BaseModel):
    email: str = Field(pattern=EMAIL_REGEX, description="User email address")
    password: str = Field(min_length=6, max_length=128, description="Password (min 6 characters)")


class UserLoginRequest(BaseModel):
    email: str = Field(pattern=EMAIL_REGEX, description="User email address")
    password: str = Field(min_length=1, description="Password")


class UserRegisterResponse(BaseModel):
    message: str = "User registered successfully"
    id: int
    email: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class UserResponse(BaseModel):
    id: int
    email: str


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict[str, Any]:
    """Dependency to retrieve and validate authenticated user from JWT token."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is invalid or has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = get_user_by_id(int(payload["sub"]))
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> dict[str, Any] | None:
    """Optional dependency that returns user if authenticated, or None if not."""
    if not credentials or credentials.scheme.lower() != "bearer":
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        return None
    try:
        return get_user_by_id(int(payload["sub"]))
    except (ValueError, TypeError):
        return None


@router.post(
    "/register",
    response_model=UserRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
)
def register(request: UserRegisterRequest) -> UserRegisterResponse:
    """Register a new user account with email and password."""
    existing = get_user_by_email(request.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email is already registered",
        )
    hashed = hash_password(request.password)
    user = create_user(email=request.email, hashed_password=hashed)
    return UserRegisterResponse(
        message="User registered successfully",
        id=user["id"],
        email=user["email"],
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in and get JWT token",
)
def login(request: UserLoginRequest) -> TokenResponse:
    """Authenticate with email and password and return a JWT access token."""
    user = get_user_by_email(request.email)
    if not user or not verify_password(request.password, user["hashed_password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token({"sub": str(user["id"]), "email": user["email"]})
    return TokenResponse(access_token=token, email=user["email"])


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
)
def get_me(user: dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    """Retrieve profile of the currently logged-in user."""
    return UserResponse(id=user["id"], email=user["email"])
