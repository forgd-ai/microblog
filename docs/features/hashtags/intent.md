# Hashtags: intent

Status: approved by the tech lead. Nothing is built yet. Slice 1 (phase 1) is built first; slice 2 (phase 2) follows later. The design is in [spec.md](spec.md).

## Problem

A post is a plain 140-character string. Readers can't group posts by topic or find posts about one subject. Writers who type `#flask` get no effect from it.

## Outcome

**Phase 1 (slice 1, built first)**

1. When a `Post` is saved, its hashtags are extracted from `body`. A hashtag is a `#` followed by letters, digits or underscores. Each is stored lower-case, without the `#`.
2. Tag names match case-insensitively, so `#Flask` and `#flask` are one tag.
3. `GET /api/tags/<name>/posts` returns the posts with that tag as JSON. It uses the same token auth, pagination and error format as the users API.
4. The schema change ships as an Alembic migration.

**Phase 2 (slice 2, deferred to a later session)**

5. `#tags` in rendered posts become links.
6. `/tag/<name>` lists the posts with that tag in the web app.

**Out of scope:** a trending-tags box, editing posts (so no re-parsing of tags when a body changes), and backfilling tags for existing posts.

## What exists today

Facts from reading the code on the `hashtags` branch.

**Posts**
- `Post` is at `app/models.py:287`. `body` is `sa.String(140)` (`app/models.py:290`) and is the only searchable field (`app/models.py:288`).
- Posts are created in exactly one place: `main.index` builds `Post(body=..., author=current_user, language=...)` and commits (`app/main/routes.py:35`). The form allows 1 to 140 characters (`app/main/forms.py`, `PostForm`).
- No route edits or deletes a post. The only edit route is `edit_profile` (`app/main/routes.py:99`).
- The API has no endpoint that creates a post.

**Hooks and patterns to reuse**
- `SearchableMixin` hooks session `before_commit` and `after_commit` to react to saved objects (`app/models.py:11-50`). It is the existing model-level "on save" mechanism.
- `followers` is the existing many-to-many association table (`app/models.py:88`).

**Rendering**
- `_post.html:17` renders `<span id="post{{ post.id }}">{{ post.body }}</span>` as escaped text.
- The Translate link reads that span's `innerText` and writes the result to a separate `translation` span (`app/templates/base.html:98-111`).

**API**
- The blueprint is `app/api/__init__.py:3`. Modules are imported at `app/api/__init__.py:5`. It is mounted at `/api` (`app/__init__.py:83-84`).
- `users.py` is the pattern to copy. Each route has `@token_auth.login_required`. Collections read `page` and `per_page` (default 10, capped at 100) and return `to_collection_dict(...)` (`app/api/users.py:16-22`). Nested routes pass the route's own id through as a kwarg (`app/api/users.py:25-32`).
- `to_collection_dict` is at `app/models.py:65-85`. `PaginatedAPIMixin` is applied only to `User` (`app/models.py:63`).
- Errors are `{'error': <status text>, 'message'?}`. `HTTPException` is turned into JSON by `app/api/errors.py:17-19`. `error_response` and `bad_request` are at `app/api/errors.py:6-14`.

**Web**
- All post-listing routes are `@login_required`. `explore` (`app/main/routes.py:55`) is the closest model for `/tag/<name>`. It paginates with `POSTS_PER_PAGE` (25, `config.py:25`).

**Migrations**
- There are 10 Alembic revisions in `migrations/versions/`. The newest is `834b1a697901` (user tokens), which chains from `c81bac34faab`.

## Baseline issues

Gaps that affect how this feature is built or verified, found before any change.

- `Post` has no `to_dict()`, and `PaginatedAPIMixin` is only on `User`. The tag endpoint has no post JSON shape to return yet.
- There are no API tests, and no tests of post creation. `tests.py` has `UserModelCase` and `ProxyPrefixCase` only (9 tests). The `ProxyPrefixCase` setup is the template for new client tests.
- Existing posts in `app.db` have no tags, and nothing populates them. If tags should apply to old posts, a backfill is needed.
- Python 3.15 and unpinned dependencies (see `CLAUDE.md`). All 9 tests pass today (`venv/bin/python -m unittest tests`).

## Affected users and systems

- **Post authors.** Their post text is parsed on save.
- **Readers.** They get tag links and tag pages in phase 2.
- **API clients** with a bearer token. They get a new read-only endpoint.
- **Database.** There is a new migration, and `flask db upgrade` runs on boot via `boot.sh` and the `Procfile`.
- **Search.** Elasticsearch indexing of `body` is unchanged. It silently no-ops when `ELASTICSEARCH_URL` is unset, which is the default.
- **Translation.** Tag links must not break the Translate feature (see constraints).

## Constraints

- Follow the API conventions in `CLAUDE.md`. The new route goes in a new module under `app/api/`, registered in the import at `app/api/__init__.py:5`.
- Use SQLAlchemy 2.x typed style (`so.Mapped`, `sa.select`), as the models already do.
- Any schema change needs an Alembic migration.
- Tags are stored lower-case, so lookups lower-case the requested name.
- Keep `AbsproxyPrefix` working (`app/__init__.py`, `ProxyPrefixCase`). Tag links in phase 2 must be built with `url_for`.
- Phase 2 must keep post bodies escaped (no raw HTML from user text). The Translate JavaScript reads the span's `innerText`, so link markup inside it is safe, but this should be checked when phase 2 is built.
- No trending-tags box.

## Open questions

All resolved by the tech lead. Where a proposed default was accepted, it is recorded here and detailed in [spec.md](spec.md).

1. **Post JSON shape.** Fields are `id`, `body`, `timestamp`, `language`, `tags`, `user_id` and `_links.author`. `Post` gains `PaginatedAPIMixin` and `to_dict()`.
2. **Unknown tag.** Returns 404, not an empty collection.
3. **Ordering.** Newest first (timestamp descending, then id descending).
4. **Which characters count.** Unicode letters, digits and `_`. Digits-only tags count. A `#` in the middle of a word (`foo#bar`) is not a tag. A URL fragment such as `http://x/#top` does produce a tag, and that is accepted.
5. **Duplicates and length.** A tag repeated in one post is stored once. The maximum is 64 characters, and a longer tag is ignored, not truncated.
6. **Existing posts.** No backfill. Old posts stay untagged until a later slice covers it.
7. **Where extraction runs.** A session `before_flush` listener on new posts, so any future create path is covered. Editing posts is out of scope, so there is no re-sync on edit.
8. **Storage design.** A `tag` table plus a `post_tag` association table, following the `followers` pattern.
9. **Phase 2 auth.** `/tag/<name>` is `@login_required`, like `explore`.
