# Profiles, watchlists, and diary API

These FastAPI/PostgreSQL endpoints are the only active browser path for application data. There are no dual writes or browser-to-database calls.

## Profiles

The existing `users` table is sufficient. The current UI uses username and membership
date, so no second profile table or unused bio/display-name fields were introduced.

- `GET /api/users/me` returns the private DTO: ID, email, username, active state, and
  timestamps.
- `PATCH /api/users/me` changes only the authenticated user's normalized username.
  Email remains deliberately immutable until a verified-email-change workflow exists.
- `GET /api/users/{username}` returns the public DTO: ID, username, membership date,
  diary statistics, and follower/following counts. It never includes private fields.
- `GET /api/users/search?q=&limit=` performs case-insensitive prefix search, requires
  two characters, and caps results at 25.

Prefix search is represented as a bounded range on `lower(username)`, allowing the
existing functional B-tree index to participate. Arbitrary substring search was not
implemented because `%query%` would require table scans without a trigram index.

## Watchlist

- `GET /api/watchlist?page=&limit=` lists only the current user's rows, newest first.
- `POST /api/watchlist` creates or returns the current user's existing movie row.
- `DELETE /api/watchlist/{movie_id}` removes only a matching current-user row and is
  idempotent.

The authenticated JWT supplies `user_id`; request bodies reject extra ownership
fields. Duplicate adds are intentionally idempotent. PostgreSQL's unique
`(user_id, movie_id)` constraint handles concurrent races, after which the service
returns the row that won.

## Diary

- `GET /api/diary?page=&limit=` lists the current user's entries by watched date and
  creation time, newest first.
- `POST /api/diary` creates a viewing event.
- `GET`, `PATCH`, and `DELETE /api/diary/{entry_id}` operate on an owner-scoped row.

Multiple entries for the same user/movie remain intentional because the current UI
supports rewatches. Ratings are optional half-star values from 0.5 through 5.0;
reviews are optional and capped at 5,000 characters; watched date defaults to today;
and rewatch defaults to false. PostgreSQL retains its range constraint as the final
rating boundary.

Diary pages default to 20 rows and all private list pages cap at 100 rows.

## Authorization and IDOR policy

```mermaid
flowchart LR
    A["Bearer access JWT"] --> B["get_current_user"]
    B --> C["current_user.id"]
    C --> D["Service operation"]
    D --> E["WHERE resource id AND user_id"]
```

Private IDs are never trusted from request data. Diary reads, updates, and deletes
query by both entry ID and authenticated user ID. Foreign rows therefore look exactly
like missing rows and return 404, avoiding resource enumeration. Watchlist listing and
mutation always include the authenticated user ID; deleting an absent or foreign
movie is idempotent 204.

Public profiles are explicitly public, safe DTOs and do not expose private diary rows.

## Movie identifier and display strategy

`movie_id` is the string form of the TMDB movie ID used as the Pinecone record ID and
returned as `id` by semantic, browse, graph, and similar-movie APIs. Accepting it as a
bounded string preserves compatibility while avoiding numeric assumptions at storage
boundaries.

User rows retain only a bounded optional display snapshot:

- title
- poster path
- release year

This keeps watchlist/diary reloads usable without live Pinecone calls and avoids
duplicating arbitrary catalog JSON. Pinecone remains authoritative for overview,
genres, popularity, catalog rating, vectors, and current search metadata. Snapshots
may become stale; a later frontend can refresh them from semantic results.

## DTO boundary

Requests reject unknown fields. Responses are typed Pydantic DTOs rather than raw ORM
objects:

- `UserPrivate`
- `UserPublic`
- `WatchlistItem` / `WatchlistPage`
- `DiaryItem` / `DiaryPage`

This prevents future model columns from becoming public accidentally.

## Transactions

Repositories contain meaningful owner-scoped queries and never commit. Services own
the single commit for username updates, watchlist mutations, and diary mutations.
Request-scoped sessions roll back exceptions and always close.

## Deferred work

- Verified email changes and richer profile fields
- Cursor pagination if deep page offsets become expensive
- Trigram-backed substring user search if product requirements demand it
