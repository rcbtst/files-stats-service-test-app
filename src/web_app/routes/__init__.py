from fastapi import FastAPI

from src.web_app.routes.downloads import router as downloads_router
from src.web_app.routes.files import router as files_router
from src.web_app.routes.index import router as index_router
from src.web_app.routes.stats import router as stats_router


def setup_routes(app: FastAPI) -> None:
    app.include_router(downloads_router)
    app.include_router(files_router)
    app.include_router(stats_router)
    app.include_router(index_router)
