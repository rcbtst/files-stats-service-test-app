from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status

from src.database.crud import DB
from src.web_app.tasks.downloads import start_download_task
from src.web_app.templates import templates

router = APIRouter(prefix="/downloads", include_in_schema=False)


@router.post("/start")
async def start_new_download(request: Request, background_tasks: BackgroundTasks):
    async with DB() as db:
        new_download = await db.create_new_download()

    if new_download is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Download already in progress"
        )

    background_tasks.add_task(start_download_task)

    return templates.TemplateResponse(
        request=request,
        name="status.html",
        context={"current_download": new_download},
    )


@router.get("/status")
async def get_current_download_status(request: Request):
    async with DB() as db:
        current_download = await db.get_latest_download()

    return templates.TemplateResponse(
        request=request,
        name="status.html",
        context={"current_download": current_download},
    )
