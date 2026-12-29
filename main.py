import os
import re
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).resolve().parent
DB = Path(os.getenv("PHONEBOOK_DB", ROOT / "data" / "phonebook.db"))
# SQLite хранит идентификатор в знаковом 64-битном целом.
MAX_ID = 2**63 - 1
RecordId = Annotated[int, Field(gt=0, le=MAX_ID)]


# При поиске сравниваем цифры, а в базе оставляем номер в исходном виде.
def digits(value: str) -> str:
    return re.sub(r"\D", "", value)


@contextmanager
def database():
    conn = sqlite3.connect(DB)
    try:
        conn.row_factory = sqlite3.Row
        # Контроль внешних ключей включается отдельно для каждого соединения.
        conn.execute("PRAGMA foreign_keys=ON")
        # Для поиска по русским именам используем casefold вместо SQLite lower.
        conn.create_function("fold", 1, str.casefold)
        conn.create_function("digits", 1, digits)
        # При исключении контекст соединения откатит изменения.
        with conn:
            yield conn
    finally:
        conn.close()


@asynccontextmanager
async def lifespan(app):
    DB.parent.mkdir(parents=True, exist_ok=True)
    with database() as conn:
        conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        # Не создаём заново группы, удалённые после первого запуска.
        if not conn.execute("PRAGMA user_version").fetchone()[0]:
            for name in ("Семья", "Работа", "Друзья"):
                conn.execute(
                    "INSERT INTO groups(name,name_key) VALUES (?,?)",
                    (name, name.casefold()),
                )
            conn.execute("PRAGMA user_version=1")
    yield


app = FastAPI(title="Телефонный справочник", lifespan=lifespan)


class ErrorResponse(BaseModel):
    detail: str


INVALID = {422: {"model": ErrorResponse, "description": "Ошибка входных данных"}}
MISSING = {404: {"model": ErrorResponse, "description": "Запись не найдена"}}
CONFLICT = {
    409: {"model": ErrorResponse, "description": "Конфликт при изменении группы"}
}


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class GroupInput(Input):
    name: str = Field(min_length=1, max_length=50)


class Group(GroupInput):
    id: int


class GroupSummary(Group):
    total: int


