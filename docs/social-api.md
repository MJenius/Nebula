# Social relationships and notifications API

FastAPI/PostgreSQL is the browser's only path for social relationships and notifications. The frontend does not dual-write.

Every endpoint in this document requires a FastAPI bearer access token.

## Follows and relationship state

- `POST /api/users/{user_id}/follow` follows an active user.
- `DELETE /api/users/{user_id}/follow` unfollows an active user.
- `GET /api/users/{user_id}/relationship` returns follow state, the target's follower
  and following counts, and the most relevant friend request between the two users.
- `GET /api/users/{username}` now includes `follower_count` and `following_count`.

Follow and unfollow are idempotent. A newly inserted follow and its `follow`
notification commit in one transaction. Repeated and concurrent duplicate requests
return the winning state without emitting another notification. Self-targets return
400; missing or inactive targets return 404.

Example relationship response:

```json
{
  "target_user_id": "669d3dc4-91e9-42a9-b473-d36843728cb7",
  "is_following": true,
  "follower_count": 8,
  "following_count": 12,
  "friend_request_id": "253e83f3-d4ec-45f6-9493-c53d341b0e5e",
  "direction": "incoming",
  "status": "pending"
}
```

## Friend requests

- `POST /api/users/{user_id}/friend-requests` creates a pending request.
- `POST /api/friend-requests/{request_id}/accept` is receiver-only.
- `POST /api/friend-requests/{request_id}/reject` is receiver-only.
- `POST /api/friend-requests/{request_id}/cancel` is sender-only.

The state machine is deliberately small:

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> accepted: receiver accepts
    pending --> rejected: receiver rejects
    pending --> cancelled: sender cancels
```

A repeated same-direction send returns the pending request. A reversed pending request
returns 409. Terminal states cannot transition again. Accepting changes only the
friend-request status; it does not create reciprocal follows, matching the product behavior.

The database's canonical partial unique index prevents two pending rows for the same
unordered pair. Transitions lock the request row with `SELECT ... FOR UPDATE`, so
competing accept/reject/cancel requests serialize and only one succeeds. Unauthorized
or foreign request IDs return 404 to avoid exposing their existence.

## Notifications

The backend emits only events that correspond to current product behavior:

| Type | Recipient | Created with |
|---|---|---|
| `follow` | followed user | new follow |
| `friend_request_received` | receiver | new pending request |

No acceptance notification is emitted. Each payload includes a bounded username
snapshot; friend-request notifications also include `friend_request_id`. Actor IDs
use `ON DELETE SET NULL`, so deleted actors serialize as null while the snapshot keeps
the message renderable.

Endpoints:

- `GET /api/notifications?page=1&limit=10`
- `GET /api/notifications/unread-count`
- `GET /api/notifications/{notification_id}`
- `PATCH /api/notifications/{notification_id}/read`
- `POST /api/notifications/read-all`
- `DELETE /api/notifications/{notification_id}`

Lists are newest first, page-based, and capped at 100 rows per request. Individual
reads, updates, and deletes include both notification ID and authenticated owner ID;
foreign IDs return 404.

Offset pagination is sufficient at current scale; very large histories should move
to a `(created_at, id)` cursor using the same deterministic ordering.

## Transactions and failure behavior

Repositories own queries but never commit. Services own transaction boundaries. A
follow/friend-request and its notification are added to the same SQLAlchemy session
and committed once. If notification insertion fails, PostgreSQL rolls back the social
row as well. Integration tests enforce this with a temporary rejecting database
trigger, not a mocked repository.

## Realtime boundary

The frontend polls/refetches notification lists and unread counts every 45 seconds and on window focus. This milestone does not add SSE, WebSockets, or PostgreSQL `LISTEN/NOTIFY`; SSE is the preferred future one-way push option if polling no longer meets latency requirements.

## Verification

Start the disposable test database and run the backend suite from the repository root:

```powershell
docker compose -f docker-compose.dev.yml --profile test up -d postgres-test
$env:NEBULA_TEST_DATABASE_URL = "postgresql+asyncpg://nebula_test:nebula_test@127.0.0.1:5433/nebula_test"
python -m pytest
python -m black --check backend
python -m flake8 --jobs 1 backend
```

The tests cover authentication boundaries, IDOR resistance, idempotency, every valid
and invalid friend transition, concurrent follow/request/transition races, nullable
actors, notification ownership, and atomic rollback.
