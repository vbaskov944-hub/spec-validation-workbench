# Spec Validation Workbench

## Overview

Review an engineering bill of materials before sharing it with another system. Upload CSV or JSON, see which entries passed, and download an audit report that points back to the original rows.

## Features

- Import UTF-8 CSV and JSON from the browser or a multipart REST request.
- Validate required fields, quantities, units, identifiers, and revisions with Pydantic.
- Detect duplicate item/revision pairs. The first valid occurrence is retained.
- Filter and sort accepted records and review each issue separately.
- Export the full validation report as JSON or download a CSV of issues.
- Try both sample formats, and switch between light and dark themes.

## Screenshots

![An imported CSV with accepted records, totals, and individual validation issues](docs/screenshot.jpg)

## Technology Stack

Python 3.12, FastAPI, Pydantic, HTML, CSS, vanilla JavaScript, pytest, Ruff, Docker Compose, and GitHub Actions.

## Architecture

FastAPI serves the browser and the API from one origin. The import endpoint bounds the file size and row count, parses CSV or JSON, validates each record, and returns a report. A malformed document fails the request. A readable document can contain both accepted and rejected rows. The server keeps no import history. The browser holds the current report for filtering, sorting, and download.

## Getting Started

From the repository root:

```sh
docker compose up --build
```

Open [localhost:8101](http://127.0.0.1:8101). Set `APP_PORT` in a local `.env` file to override the published port. The Compose service binds to loopback by default.

For a native run with Python 3.12:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --port 8101
```

## API Documentation

Open [Swagger UI](http://127.0.0.1:8101/docs). The OpenAPI document is at `/openapi.json`.

```sh
curl -fsS -F 'file=@data/demo.csv' http://127.0.0.1:8101/api/reports
curl -fsS -F 'file=@data/demo.json' http://127.0.0.1:8101/api/reports
```

A mixed document returns HTTP 200. This is a reduced example of the JSON shape:

```json
{
  "total": 2,
  "valid": 1,
  "invalid": 1,
  "accepted": [{"row": 2, "item": {"item_code": "AX-010", "title": "Bracket", "quantity": 12, "uom": "ea", "revision": "A1"}}],
  "issues": [{"row": 3, "field": "item_code", "code": "duplicate", "message": "This item and revision already appear in an accepted row."}]
}
```

| Field | Rule |
| --- | --- |
| `item_code` | 2–5 uppercase ASCII letters, a hyphen, and 3–5 digits |
| `title` | 1–100 characters after trimming |
| `quantity` | Integer between 1 and 1,000,000. JSON strings and booleans are rejected. |
| `uom` | `ea`, `m`, `kg`, or `set` |
| `revision` | An uppercase ASCII letter followed by one digit |

CSV requires exactly these five unique headers. CSV issues use the physical line on which a record starts. JSON requires a top-level array and uses one-based item numbers. Extra JSON fields are errors. The service rejects unsupported extensions with 415, unreadable documents with 400, and files over 1 MiB or 5,000 rows with 413.

```sh
printf '{}' | curl -i -F 'file=@-;filename=invalid.json' http://127.0.0.1:8101/api/reports
```

## Testing

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check app tests
python -m ruff format --check app tests
```

CI runs these checks and exercises valid and invalid multipart uploads against the Compose container.

## Project Structure

| Location | Contents |
| --- | --- |
| `app/main.py` | REST endpoint, document parsing, validation, and report schema |
| `app/static/` | Browser interface, sorting, filtering, and exports |
| `data/` | Sample CSV and JSON documents |
| `tests/` | API contract and edge-case tests |
| `docs/` | Screenshot from the running app |

## Synthetic Data Disclaimer

All specifications and examples are synthetic. This independent project demonstrates software engineering skills and contains no employer or customer data or drawings.

## License

[MIT](LICENSE)
