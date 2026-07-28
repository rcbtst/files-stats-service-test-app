import logging
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, select, update
from sqlalchemy.dialects.sqlite import insert

from src.database import async_session
from src.database.schema import Download, DownloadStatus, File, FileStats

logger = logging.getLogger(__name__)


class DB:
    async def __aenter__(self):
        self.session = async_session()
        await self.session.begin()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                await self.session.commit()
            else:
                logger.warning(
                    f"Rolling back db transaction (Exception: {exc_type} {exc_val})"
                )
                await self.session.rollback()
        finally:
            await self.session.close()

    async def create_new_download(self) -> Download | None:
        return await self.session.scalar(
            insert(Download)
            .values(
                status=DownloadStatus.RUNNING,
                started_at=datetime.now(ZoneInfo("Asia/Novosibirsk")),
            )
            .on_conflict_do_nothing()
            .returning(Download)
        )

    async def get_latest_download(self) -> Download | None:
        return await self.session.scalar(
            select(Download).order_by(Download.started_at.desc()).limit(1)
        )

    async def update_latest_download(
        self,
        new_discovered_files_count: int = 0,
        new_downloaded_files_count: int = 0,
        new_status: DownloadStatus | None = None,
    ) -> None:
        subquery = (
            select(Download.id)
            .order_by(Download.started_at.desc())
            .limit(1)
            .scalar_subquery()
        )

        await self.session.execute(
            update(Download)
            .where(Download.id == subquery)
            .values(
                discovered_files_count=Download.discovered_files_count
                + new_discovered_files_count,
                downloaded_files_count=Download.downloaded_files_count
                + new_downloaded_files_count,
                status=new_status if new_status else Download.status,
            )
        )

    async def add_new_files(self, file_names: list[str]) -> list[str]:
        result = await self.session.scalars(
            insert(File)
            .on_conflict_do_nothing(index_elements=[File.name])
            .returning(File.name),
            [{"name": fname} for fname in file_names],
        )

        return list(result.all())

    async def update_downloaded_files(self, files_data: list[dict[str, str]]) -> None:
        file_names = [d["file_name"] for d in files_data]

        res = await self.session.execute(
            select(File.id, File.name).where(File.name.in_(file_names))
        )
        name_to_id = {name: file_id for file_id, name in res}

        payload = []
        for d in files_data:
            file_id = name_to_id.get(d["file_name"])
            if file_id:
                payload.append(
                    {
                        "id": file_id,
                        "content": d["content"],
                        "downloaded_at": datetime.now(ZoneInfo("Asia/Novosibirsk")),
                    }
                )

        if payload:
            await self.session.execute(
                update(File),
                payload,
                execution_options={"synchronize_session": False},
            )

    async def mark_files_as_downloaded(self, file_names: list[str]) -> None:
        await self.session.execute(
            update(File)
            .where(File.name.in_(file_names))
            .values(marked_as_downloaded=True)
        )

    async def get_downloaded_files(self, offset: int, limit: int) -> list[File]:
        result = await self.session.scalars(
            select(File)
            .where(File.marked_as_downloaded.is_(True))
            .order_by(File.downloaded_at.asc())
            .limit(limit)
            .offset(offset)
        )

        return result.all()

    async def get_downloaded_files_count(self) -> int:
        result = await self.session.scalar(
            select(func.count())
            .select_from(File)
            .where(File.marked_as_downloaded.is_(True))
        )
        return result or 0

    async def get_unprocessed_file_names(self) -> list[str]:
        result = await self.session.scalars(
            select(File.name).where(File.content.is_(None))
        )

        return list(result.all())

    async def get_processed_unmarked_file_names(self) -> list[str]:
        result = await self.session.scalars(
            select(File.name).where(
                and_(File.content.is_not(None), File.marked_as_downloaded.is_(False))
            )
        )

        return list(result.all())

    async def add_files_stats(self, files_stats: dict[str, dict[int, int]]) -> None:
        files_ids_names = await self.session.execute(
            select(File.id, File.name).where(File.name.in_(files_stats.keys()))
        )
        file_name_to_id = {name: file_id for file_id, name in files_ids_names}

        stats_insert_payload = []

        for filename, digits_stats in files_stats.items():
            file_id = file_name_to_id.get(filename)
            if not file_id:
                continue

            for digit, count in digits_stats.items():
                stats_insert_payload.append(
                    {"file_id": file_id, "digit": digit, "count": count}
                )

        if stats_insert_payload:
            await self.session.execute(insert(FileStats), stats_insert_payload)

    async def get_files_stats(
        self, offset: int, limit: int, file_ids: list[int] | None = None
    ) -> list[dict]:
        distinct_files_query = select(FileStats.file_id).distinct()

        if file_ids:
            distinct_files_query = distinct_files_query.where(
                FileStats.file_id.in_(file_ids)
            )

        distinct_files_query = (
            distinct_files_query.order_by(FileStats.file_id).limit(limit).offset(offset)
        )

        page_file_ids_result = await self.session.scalars(distinct_files_query)
        page_file_ids = page_file_ids_result.all()

        if not page_file_ids:
            return []

        query = (
            select(
                FileStats.file_id,
                File.name.label("file_name"),
                FileStats.digit,
                FileStats.count,
            )
            .join(File, File.id == FileStats.file_id)
            .where(FileStats.file_id.in_(page_file_ids))
            .order_by(FileStats.file_id, FileStats.digit)
        )

        result = await self.session.execute(query)
        rows = result.all()

        grouped_data = defaultdict(
            lambda: {
                "file_id": None,
                "file_name": None,
                "stats": {digit: 0 for digit in range(10)},
            }
        )

        for row in rows:
            file_id = row.file_id
            grouped_data[file_id]["file_id"] = file_id
            grouped_data[file_id]["file_name"] = row.file_name
            grouped_data[file_id]["stats"][row.digit] = row.count

        return list(grouped_data.values())

    async def get_aggregated_files_stats(
        self, file_ids: list[int] | None = None
    ) -> dict:
        query = select(FileStats.digit, func.sum(FileStats.count).label("total_count"))

        if file_ids:
            query = query.where(FileStats.file_id.in_(file_ids))

        query = query.group_by(FileStats.digit).order_by(FileStats.digit.asc())

        result = await self.session.execute(query)
        rows = result.all()

        result_stats = {digit: 0 for digit in range(10)}
        for row in rows:
            result_stats[row.digit] = row.total_count

        return result_stats

    async def get_files_stats_count(self, file_ids: list[int] | None = None) -> int:
        query = select(func.count(FileStats.file_id.distinct()))
        if file_ids:
            query = query.where(FileStats.file_id.in_(file_ids))

        result = await self.session.scalar(query)
        return result or 0
