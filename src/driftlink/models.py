"""Request bodies accepted by the API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, HttpUrl


class CreateLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # HttpUrl accepts only http and https, so javascript: and data: URLs
    # never become redirect targets.
    url: HttpUrl
