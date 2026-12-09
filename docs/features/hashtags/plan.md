# Hashtags, slice 1: implementation plan

## Context

Slice 1 of `docs/features/hashtags/spec.md`: parse hashtags, store them when a post is saved, and serve `GET /api/tags/<name>/posts`. Slice 2 (web links, `/tag/<name>` page) is out of scope. Tests come first, as asked. Run tests with `venv/bin/python -m unittest tests` from `microblog/`.

## Steps (test-first order)

### 1. Parser: tests, then `app/hashtags.py`
- Tests first, in `tests.py`, class `HashtagParserCase` (pure function, no app context). Asked-for cases:
  - `"I like #Python and #python_3"` returns `["python", "python_3"]`.
  - `"#a #A #b"` (a repeated tag) returns `["a", "b"]`, each stored once.
  - Text with no tags returns `[]`.
  - Also the spec's other parser cases (criteria 3 to 6: digits-only, `"#"`, `"foo#bar"`, `"(#x), #y."`, the 64/65-character limit, `#café`).
- Implementation (`app/hashtags.py`, no Flask or DB imports):
  - A compiled regex `(?<!\w)#(\w+)`.
  - A `parse_tags(text)` function that lower-cases matches, drops any over 64 characters, and de-duplicates in order of first appearance.
  - Naming: your request says `parse_tags`; the spec's criteria call it `extract`. I'll use `parse_tags` and add no alias, since the spec's examples are the same function under another name. Say if you want `extract` instead.
  - Match spans are exposed for slice 2 via a small helper such as `iter_tags(text)`, which `parse_tags` builds on.

### 2. Storage on save: tests, then models and migration
- Tests first, `TagStorageCase` (in-memory DB, `ProxyPrefixCase`-style setup): `"#Flask #flask"` gives one `tag` row and one `post_tag` row, two posts share one `tag` row, a post with no tags creates no rows, and a duplicate `Tag(name='flask')` raises `IntegrityError`.
- `app/models.py`:
  - `post_tag` association table, following the `followers` pattern. Composite PK `(post_id, tag_id)` and an index on `tag_id`.
  - `Tag` model: `id`, `name` `String(64)` with a unique index, and a write-only `posts` relationship.
  - `Post.tags`: many-to-many, `lazy='selectin'`.
  - A session `before_flush` listener registered with `db.event.listen(db.session, ...)`, as the `SearchableMixin` hooks are. For each new `Post` in `session.new` it runs `parse_tags(body)` and gets or creates each `Tag` under `session.no_autoflush`. It then sets `post.tags`. New posts only, no re-sync on edit.
- `migrations/versions/<rev>_tags.py`: `down_revision = '834b1a697901'`. I checked the chain in `migrations/versions/`: `834b1a697901` (user tokens) is the current head, so the spec is correct. `upgrade` creates `tag`, `post_tag` and their indexes; `downgrade` drops them; no backfill.

### 3. API: tests first, then endpoint
- Tests first, `TagApiCase` in `tests.py`, using `ProxyPrefixCase` setup plus a bearer token from `get_token()`:
  - Test 1: a user with a token posts `"#Python"`. `GET /api/tags/python/posts` with the Flask test client returns 200 and that post in `items`, and `_meta` equals the users API shape, `{page: 1, per_page: 10, total_pages: 1, total_items: 1}`.
  - Test 2: the same call without a token returns 401 with `{"error": "Unauthorized"}`.
  - The other API criteria (12 to 19: case-insensitive name, 404s, per_page clamp, paging links, item keys) are slice 1 and come along in `TagApiCase`. They are beyond the two tests you named; trim them if you want only those two.
- `app/models.py`: `Post` gains `PaginatedAPIMixin` and `to_dict()` returning `id, body, timestamp` (UTC ISO, same as `User.to_dict` `last_seen`), `language`, `tags` (sorted), `user_id`, `_links.author`.
- `app/api/tags.py` (new), following the CLAUDE.md API conventions:
  - `@bp.route('/tags/<name>/posts')` with `@token_auth.login_required`.
  - Lower-case the name. A name not matching `\w{1,64}`, or no tag with that name, returns 404 via `abort(404)`.
  - Read `page` (default 1) and `per_page` (default 10, `min(..., 100)`).
  - Return `Post.to_collection_dict(query, page, per_page, 'api.get_tag_posts', name=name)`, with the query ordered by `Post.timestamp.desc(), Post.id.desc()`.
- `app/api/__init__.py`: add `tags` to the module import line.

## Verification
- `venv/bin/python -m unittest tests` passes: existing cases plus the new ones. Each new test is run red before its implementation.
- Criterion 11 by hand against a scratch DB: `flask db upgrade`, `flask db downgrade -1`, and `flask db migrate` reports no differences. Record the output in the PR description.

## Scope check

| File | Touched | In slice 1's list in spec.md? |
|---|---|---|
| `app/hashtags.py` (new) | yes | yes |
| `app/models.py` | yes | yes |
| `migrations/versions/<rev>_tags.py` (new) | yes | yes |
| `app/api/tags.py` (new) | yes | yes |
| `app/api/__init__.py` | yes | yes |
| `tests.py` | yes | yes |
| `docs/features/hashtags/plan.md` (new) | this plan only | **no.** It is not in the list. It is the deliverable you asked for, written once on approval, and is not part of the slice 1 code PR. |

No other file outside the list is needed. `app/__init__.py` and the templates are slice 2 and stay untouched.
