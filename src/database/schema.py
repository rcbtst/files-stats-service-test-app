from datetime import datetime
from enum import StrEnum
from typing import Optional

from sqlalchemy import Enum as SQL_Enum
from sqlalchemy import ForeignKey, Index, String, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class IdMixin:
    id: Mapped[int] = mapped_column(primary_key=True)


class DownloadStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Download(IdMixin, Base):
    __tablename__ = "downloads"

    discovered_files_count: Mapped[int] = mapped_column(server_default=text("0"))
    downloaded_files_count: Mapped[int] = mapped_column(server_default=text("0"))
    status: Mapped[DownloadStatus] = mapped_column(
        SQL_Enum(DownloadStatus, create_constraint=True, name="download_status_enum"),
        server_default=DownloadStatus.RUNNING.name,
    )
    started_at: Mapped[datetime]

    __table_args__ = (
        Index(
            "uq_downloads_running_status",
            "status",
            unique=True,
            sqlite_where=status == DownloadStatus.RUNNING,
        ),
    )


class File(IdMixin, Base):
    __tablename__ = "files"

    name: Mapped[str] = mapped_column(String(255), unique=True)
    content: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    downloaded_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    marked_as_downloaded: Mapped[bool] = mapped_column(server_default=text("false"))

    __table_args__ = (Index("idx_files_downloaded_at", "downloaded_at"),)


class FileStats(IdMixin, Base):
    __tablename__ = "files_stats"

    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    digit: Mapped[int]
    count: Mapped[int] = mapped_column(server_default=text("0"))

    __table_args__ = (Index("idx_files_stats_file_id_digit", "file_id", "digit"),)