class ContactInput(Input):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=1, max_length=32)
    group_id: RecordId = Field(strict=True)
    email: str = Field(default="", max_length=254)
    note: str = Field(default="", max_length=1000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        if not digits(value) or not re.fullmatch(r"\+?[0-9 ()-]+", value):
            raise ValueError(
                "Введите номер цифрами. Допустимы + в начале, пробелы, скобки и дефисы."
            )
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        if value and not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", value):
            raise ValueError("Проверьте адрес электронной почты.")
        return value


class Contact(ContactInput):
    id: int


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # В форме выводится одна ошибка за раз.
    err = exc.errors()[0]
    field = err["loc"][-1]
    labels = {
        "name": "Имя или название",
        "phone": "Телефон",
        "group_id": "Группа",
        "contact_id": "Контакт",
        "email": "Электронная почта",
        "note": "Примечание",
        "q": "Поиск",
    }
    label = labels.get(field, "Данные запроса")
    message = f"{label} — проверьте формат значения."
    if err["type"] in ("missing", "string_too_short"):
        message = f"{label} — обязательное поле."
    elif err["type"] == "string_too_long":
        message = f"{label} — максимум {err['ctx']['max_length']} символов."
    elif err["type"] == "value_error":
        message = str(err["ctx"]["error"])
    elif field in ("group_id", "contact_id"):
        message = f"{label} — недопустимый идентификатор."
    return JSONResponse({"detail": message}, status_code=422)


# Если RETURNING не вернул строку, записи с таким id нет.
def require(row, entity):
    if row is None:
        raise HTTPException(404, f"{entity} отсутствует в справочнике.")
    return dict(row)


@app.get("/api/groups", summary="Список групп с числом контактов")
def groups() -> list[GroupSummary]:
    with database() as conn:
        # У пустой группы c.id равен NULL, поэтому count(c.id) даёт ноль.
        return [
            dict(row)
            for row in conn.execute("""
            SELECT g.id, g.name, count(c.id) AS total FROM groups g
            LEFT JOIN contacts c ON c.group_id=g.id GROUP BY g.id ORDER BY g.id
        """)
        ]


def save_group(data, group_id=None):
    # Храним написание для вывода и отдельный ключ для проверки совпадений.
    values = (data.name, data.name.casefold())
    with database() as conn:
        try:
            if group_id is None:
                row = conn.execute(
                    "INSERT INTO groups(name,name_key) VALUES (?,?) RETURNING id,name",
                    values,
                )
            else:
                row = conn.execute(
                    "UPDATE groups SET name=?,name_key=? WHERE id=? RETURNING id,name",
                    (*values, group_id),
                )
            return require(row.fetchone(), "Группа")
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Группа с таким названием уже есть.") from None


@app.post(
    "/api/groups",
    status_code=201,
    summary="Создать группу",
    responses=INVALID | CONFLICT,
)
def add_group(data: GroupInput) -> Group:
    return save_group(data)


@app.put(
    "/api/groups/{group_id}",
    summary="Переименовать группу",
    responses=INVALID | CONFLICT | MISSING,
)
def rename_group(group_id: RecordId, data: GroupInput) -> Group:
    return save_group(data, group_id)


@app.delete(
    "/api/groups/{group_id}",
    status_code=204,
    summary="Удалить пустую группу",
    responses=INVALID | CONFLICT | MISSING,
)
def delete_group(group_id: RecordId):
    with database() as conn:
        try:
            require(
                conn.execute(
                    "DELETE FROM groups WHERE id=? RETURNING id", (group_id,)
                ).fetchone(),
                "Группа",
            )
        # При наличии контактов SQLite запрещает удаление группы.
        except sqlite3.IntegrityError:
            raise HTTPException(
                409, "Сначала перенесите контакты в другую группу."
            ) from None


@app.get(
    "/api/contacts",
    summary="Поиск по имени или телефону с фильтром по группе",
    responses=INVALID,
)
def contacts(
    q: str = Query("", max_length=100), group_id: RecordId | None = None
) -> list[Contact]:
    query = q.strip().casefold()
    # В запросе «Иван 2» цифра 2 не должна искать совпадения по телефону.
    number = digits(query) if re.fullmatch(r"[+0-9 ()-]+", query) else ""
    # Условие группы относится сразу к обоим вариантам поиска.
    sql = """SELECT * FROM contacts WHERE
             (instr(fold(name), :q)>0 OR (:num!='' AND instr(digits(phone), :num)>0))"""
    if group_id is not None:
        sql += " AND group_id=:gid"
    with database() as conn:
        return [
            dict(row)
            for row in conn.execute(
                sql + " ORDER BY fold(name),id",
                {"q": query, "num": number, "gid": group_id},
            )
        ]


def save_contact(data, contact_id=None):
    fields = data.model_dump()
    with database() as conn:
        try:
            if contact_id is None:
                row = conn.execute(
                    """INSERT INTO contacts(name,phone,email,note,group_id)
                    VALUES (:name,:phone,:email,:note,:group_id) RETURNING *""",
                    fields,
                )
            else:
                # При переносе меняется group_id, идентификатор контакта сохраняется.
                row = conn.execute(
                    """UPDATE contacts SET name=:name,phone=:phone,
                    email=:email,note=:note,group_id=:group_id WHERE id=:id RETURNING *""",
                    {**fields, "id": contact_id},
                )
            return require(row.fetchone(), "Контакт")
        except sqlite3.IntegrityError:
            raise HTTPException(422, "Выберите существующую группу.") from None


@app.post(
    "/api/contacts", status_code=201, summary="Добавить контакт", responses=INVALID
)
def add_contact(data: ContactInput) -> Contact:
    return save_contact(data)


@app.put(
    "/api/contacts/{contact_id}",
    summary="Изменить контакт или перенести его в другую группу",
    responses=INVALID | MISSING,
)
def edit_contact(contact_id: RecordId, data: ContactInput) -> Contact:
    return save_contact(data, contact_id)


@app.delete(
    "/api/contacts/{contact_id}",
    status_code=204,
    summary="Удалить контакт",
    responses=INVALID | MISSING,
)
def delete_contact(contact_id: RecordId):
    with database() as conn:
        require(
            conn.execute(
                "DELETE FROM contacts WHERE id=? RETURNING id", (contact_id,)
            ).fetchone(),
            "Контакт",
        )


@app.get("/", summary="Открыть справочник", response_class=FileResponse)
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/app.js", summary="Сценарии интерфейса", response_class=FileResponse)
def javascript():
    return FileResponse(ROOT / "app.js", media_type="text/javascript")


@app.get("/style.css", summary="Стили интерфейса", response_class=FileResponse)
def styles():
    return FileResponse(ROOT / "style.css", media_type="text/css")
