import asyncio
from io import BytesIO
from typing import Literal, TypeVar, overload
from zipfile import ZipFile

import httpx
from aiolimiter import AsyncLimiter
from pydantic import BaseModel, Field

from config import settings

PydanticModel = TypeVar("PydanticModel", bound=BaseModel)


class FileNamesData(BaseModel):
    file_names: list[str]


class FileNamesDownloadRequest(BaseModel):
    file_names: list[str] = Field(
        min_length=1, max_length=settings.FILES_API_MAX_DOWNLOAD_CHUNK_SIZE
    )


class FileData(BaseModel):
    file_name: str
    content: str


class FileNamesDownloadResponse(BaseModel):
    data: list[FileData]


class FilesMarkAsDownloadedResponse(BaseModel):
    marked_now: int
    already_marked: int


class FilesApiClient:
    def __init__(
        self,
        base_url: str = settings.FILES_API_BASE_URL,
        candidate_id: str = settings.FILES_API_CANDIDATE_ID,
        limiter_max_rate: int = settings.FILES_API_RATELIMITER_MAX_RATE,
        limiter_time_period: int = settings.FILES_API_RATELIMITER_TIME_PERIOD,
        max_downloads_batch_size: int = settings.FILES_API_MAX_DOWNLOAD_CHUNK_SIZE,
        retries: int = settings.FILES_API_RETRIES,
    ):
        self._base_url = base_url
        self._candidate_id = candidate_id
        self._max_downloads_batch_size = max_downloads_batch_size
        self._client = None
        self._limiter = AsyncLimiter(
            max_rate=limiter_max_rate, time_period=limiter_time_period
        )
        self._retries = retries

    async def __aenter__(self) -> "FilesApiClient":
        self._client = httpx.AsyncClient(
            base_url=self._base_url, headers={"X-Candidate-Id": self._candidate_id}
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self._client.aclose()
        self._client = None

    def _ensure_session(self):
        if self._client is None:
            raise Exception("HTTP session not found")

    @overload
    async def _make_api_request(
        self,
        method: str,
        url: str,
        json: dict | None = None,
        *,
        return_bytes: Literal[True],
    ) -> bytes: ...

    @overload
    async def _make_api_request(
        self,
        method: str,
        url: str,
        ensure_model: type[PydanticModel],
        json: dict | None = None,
    ) -> PydanticModel: ...

    @overload
    async def _make_api_request(
        self,
        method: str,
        url: str,
        json: dict | None = None,
    ) -> dict: ...

    async def _make_api_request(
        self,
        method: str,
        url: str,
        json: dict | None = None,
        ensure_model: type[PydanticModel] | None = None,
        return_bytes: bool = False,
    ) -> dict | bytes | PydanticModel:
        self._ensure_session()

        last_exc = None

        for i in range(self._retries):
            try:
                async with self._limiter:
                    resp = await self._client.request(method, url, json=json)
                    resp.raise_for_status()

                    if return_bytes:
                        return resp.content

                    json_data = resp.json()
                    if ensure_model:
                        json_data = ensure_model.model_validate(json_data)

                    return json_data
            except httpx.HTTPStatusError as e:
                print("HTTP Error", e.response.status_code)
                last_exc = e
                if i < self._retries - 1:
                    retry_after_timeout = e.response.headers.get("Retry-After")
                    if retry_after_timeout:
                        print("Sleeping for ", retry_after_timeout)
                        await asyncio.sleep(float(retry_after_timeout))
            except Exception as e:
                print("General exception", e)
                last_exc = e

        raise last_exc

    def get_max_downloads_batch_size(self) -> int:
        return self._max_downloads_batch_size

    async def get_file_names(self) -> FileNamesData:
        return await self._make_api_request(
            "GET", "/api/files/names", ensure_model=FileNamesData
        )

    async def download_file_names(
        self, request: FileNamesDownloadRequest
    ) -> FileNamesDownloadResponse:
        zip_file_bytes = await self._make_api_request(
            "POST", "/api/files/download", json=request.model_dump(), return_bytes=True
        )

        files_data = []

        with ZipFile(BytesIO(zip_file_bytes)) as zf:
            for file_name in zf.namelist():
                with zf.open(file_name) as f:
                    file_content = f.read().decode("utf-8")
                    files_data.append(
                        FileData(file_name=file_name, content=file_content)
                    )

        return FileNamesDownloadResponse(data=files_data)

    async def mark_file_names_as_downloaded(
        self, request: FileNamesData
    ) -> FilesMarkAsDownloadedResponse:
        return await self._make_api_request(
            "POST",
            "/api/files/downloaded",
            json=request.model_dump(),
            ensure_model=FilesMarkAsDownloadedResponse,
        )
