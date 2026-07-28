from math import ceil
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from src.database.crud import DB
from src.web_app.models.stats import FilesStatsQueryParams
from src.web_app.templates import templates

router = APIRouter(prefix="/stats", include_in_schema=False)


@router.get("")
async def get_files_stats(
    request: Request,
    query_params: Annotated[FilesStatsQueryParams, Query()],
) -> Any:
    async with DB() as db:
        total_files_stats = await db.get_files_stats_count(
            file_ids=query_params.file_ids
        )
        aggregated_stats = await db.get_aggregated_files_stats(
            file_ids=query_params.file_ids
        )

        offset = (query_params.page - 1) * query_params.per_page

        files_stats = await db.get_files_stats(
            offset=offset,
            limit=query_params.per_page,
            file_ids=query_params.file_ids,
        )

    total_pages = ceil(total_files_stats / query_params.per_page) or 1

    return templates.TemplateResponse(
        request=request,
        name="stats.html",
        context={
            "files_stats": files_stats,
            "aggregated_stats": aggregated_stats,
            "total_items": total_files_stats,
            "page": query_params.page,
            "per_page": query_params.per_page,
            "total_pages": total_pages,
            "selection_type": query_params.selection_type,
        },
    )
