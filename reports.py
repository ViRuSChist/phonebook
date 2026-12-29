import os
from collections import Counter

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# В Docker Compose основной сервис доступен по имени main.
API = os.getenv("MAIN_API", "http://127.0.0.1:8000")
app = FastAPI(title="Отчёты справочника")
# Страница и отчёт открываются на разных портах.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["GET"],
)


class GroupCount(BaseModel):
    id: int
    name: str
    count: int


class ErrorResponse(BaseModel):
    detail: str


@app.get(
    "/api/reports/groups",
    summary="Число контактов в каждой группе, включая пустые",
    responses={
        503: {"model": ErrorResponse, "description": "Ошибка связи с основным сервисом"}
    },
)
def report() -> list[GroupCount]:
    try:
        with httpx.Client(base_url=API, timeout=5, trust_env=False) as client:
            groups = client.get("/api/groups").raise_for_status().json()
            # В отчёт входят все контакты независимо от фильтра в браузере.
            contacts = client.get("/api/contacts").raise_for_status().json()
        # У каждой записи один group_id, поэтому считаем в один проход.
        counts = Counter(item["group_id"] for item in contacts)
        # Идём по группам, чтобы показать и те, у которых нет контактов.
        return [
            GroupCount(id=g["id"], name=g["name"], count=counts[g["id"]])
            for g in groups
        ]
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        raise HTTPException(
            503, "Не удалось получить данные основного сервиса."
        ) from None
