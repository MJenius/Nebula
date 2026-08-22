# Backend authentication

Nebula's Next.js frontend uses this FastAPI authentication flow exclusively. Semantic-search routes remain public.

## Registration

`POST /api/auth/register` accepts a normalized email, lowercase username, and a
12-128 character password. Usernames are 3-30 characters containing lowercase
letters, digits, or underscores. PostgreSQL's case-insensitive unique indexes are the
final authority for email and username uniqueness.

```mermaid
flowchart LR
    A["Validated registration"] --> B["Argon2id hash"]
    B --> C["users row"]
    C --> D["Commit"]
```

## Password storage

Passwords use `argon2-cffi`'s Argon2id defaults: three iterations, 64 MiB memory,
parallelism four, a 16-byte random salt, and a 32-byte hash. Hashing and verification
run in worker threads so the async event loop is not blocked. Successful login checks
`needs_rehash`; when library parameters change, the password is rehashed and committed
with the new refresh session. Password values and hashes are never returned or logged.

## Login

`POST /api/auth/login` accepts either email or username and returns the short-lived
access token in JSON. Wrong identifiers, passwords, and inactive accounts receive the
same response. A successful login creates and commits a refresh session before any
credentials are sent.

## Access JWT

Access tokens use configured HS256 signing and contain only `sub`, `iat`, `exp`,
`iss`, `aud`, and `jti`. The default lifetime is 15 minutes. Verification fixes the
accepted algorithm server-side and requires every claim, including a UUID subject.
`GET /api/auth/me` and `POST /api/auth/logout-all` then reload the active user rather
than trusting account state embedded in the token.

`JWT_SECRET` must be at least 32 characters and is mandatory whenever the database
authentication backend is enabled. Production secrets belong in the deployment's
secret manager, never source control.

## Refresh sessions

Refresh tokens are opaque 384-bit random values. Only their SHA-256 digest is stored
for indexed lookup. SHA-256 is appropriate here because the input is already
unguessable; passwords instead require deliberately expensive Argon2id hashing.

Each login creates a new session family, allowing multiple devices to remain logged
in independently. A replacement retains its family's original absolute expiry
(30 days by default), preventing indefinite extension through continuous rotation.

## Rotation and reuse detection

`POST /api/auth/refresh` reads the cookie and locks its row with `SELECT FOR UPDATE`.
It inserts a replacement, flushes that insert, marks the old row revoked and links it
to the replacement, then commits once.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Auth service
    participant P as PostgreSQL
    B->>A: Refresh cookie A
    A->>P: Lock A FOR UPDATE
    A->>P: Insert B; revoke A; link A to B
    P-->>A: Commit
    A-->>B: Access JWT and cookie B
```

A revoked token with a replacement link constitutes reuse. The service locks the
presented row, revokes every still-active session in that family, commits that
revocation, and returns 401. The legitimate user must log in again. Concurrent uses
of one token serialize on the row lock: one can rotate; the other observes reuse and
revokes the resulting family, so two usable replacements are never produced.

## Logout

`POST /api/auth/logout` revokes the presented refresh session when it exists and
clears the cookie. It is idempotent when the cookie is missing or unknown.

Logout revokes future refresh capability. Already-issued access JWTs remain valid
until their short expiration because Nebula has no access-token denylist.

## Logout all

`POST /api/auth/logout-all` requires a valid access JWT and revokes every active
refresh session belonging to that user in one transaction. This covers stolen-device
response while retaining the normal short access-token expiry model.

## Browser token strategy

The access token is returned in JSON and the frontend retains it in memory only.
The refresh token is never exposed to frontend JavaScript and uses:

- `HttpOnly`
- `Path=/api/auth`
- `SameSite=Lax` by default
- `Secure=false` only for local HTTP development
- `Max-Age` and `Expires` matching the fixed refresh-session expiry

Production HTTPS must set `REFRESH_COOKIE_SECURE=true`. A genuinely cross-site
frontend would require `SameSite=None`, `Secure=true`, explicit credentialed CORS,
and a CSRF-token/origin policy before deployment. The application rejects insecure
`SameSite=None` configuration.

## Transactions

Repositories issue queries and updates but never commit. `AuthService` owns commits
for registration, login/session creation, rotation, reuse-family revocation, logout,
and logout-all. The request-scoped session rolls back exceptions and always closes.

## Endpoints

| Endpoint | Credential | Purpose |
| --- | --- | --- |
| `POST /api/auth/register` | None | Create a user |
| `POST /api/auth/login` | Credentials body | Issue access and refresh credentials |
| `POST /api/auth/refresh` | Refresh cookie | Rotate the session and access JWT |
| `POST /api/auth/logout` | Refresh cookie, if present | Revoke one session and clear cookie |
| `POST /api/auth/logout-all` | Bearer access JWT | Revoke every user session |
| `GET /api/auth/me` | Bearer access JWT | Return the safe active-user DTO |

## Local development

Set a non-production local secret in `.env`, start the Compose services, apply the
migration, and call the backend routes directly. Browser clients must opt into
credentialed requests for refresh-cookie operations.

Database-specific tests use only `NEBULA_TEST_DATABASE_URL`, require a database name
ending in `_test`, and reject a URL equal to `DATABASE_URL`.

## Remaining security work

- Password reset and email verification
- CSRF tokens if cross-site cookies are enabled
- Signing-key rotation and multi-service asymmetric verification
- Immediate access-token revocation for exceptional account-security events

## Stable public errors

Authentication failures use the shared safe error envelope and correlation ID. Known and unknown login identifiers retain the same code and message; request IDs intentionally differ per request. Tokens, passwords, and token hashes are never logged.
