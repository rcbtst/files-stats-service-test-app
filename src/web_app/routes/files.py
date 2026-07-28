from math import ceil
from typing import Annotated

from fastapi import APIRouter, Query, Request

from src.database.crud import DB
from src.web_app.models.files import FilesQueryParams
from src.web_app.templates import templates

router = APIRouter(prefix="/files", include_in_schema=False)


@router.get("")
async def get_downloaded_files(
    request: Request,
    query_params: Annotated[FilesQueryParams, Query()],
):
    async with DB() as db:
        total_downloaded_files = await db.get_downloaded_files_count()

        offset = (query_params.page - 1) * query_params.per_page

        downloaded_files = await db.get_downloaded_files(
            offset=offset,
            limit=query_params.per_page,
        )

    total_pages = ceil(total_downloaded_files / query_params.per_page) or 1

    return templates.TemplateResponse(
        request=request,
        name="files.html",
        context={
            "files": downloaded_files,
            "total_items": total_downloaded_files,
            "page": query_params.page,
            "per_page": query_params.per_page,
            "total_pages": total_pages,
        },
    )
