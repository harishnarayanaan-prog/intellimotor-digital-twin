"""FastAPI application factory and lifespan management for IntelliMotor."""

from __future__ import annotations

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.api.state import SimulationManager
from app.api.ws import ws_router

ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]


def create_app(
    seed: int | None = None,
    sample_rate_hz: float | None = None,
    start_background_loop: bool = True,
) -> FastAPI:
    """Create and configure the IntelliMotor FastAPI app."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_background_loop:
            await app.state.sim_manager.start_loop()
        try:
            yield
        finally:
            await app.state.sim_manager.stop_loop()

    app = FastAPI(
        title="IntelliMotor 3-Phase Induction Motor Digital Twin",
        version="1.0.0",
        description="Software-only simulated 3-phase induction motor digital twin API.",
        lifespan=lifespan,
    )
    app.state.sim_manager = SimulationManager(
        seed=seed, sample_rate_hz=sample_rate_hz
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    app.include_router(ws_router)
    return app


app = create_app()
