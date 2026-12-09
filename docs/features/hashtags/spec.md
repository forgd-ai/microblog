# Hashtags: spec

Status: approved by the tech lead. All proposed defaults are accepted (see Flagged concerns). Slice 1 is built first; slice 2 is deferred to a later session. Builds on [intent.md](intent.md). The API follows the conventions in `CLAUDE.md`, so they are not repeated here.

## Data model

Two new tables. Nothing about `post` changes, so the migration only adds.

| Table | Columns | Constraints |
|---|---|---|
| `tag` | `id` int PK, `name` varchar(64) | unique index on `name` |
| `post_tag` | `post_id` FK `post.id`, `tag_id` FK `tag.id` | composite PK `(post_id, tag_id)`, index on `tag_id` |

- `tag.name` is stored lower-case, without the `#`. It is the only canonical form.
- `post_tag` follows the `followers` association-table pattern.
- `Post.tags` is a plain many-to-many `relationship` with `lazy='selectin'`, not `WriteOnlyMapped`. A post holds at most 70 tags (a 140-character body, two characters each), so loading them with the post is cheap. It also lets the post JSON list its tags without an N+1 query.
- `Tag` has a `posts` relationship. It is write-only, because a tag's post count is unbounded.

**Extraction.** A `before_flush` listener on the session, registered the same way as the `SearchableMixin` hooks, handles each new `Post`. It works in three steps:
1. Parse `body`.
2. Get or create each `Tag` row, under `session.no_autoflush`.
3. Set `post.tags` to match.

Because it hooks the session rather than `main.index`, any future create path (an API create, for example) is tagged without a change. It acts on new posts only. Editing posts is out of scope, so a changed body is not re-parsed.

**Parser** (`app/hashtags.py`, a pure function with no Flask or DB imports):
- A tag is `#` followed by one or more word characters (`\w`, so letters, digits and `_`).
- The `#` must be at the start of the text or preceded by a non-word character.
- Matches are lower-cased, de-duplicated in order of first appearance, and a match longer than 64 characters is ignored.
- It also exposes the match spans, which slice 2 uses to render links.

**Migration.** One new revision with `down_revision = '834b1a697901'`. `upgrade` creates `tag`, `post_tag` and their indexes. `downgrade` drops them. It does not backfill existing posts.

## API contract

`GET /api/tags/<name>/posts`, protected by `@token_auth.login_required`, in a new `app/api/tags.py`.

- `<name>` is lower-cased before lookup, so `FLASK` and `flask` return the same result. A name that doesn't match `\w{1,64}` returns 404.
- Query params are `page` (default 1) and `per_page` (default 10, capped at 100).
- Ordering is `Post.timestamp` descending, then `Post.id` descending.

**200 response**
```json
{
  "items": [
    {
      "id": 42,
      "body": "Shipping #Flask today",
      "timestamp": "2026-12-08T10:15:00+00:00",
      "language": "en",
      "tags": ["flask"],
      "user_id": 7,
      "_links": { "author": "/api/users/7" }
    }
  ],
  "_meta": { "page": 1, "per_page": 10, "total_pages": 1, "total_items": 1 },
  "_links": {
    "self": "/api/tags/flask/posts?page=1&per_page=10",
    "next": null,
    "prev": null
  }
}
```

- `tags` is sorted alphabetically. `timestamp` is ISO 8601 in UTC, formatted the way `User.to_dict` formats `last_seen`.
- `_links.self`, `next` and `prev` always use the lower-case name.
- `Post` gains `PaginatedAPIMixin` and a `to_dict()` that produces the item shape above. `language` may be `null` or an empty string, as stored.

**Errors** use the standard `{"error": <status text>, "message"?}` body:

| Status | When |
|---|---|
| 401 | missing or invalid token |
| 404 | no tag by that name, or an invalid name |

## Out of scope

- A trending-tags box.
- Following tags, tag search or autocomplete, and tag renaming or merging.
- Editing posts, including re-parsing tags when a body changes. Creating or deleting posts through the API is also out, as is any post edit or delete UI.
- Backfilling tags for posts that already exist.
- Indexing tags in Elasticsearch.
- Spanish translations of new UI strings. New strings are wrapped in `_()`, but `translations/es` is not updated.

## Slices

Each slice is one pull request. Run tests with `venv/bin/python -m unittest tests`.

### Slice 1: parser, tag storage on save, API endpoint (build today)

May touch:
- `app/hashtags.py` (new)
- `app/models.py`
- `migrations/versions/<new revision>.py` (new)
- `app/api/tags.py` (new)
- `app/api/__init__.py`
- `tests.py`

Tests that prove it, all new in `tests.py`:
- `HashtagParserCase`: pure-function cases for criteria 1 to 6.
- `TagStorageCase`: in-memory DB cases for criteria 7 to 10.
- `TagApiCase`: client cases for criteria 12 to 19, with the `ProxyPrefixCase` setup and a bearer token from `get_token()`.
- Criterion 11 is checked by running the migration commands by hand against a scratch DB. The PR description records the output.

