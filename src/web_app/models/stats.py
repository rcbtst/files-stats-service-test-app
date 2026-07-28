from typing import Literal

from pydantic import BaseModel, Field, model_validator


class FilesStatsQueryParams(BaseModel):
    page: int = Field(default=1, ge=1)
    per_page: int = Field(default=10, ge=1, le=100)
    file_ids: list[int] | None = None
    selection_type: Literal["selected", "all"] = Field(default="selected")

    @model_validator(mode="after")
    def validate(self):
        if self.selection_type == "selected" and not self.file_ids:
            raise ValueError("No selected file ids provided")

        if self.selection_type == "all":
            self.file_ids = None

        return self
