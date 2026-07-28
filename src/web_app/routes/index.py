from fastapi import APIRouter, Request

from src.web_app.templates import templates

router = APIRouter(include_in_schema=False)


@router.get("/")
async def get_index_page(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")
