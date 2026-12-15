from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import init_db
from .routers import dishes, mealie, plans, settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Menu Maison",
    description="Planificateur de menus familiaux équilibrés et variés",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(dishes.router)
app.include_router(mealie.router)
app.include_router(plans.router)
app.include_router(settings.router)


def _resolve_static_dir() -> Path | None:
    env_dir = os.environ.get("MENU_STATIC_DIR")
    if env_dir:
        p = Path(env_dir)
        if p.is_dir() and (p / "index.html").is_file():
            return p
    project_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if project_dist.is_dir() and (project_dist / "index.html").is_file():
        return project_dist
    app_static = Path("/app/static")
    if app_static.is_dir() and (app_static / "index.html").is_file():
        return app_static
    return None


STATIC_DIR = _resolve_static_dir()

if STATIC_DIR is not None:
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(STATIC_DIR / "index.html"))
