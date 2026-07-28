import asyncio
from itertools import batched

from src.database.crud import DB
from src.database.schema import DownloadStatus
from src.external_apis.files_api_client import (
    FileNamesData,
    FileNamesDownloadRequest,
    FilesApiClient,
)
from src.utils.stats import calculate_digits_stats

download_task_lock = asyncio.Lock()


async def start_download_task():
    async with download_task_lock:
        try:
            async with FilesApiClient() as api_client:
                async with DB() as db:
                    latest_download = await db.get_latest_download()
                    if (
                        not latest_download
                        or latest_download.status != DownloadStatus.RUNNING
                    ):
                        return

                    unmarked_filenames = await db.get_processed_unmarked_file_names()
                    unprocessed_filenames = await db.get_unprocessed_file_names()

                if unmarked_filenames:
                    await mark_filenames_as_downloaded(unmarked_filenames, api_client)

                if unprocessed_filenames:
                    await process_batch_downloads(unprocessed_filenames, api_client)
                    await mark_filenames_as_downloaded(
                        unprocessed_filenames, api_client
                    )

                while True:
                    new_files_response = await api_client.get_file_names()
                    if not new_files_response.file_names:
                        break

                    async with DB() as db:
                        added_file_names = await db.add_new_files(
                            new_files_response.file_names
                        )
                        if added_file_names:
                            await db.update_latest_download(
                                new_discovered_files_count=len(added_file_names)
                            )

                    await process_batch_downloads(added_file_names, api_client)
                    await mark_filenames_as_downloaded(
                        new_files_response.file_names, api_client
                    )

            async with DB() as db:
                await db.update_latest_download(new_status=DownloadStatus.COMPLETED)

        except Exception:
            async with DB() as db:
                await db.update_latest_download(new_status=DownloadStatus.FAILED)


async def mark_filenames_as_downloaded(
    filenames: list[str], api_client: FilesApiClient
) -> None:
    if filenames:
        await api_client.mark_file_names_as_downloaded(
            FileNamesData(file_names=filenames)
        )
        async with DB() as db:
            await db.mark_files_as_downloaded(filenames)


async def process_batch_downloads(
    filenames: list[str], api_client: FilesApiClient
) -> None:
    for file_names_chunk in batched(
        filenames, api_client.get_max_downloads_batch_size()
    ):
        download_files_response = await api_client.download_file_names(
            FileNamesDownloadRequest(file_names=list(file_names_chunk))
        )

        downloaded_files_stats = {}
        for download_file_data in download_files_response.data:
            downloaded_files_stats[download_file_data.file_name] = (
                calculate_digits_stats(download_file_data.content)
            )

        async with DB() as db:
            await db.update_downloaded_files(
                [
                    downloaded_file_data.model_dump()
                    for downloaded_file_data in download_files_response.data
                ]
            )
            await db.add_files_stats(downloaded_files_stats)
            await db.update_latest_download(
                new_downloaded_files_count=len(download_files_response.data)
            )
