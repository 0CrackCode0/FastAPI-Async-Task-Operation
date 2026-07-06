"""
models.py
---------
Two kinds of "models" live here, and knowing the difference is a common
interview question:

1. ORM Models (SQLAlchemy) -> define the DATABASE table structure.
2. Pydantic Schemas        -> define the shape of API request/response JSON.

Keeping them separate means your API's public contract (Pydantic) can differ
from your internal DB structure (SQLAlchemy) - e.g. hiding password_hash
from API responses.
"""

from sqlalchemy import Column, Integer, String, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from pydantic import BaseModel
from database import Base


# ---------- ORM MODELS (Database tables) ----------

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)

    tasks = relationship("Task", back_populates="owner")


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    is_done = Column(Boolean, default=False)
    owner_id = Column(Integer, ForeignKey("users.id"))

    owner = relationship("User", back_populates="tasks")


# ---------- PYDANTIC SCHEMAS (API request/response shapes) ----------

class UserCreate(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str

    class Config:
        from_attributes = True  # lets Pydantic read SQLAlchemy objects directly


class TaskCreate(BaseModel):
    title: str


class TaskUpdate(BaseModel):
    """
    Used by PUT /tasks/{task_id}. Both fields are optional so the client
    can update just the title, just the done status, or both in one call -
    this is what makes it a general-purpose "Update" (the U in CRUD),
    as opposed to the narrower PATCH /complete route which only ever
    sets is_done to True.
    """
    title: str | None = None
    is_done: bool | None = None


class TaskOut(BaseModel):
    id: int
    title: str
    is_done: bool

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str
