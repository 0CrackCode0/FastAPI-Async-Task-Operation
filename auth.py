"""
auth.py
-------
Concept being demonstrated: OAuth2 + JWT Authentication & Authorization

FastAPI has BUILT-IN support for the "OAuth2 Password Bearer" flow, which is
one of the standard OAuth2 flows. Here's the mental model for interviews:

  1. User sends username+password to /token
  2. Server verifies credentials, then issues a signed JWT ("access token")
  3. Client stores that token and sends it in the Authorization header
     on every future request: `Authorization: Bearer <token>`
  4. Server verifies the token's signature + expiry on each request
     (this is "Authorization" - checking WHO you are on every call,
     without needing to hit the database again for a password check)

JWT = JSON Web Token. It's just a signed, tamper-proof piece of JSON.
Signing (not encryption) means anyone can READ it, but nobody can FAKE it
without knowing the SECRET_KEY.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from database import get_db
from models import User

# In production this comes from an environment variable, never hardcoded.
SECRET_KEY = "demo-secret-key-change-this-in-real-projects"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30

# Tells FastAPI: "clients get their token from the /token endpoint"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Builds and signs a JWT containing the user's identity + an expiry time."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    This function runs on every PROTECTED endpoint.
    FastAPI's dependency injection automatically extracts the Bearer token
    from the request header and passes it in here for verification.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        raise credentials_exception
    return user
