"""Validate one engineering BOM document and return a reproducible report."""

import csv
import io
import json
import re
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("item_code", "title", "quantity", "uom", "revision")
MAX_BYTES = 1_048_576
MAX_ROWS = 5_000
csv.field_size_limit(MAX_BYTES)
app = FastAPI(title="Spec Validation Workbench", version="1.0.0")
app.mount("/assets", StaticFiles(directory=ROOT / "app" / "static"), name="assets")


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    item_code: Annotated[str, Field(pattern=r"^[A-Z]{2,5}-[0-9]{3,5}$")]
    title: Annotated[str, Field(min_length=1, max_length=100)]
    quantity: Annotated[int, Field(strict=True, gt=0, le=1_000_000)]
    uom: Literal["ea", "m", "kg", "set"]
    revision: Annotated[str, Field(pattern=r"^[A-Z][0-9]$")]

    @field_validator("uom", mode="before")
    @classmethod
    def trim_unit(cls, value):
        return value.strip() if isinstance(value, str) else value


class Accepted(BaseModel):
    row: int
    item: Item


class Issue(BaseModel):
    row: int
    field: str
    code: str
    message: str


class Report(BaseModel):
    total: int
    valid: int
    invalid: int
    accepted: list[Accepted]
    issues: list[Issue]


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "app" / "static" / "index.html")


@app.get("/samples/{kind}", include_in_schema=False)
def sample(kind: Literal["csv", "json"]):
    return FileResponse(ROOT / "data" / f"demo.{kind}")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(token):
    raise ValueError(f"{token} is not valid JSON")


def records_for(content, kind):
    if kind == "json":
        records = json.loads(
            content, object_pairs_hook=unique_keys, parse_constant=reject_constant
        )
        if not isinstance(records, list):
            raise ValueError("JSON must contain an array of records.")
        yield from enumerate(records, 1)
        return

    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    headings = [column.strip() for column in next(reader, [])]
    if len(headings) != len(FIELDS) or set(headings) != set(FIELDS):
        raise ValueError(
            "CSV headers must contain item_code, title, quantity, uom, and revision once each."
        )
    while True:
        row_number = reader.line_num + 1
        cells = next(reader, None)
        if cells is None:
            return
        if not cells:
            continue
        if len(cells) != len(headings):
            yield row_number, None
            continue
        record = dict(zip(headings, (cell.strip() for cell in cells), strict=True))
        digits = record["quantity"]
        if re.fullmatch(r"[0-9]{1,7}", digits):
            record["quantity"] = int(digits)
        yield row_number, record


FIELD_MESSAGES = {
    "item_code": "Use 2–5 uppercase letters, a hyphen, and 3–5 digits.",
    "title": "Enter a title of 1–100 characters.",
    "quantity": "Enter an integer from 1 to 1,000,000.",
    "uom": "Use ea, m, kg, or set.",
    "revision": "Use one uppercase letter followed by one digit.",
}


def validate(content, kind):
    accepted, issues = [], []
    seen = set()
    total = 0
    for row, record in records_for(content, kind):
        total += 1
        if total > MAX_ROWS:
            raise HTTPException(
                413, f"Documents can contain at most {MAX_ROWS:,} rows."
            )
        if not isinstance(record, dict):
            message = (
                "Expected the same number of columns as the header."
                if kind == "csv"
                else "Expected a JSON object."
            )
            issues.append(
                Issue(row=row, field="row", code="row_shape", message=message)
            )
            continue
        try:
            item = Item.model_validate(record)
        except ValidationError as error:
            for detail in error.errors():
                field = str(detail["loc"][0])
                code = detail["type"]
                if code == "missing":
                    message = "This field is required."
                elif code == "extra_forbidden":
                    message = "This field is not part of the specification."
                else:
                    message = FIELD_MESSAGES.get(field, "Invalid value.")
                issues.append(Issue(row=row, field=field, code=code, message=message))
            continue

        key = (item.item_code, item.revision)
        if key in seen:
            issues.append(
                Issue(
                    row=row,
                    field="item_code",
                    code="duplicate",
                    message="This item and revision already appear in an accepted row.",
                )
            )
            continue
        seen.add(key)
        accepted.append(Accepted(row=row, item=item))

    return Report(
        total=total,
        valid=len(accepted),
        invalid=total - len(accepted),
        accepted=accepted,
        issues=issues,
    )


@app.post("/api/reports", response_model=Report)
def create_report(file: Annotated[UploadFile, File()]):
    kind = Path(file.filename or "").suffix.lower().removeprefix(".")
    if kind not in {"csv", "json"}:
        raise HTTPException(415, "Choose a .csv or .json file.")
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise HTTPException(413, "Files can be at most 1 MiB.")
    try:
        return validate(content.decode("utf-8-sig"), kind)
    except UnicodeDecodeError as error:
        raise HTTPException(400, "The file must use UTF-8 encoding.") from error
    except (ValueError, csv.Error, RecursionError) as error:
        raise HTTPException(
            400, f"Cannot read the document: {str(error)[:200]}"
        ) from error
