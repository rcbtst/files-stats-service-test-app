import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.web_app.routes import setup_routes
from src.web_app.tasks.downloads import start_download_task


def setup_app() -> FastAPI:
    app = FastAPI(title="Downloads API", lifespan=lifespan)

    setup_routes(app)

    return app


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(start_download_task())
    yield

    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
