import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import MAX_BYTES, app

client = TestClient(app)
DATA = Path(__file__).resolve().parents[1] / "data"
VALID = {
    "item_code": "AX-010",
    "title": "Bracket",
    "quantity": 12,
    "uom": "ea",
    "revision": "A1",
}


def upload(name, payload):
    return client.post("/api/reports", files={"file": (name, payload)})


@pytest.mark.parametrize(("kind", "counts"), [("csv", (10, 7, 3)), ("json", (5, 3, 2))])
def test_sample(kind, counts):
    filename = f"demo.{kind}"
    response = upload(filename, (DATA / filename).read_bytes())
    assert response.status_code == 200
    report = response.json()
    assert tuple(report[key] for key in ("total", "valid", "invalid")) == counts
    assert any(issue["code"] == "duplicate" for issue in report["issues"])


def test_revisions_and_recovery_after_invalid_row():
    payload = [
        {**VALID, "quantity": 0},
        VALID,
        {**VALID, "revision": "B0"},
        {**VALID, "title": "Another title"},
    ]
    report = upload("bom.json", json.dumps(payload)).json()
    assert [row["row"] for row in report["accepted"]] == [2, 3]
    assert [issue["row"] for issue in report["issues"]] == [1, 4]
    assert report["accepted"][0]["item"]["title"] == "Bracket"


@pytest.mark.parametrize("value", [True, 1.5, "12", 0, -2, 1_000_001])
def test_json_quantity_is_strict(value):
    report = upload("bom.json", json.dumps([{**VALID, "quantity": value}])).json()
    assert report["invalid"] == 1
    assert report["issues"][0]["field"] == "quantity"


def test_multiline_csv_uses_physical_line_numbers():
    payload = 'item_code,title,quantity,uom,revision\r\nAX-010,"Double\r\nline",2,ea,A1\r\nBX-011,Fixture,0,ea,A1\r\n'
    response = upload("bom.csv", payload)
    assert response.status_code == 200
    assert response.json()["accepted"][0]["row"] == 2
    assert response.json()["issues"][0]["row"] == 4


@pytest.mark.parametrize(
    ("name", "payload", "status"),
    [
        ("bom.csv", b"part,name\na,b", 400),
        ("bom.csv", b"\xff", 400),
        ("bom.json", b'{"a":1}', 400),
        ("bom.json", b'[{"a":1,"a":2}]', 400),
        ("bom.json", b"[NaN]", 400),
        ("bom.json", b"[" + b"{}," * 5000 + b"{}]", 413),
        ("bom.csv", b"x" * (MAX_BYTES + 1), 413),
        ("bom.txt", b"hello", 415),
    ],
)
def test_document_errors(name, payload, status):
    assert upload(name, payload).status_code == status


def test_page_and_public_contract():
    assert "Spec Validation Workbench" in client.get("/").text
    assert "/api/reports" in client.get("/openapi.json").json()["paths"]
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/samples/json").status_code == 200