### Slice 2: web links and `/tag/<name>` page (deferred to a later session)

Depends on slice 1. May touch:
- `app/hashtags.py` (adds a render helper)
- `app/__init__.py` (registers a Jinja filter only)
- `app/main/routes.py`
- `app/templates/_post.html`
- `app/templates/tag.html` (new)
- `tests.py`

Tests that prove it, all new in `tests.py`:
- `TagLinkRenderCase`: criteria 20 to 22.
- `TagPageCase`: criteria 23 to 26. It logs in through the test client with CSRF disabled in the test config.

## Acceptance criteria

Criteria 1 to 19 belong to slice 1 and 20 to 26 to slice 2.

**Parser**
1. `extract("Hello #Flask")` returns `["flask"]`.
2. `extract("#a #A #b")` returns `["a", "b"]`. Duplicates collapse, and order is first appearance.
3. `extract("#py_3 #2024")` returns `["py_3", "2024"]`. Digits-only tags are tags.
4. These return no tags: `"#"`, `"# x"`, `"##"`, `"foo#bar"`. Trailing punctuation is excluded, so `"(#x), #y."` returns `["x", "y"]`.
5. A tag of 65 characters is ignored. A tag of 64 characters is kept.
6. `extract("#café")` returns `["café"]`.

**Storage**
7. Saving a post with body `"#Flask #flask"` creates one `tag` row named `flask` and one `post_tag` row.
8. Two posts that both use `#flask` share one `tag` row.
9. A post with no hashtags creates no `tag` or `post_tag` rows.
10. Inserting a second `Tag(name='flask')` raises `IntegrityError`.
11. On a fresh DB, `flask db upgrade` then `flask db downgrade -1` both succeed. On a DB that already holds posts, upgrade leaves them with zero tags. `flask db migrate` reports no differences between the models and the migrations.

**API**
12. Without a token, the endpoint returns 401 with `{"error": "Unauthorized"}`.
13. For a tag with posts, it returns 200 with `items`, `_meta` and `_links`. It contains only posts with that tag, newest first.
14. `/api/tags/FLASK/posts` and `/api/tags/flask/posts` return identical bodies, and `_links.self` uses `flask`.
15. An unknown tag returns 404 with `{"error": "Not Found"}`.
16. `/api/tags/a-b/posts` returns 404.
17. `per_page` defaults to 10, and `per_page=1000` is clamped to 100.
18. With 3 matching posts and `per_page=2`, page 1 has 2 items and a `next` link and no `prev` link. Page 2 has 1 item and a `prev` link and no `next` link.
19. Each item has exactly the keys `id`, `body`, `timestamp`, `language`, `tags`, `user_id`, `_links`. `tags` lists all of the post's tags, not just the requested one.

**Web (slice 2)**
20. A post body `"Hi #Flask"` renders `<a href="/tag/flask">#Flask</a>`. The text keeps its original case and the href is lower-case.
21. Body text is escaped. `"<script>#x</script>"` renders no raw `<script>` tag, and `"it's #fun"` renders exactly one link, to `/tag/fun`. Entities such as `&#39;` are never treated as tags.
22. Under the `/absproxy/5001/` prefix, the link is `/absproxy/5001/tag/flask`.
23. An anonymous `GET /tag/flask` redirects to the login page.
24. A logged-in `GET /tag/FLASK` lists only posts with that tag, newest first, `POSTS_PER_PAGE` per page, with next and prev links. It matches `/tag/flask`.
25. A logged-in `GET /tag/nosuchtag` returns 404.
26. The page title contains `#flask`.

## Flagged concerns

All eight were decided by the tech lead. Each default was accepted except where noted.

1. **Schema change.** Accepted. Two additive tables, `tag` and `post_tag`, a unique index on `tag.name` and an index on `post_tag.tag_id`. The migration runs on boot in every environment, and `downgrade` drops both tables and destroys all tag data.
2. **Edited and deleted posts.** Changed from the default. Editing posts is out of scope, so extraction runs on new posts only and there is no re-sync. Whoever adds an edit path must add the re-sync. No delete path exists either. If one is added, it must remove the post's `post_tag` rows, because the FK has no cascade.
3. **Tag length.** Accepted. The cap is 64 characters, and a longer `#tag` is ignored, not truncated.
4. **No backfill.** Accepted. Posts already in `app.db` stay untagged. Until that is done, the endpoint omits old posts that mention a tag. A backfill would be its own slice.
5. **What counts as a hashtag.** Accepted. Unicode `\w`, digits-only tags count, and a `#` after any non-word character starts a tag. A URL fragment such as `http://x/#top` therefore produces the tag `top`.
6. **Concurrent saves.** Accepted. This is not handled now. SQLite serialises writes, so two saves adding the same new tag are safe. Revisit before moving to Postgres or MySQL, where one request would hit a unique-constraint error.
7. **Unknown tag returns 404.** Accepted, matching the users API for a missing id.
8. **No access scoping.** Accepted. Any valid token can read every post by tag, as with `/explore` and the users API.
