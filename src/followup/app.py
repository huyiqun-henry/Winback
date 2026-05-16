"""FastAPI application assembly."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from .api import router as api_router
from .db import init_db
from .webhooks import router as webhooks_router
from .worker import send_worker

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(send_worker())
    yield
    task.cancel()


app = FastAPI(
    title="Winback",
    description="Intent-Based Follow-Up Automation",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(webhooks_router)
app.include_router(api_router)


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    return (STATIC_DIR / "index.html").read_text()
