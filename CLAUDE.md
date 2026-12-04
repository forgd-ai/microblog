# CLAUDE.md

Microblog is the Flask app from Miguel Grinberg's Flask Mega-Tutorial (2024 edition), served on port 5001.

## Commands
- Set up: `python3 -m venv venv`, then install `requirements.txt` with the venv's pip, then `flask db upgrade`.
- Run the app: `flask run` (port 5001, from `.flaskenv`).
- Tests run with the venv's Python: `venv/bin/python -m unittest tests` on macOS, `venv\Scripts\python -m unittest tests` on Windows. Tests use in-memory SQLite and no Elasticsearch (`TestConfig`, `tests.py:9`).
- New migration: `flask db migrate -m "<what>"`, then check the file in `migrations/versions/`. Migrations run in batch mode for SQLite.

## Layout
- `app/__init__.py`: the app factory `create_app`, which registers the blueprints.
- `app/models.py`: SQLAlchemy models (`User`, `Post`, `Message`, `Notification`, `Task`).
- `app/main/`, `app/auth/`, `app/errors/`: web routes. `app/api/`: the JSON API.
- `legacy_db/`: a stored procedure from the old system, with its tables and recorded runs. Nothing in it runs.

## API conventions
- Routes go on the `api` blueprint (`bp`, `app/api/__init__.py:3`), in a module under `app/api/` that is added to the import line at `app/api/__init__.py:5`. The blueprint is mounted at `/api` (`app/__init__.py:84`).
- Every route has `@token_auth.login_required` (`app/api/users.py:11`). Exceptions: sign-up, `POST /api/users`, has no auth, and `POST /api/tokens` uses `@basic_auth.login_required` (`app/api/tokens.py:7`).
- Collections read `page` and `per_page` from `request.args`, cap `per_page` with `min(..., 100)`, and return `Model.to_collection_dict(query, page, per_page, 'api.<endpoint>', **url_args)` (`app/api/users.py:19-22`, `app/models.py:65`).
- A single item returns `db.get_or_404(Model, id).to_dict()` (`app/api/users.py:13`).
- Errors go through `bad_request(message)` for a 400 or `error_response(status, message)` for any other status (`app/api/errors.py:6-14`). An uncaught `HTTPException` becomes a JSON error (`app/api/errors.py:17-19`).
- API tests are `unittest.TestCase` classes in `tests.py`. `setUp` calls `create_app(TestConfig)`, pushes an app context, runs `db.create_all()` and uses `self.app.test_client()`; `tearDown` undoes them. See `ProxyPrefixCase` (`tests.py:105-116`).
