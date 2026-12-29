from fastapi import Response
from pydantic import BaseModel, Field


class Success(BaseModel):
    ok: bool = Field(description="True when the server accepted the request.")


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
