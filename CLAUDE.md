# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Microblog: Miguel Grinberg's Flask Mega-Tutorial app (2024 edition). The repo root for the app is this `microblog/` directory; run all commands from here.

## Commands

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
flask db upgrade                      # apply migrations (SQLite app.db by default)
flask run                             # port 5001, debug on (set in .flaskenv)
python -m unittest tests              # all tests
python -m unittest tests.UserModelCase.test_follow   # single test
flask translate init <lang> | update | compile       # Babel i18n (en, es)
rq worker microblog-tasks             # background worker (needs Redis)
```

There is no linter configured. `tests.py` is a single file at the project root using `unittest` and an in-memory SQLite `TestConfig`.

## Architecture

- **App factory** (`app/__init__.py`): `create_app(config_class)` wires extensions (SQLAlchemy, Migrate, Login, Mail, Moment, Babel), optional Elasticsearch, Redis and an RQ queue (`app.task_queue`, queue name `microblog-tasks`), then registers blueprints: `errors`, `auth` (`/auth`), `main`, `cli` (translate commands), `api` (`/api`, token auth). `microblog.py` is the `FLASK_APP` entry point and defines the shell context.
- **Config** (`config.py`): everything comes from env vars (optionally `.env`). Defaults: SQLite `app.db`, `REDIS_URL=redis://`. `ELASTICSEARCH_URL` unset means search silently no-ops (`app/search.py` returns empty results), so the app and tests run without Elasticsearch.
- **`AbsproxyPrefix` WSGI middleware** (`app/__init__.py`): this checkout is served behind code-server's `/absproxy/<port>/` proxy. It moves that prefix from `PATH_INFO` into `SCRIPT_NAME` so routing and `url_for()` work; plain requests are untouched. Covered by `ProxyPrefixCase` in `tests.py`. Keep it when changing app wiring.
- **Models** (`app/models.py`): SQLAlchemy 2.x typed style (`so.Mapped`, `db.session.scalars(sa.select(...))`). `SearchableMixin` (on `Post`) hooks session `before_commit`/`after_commit` events to keep the Elasticsearch index in sync. `PaginatedAPIMixin` backs the API collections. `User` also carries API bearer-token logic (`get_token`/`check_token`) and JWT password-reset tokens.
- **Background tasks** (`app/tasks.py`): RQ jobs run in a separate worker process and build their own `create_app()` context. `export_posts` reports progress through `Task` rows and `Notification`s.
- **Migrations**: Alembic via Flask-Migrate in `migrations/versions/`. Schema changes need a migration; `boot.sh` and the `Procfile` run `flask db upgrade` on start.
- **Deployment**: `Dockerfile` + `boot.sh` (gunicorn on :5000), `Procfile` (Heroku-style web/worker), and `deployment/` (nginx, supervisor configs).

## API conventions

- **Routes and registration:** routes go in a module under `app/api/` using `@bp.route` on the shared `api` blueprint (`app/api/__init__.py:3`). Add the module to the import at `app/api/__init__.py:5`; the blueprint is mounted at `/api` in `app/__init__.py:83-84`.
- **Auth:** every route takes `@token_auth.login_required` (`app/api/users.py:11,17,26,36,65`; `app/api/auth.py:23-25`). Exceptions: `POST /api/users` is open for sign-up (`users.py:45-46`), and `POST /api/tokens` uses `basic_auth` to issue a token (`tokens.py:6-7`). `update_user` also aborts 403 unless the token's user is the target (`users.py:67-68`).
- **Collections:** read `page` (default 1) and `per_page` (default 10, capped with `min(..., 100)`), then return `Model.to_collection_dict(query, page, per_page, endpoint, **url_kwargs)` (`users.py:19-22`). It returns `items`, `_meta` and `_links` (`app/models.py:65-85`). Pass the route's own `id` through as a kwarg for nested routes (`users.py:31-32`).
- **Single item:** load with `db.get_or_404(Model, id)` and return `.to_dict()` (`users.py:13`). A created item returns `to_dict(), 201` plus a `Location` header from `url_for` (`users.py:60-61`).
- **Errors:** return `bad_request(message)` for 400s (`users.py:49`). Use `error_response(status, message=None)` for others (`app/api/errors.py:6-10`) and `abort(code)` for the rest. The blueprint's `HTTPException` handler turns those into JSON (`errors.py:17-19`), and both auth error handlers use it (`auth.py:18-20,28-30`). The body is `{'error': <status text>, 'message'?: ...}`.
- **Tests:** `tests.py` has no API tests yet. The only client-based setup is `ProxyPrefixCase`: `create_app(TestConfig)` (in-memory SQLite, no Elasticsearch; `tests.py:11-14`), push the app context, `db.create_all()`, `self.client = self.app.test_client()`, and `db.session.remove()`, `db.drop_all()` and context pop in `tearDown` (`tests.py:106-116`). Copy that for API tests; send `Authorization: Bearer <token>` after creating a user and calling `get_token()`.
- **Running tests:** use the venv's Python: `venv/bin/python -m unittest tests` on macOS, `venv\Scripts\python -m unittest tests` on Windows.

## legacy_db/

Lab material for a stored-procedure migration exercise (`procs/dbo.usp_SyncUserProfiles.sql`, `schema.sql`, JSON fixtures). Nothing there runs or connects to a database; it is separate from the Flask app. See `legacy_db/README.md` for the fixture format.

## Environment notes

- `legacy_db/README.md` says Python 3.11 is enough for the exercise; the original setup used `python3.12`. The venv here currently uses Python 3.15, and the unpinned `requirements.txt` resolved to current releases (Flask 3.1, SQLAlchemy 2.1) with all tests passing.
