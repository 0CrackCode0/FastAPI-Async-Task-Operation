"""
main.py
-------
The FastAPI app itself: REST API + async endpoints + JWT-protected routes.

Concepts demonstrated in this file:
  - REST API Development       -> standard GET/POST/PATCH/DELETE on /tasks
  - Async Programming          -> every route is `async def`
  - Concurrent Connections     -> see the /demo/concurrent endpoint below
  - Backend / Web Framework    -> FastAPI itself
  - Authentication/Authorization -> routes use Depends(get_current_user)
"""

import asyncio
from datetime import timedelta

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from database import init_db, get_db
from models import User, Task, UserCreate, UserOut, TaskCreate, TaskUpdate, TaskOut, Token
from auth import (
    hash_password, verify_password, create_access_token,
    get_current_user, ACCESS_TOKEN_EXPIRE_MINUTES,
)

app = FastAPI(title="Async Task Manager API")

# Serves index.html + any future CSS/JS/image assets from the static/ folder
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/", include_in_schema=False)
async def serve_frontend():
    """Serves the human-friendly UI. The API itself still lives at /register, /tasks, etc."""
    return FileResponse("static/index.html")


@app.on_event("startup")
async def on_startup():
    await init_db()


# ---------------- AUTH ROUTES ----------------

@app.post("/register", response_model=UserOut)
async def register(user: UserCreate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.username == user.username))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Username already taken")

    new_user = User(username=user.username, hashed_password=hash_password(user.password))
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user


@app.post("/token", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """
    This is the OAuth2 'password flow' login endpoint.
    Client sends username+password as form data, gets back a JWT.
    """
    result = await db.execute(select(User).where(User.username == form_data.username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        data={"sub": user.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {"access_token": access_token, "token_type": "bearer"}


# ---------------- TASK ROUTES (Protected - need valid JWT) ----------------

@app.post("/tasks", response_model=TaskOut)
async def create_task(
    task: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    new_task = Task(title=task.title, owner_id=current_user.id)
    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)
    return new_task


@app.get("/tasks", response_model=list[TaskOut])
async def list_tasks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Task).where(Task.owner_id == current_user.id))
    return result.scalars().all()


@app.get("/tasks/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """The missing 'Read (single item)' route - completes the R in CRUD."""
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.owner_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.put("/tasks/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: int,
    task_update: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    General-purpose update - completes the U in CRUD.
    Unlike PATCH /tasks/{id}/complete (which only ever sets is_done=True),
    this lets the client rename a task, flip is_done in either direction,
    or both at once. Only fields the client actually sent get changed,
    thanks to `exclude_unset=True` below.
    """
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.owner_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = task_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(task, field, value)

    await db.commit()
    await db.refresh(task)
    return task


@app.patch("/tasks/{task_id}/complete", response_model=TaskOut)
async def complete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.owner_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.is_done = True
    await db.commit()
    await db.refresh(task)
    return task


@app.delete("/tasks/{task_id}")
async def delete_task(
    task_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.owner_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    await db.delete(task)
    await db.commit()
    return {"detail": "Task deleted"}


# ---------------- DEMO: Why async matters ----------------

async def fake_slow_operation(seconds: int):
    """Pretends to call a slow external service (e.g. another microservice)."""
    await asyncio.sleep(seconds)
    return f"Finished after {seconds}s"


@app.get("/demo/concurrent")
async def demo_concurrent():
    """
    THIS is the endpoint to run in an interview to prove you understand asyncio.

    Without async: 3 requests of 2 seconds each = 6 seconds total (blocking).
    With asyncio.gather: they run CONCURRENTLY = ~2 seconds total.

    This simulates calling 3 other microservices/APIs at once and waiting
    for all of them - a very common real-world backend scenario, and
    directly maps to the JD's "Concurrent Connections Handling" requirement.
    """
    results = await asyncio.gather(
        fake_slow_operation(2),
        fake_slow_operation(2),
        fake_slow_operation(2),
    )
    return {"results": results, "note": "All 3 ran concurrently in ~2s, not 6s"}
