import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from backend.config import Settings
from backend.security import InvalidAccessToken, PasswordService, TokenService


SECRET = "test-only-secret-that-is-longer-than-thirty-two-characters"


def token_service(**overrides) -> TokenService:
    return TokenService(Settings(jwt_secret=SECRET, **overrides))


def test_passwords_use_argon2id_and_verify_safely():
    service = PasswordService()
    password_hash = service.hash_password("a long test password")

    assert password_hash != "a long test password"
    assert password_hash.startswith("$argon2id$")
    assert service.verify_password("a long test password", password_hash)
    assert not service.verify_password("wrong password", password_hash)


def test_token_service_requires_a_strong_configured_hs256_secret():
    with pytest.raises(ValueError, match="32 characters"):
        TokenService(Settings(jwt_secret="short"))
    with pytest.raises(ValueError, match="HS256"):
        TokenService(Settings(jwt_secret=SECRET, jwt_algorithm="HS512"))


def test_access_token_round_trip_and_claims():
    service = token_service()
    user_id = uuid.uuid4()
    encoded, _ = service.create_access_token(user_id)
    claims = jwt.decode(
        encoded,
        SECRET,
        algorithms=["HS256"],
        issuer="nebula-api",
        audience="nebula-web",
    )

    assert service.verify_access_token(encoded) == user_id
    assert claims["sub"] == str(user_id)
    assert {"iat", "exp", "iss", "aud", "jti"} <= claims.keys()


@pytest.mark.parametrize(
    "change",
    [
        "expired",
        "wrong_signature",
        "malformed",
        "wrong_issuer",
        "wrong_audience",
        "missing_subject",
        "invalid_subject",
    ],
)
def test_access_token_rejects_invalid_tokens(change):
    service = token_service()
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": "nebula-api",
        "aud": "nebula-web",
        "jti": str(uuid.uuid4()),
    }
    secret = SECRET
    if change == "expired":
        claims["exp"] = now - timedelta(seconds=1)
    elif change == "wrong_signature":
        secret = "different-test-secret-that-is-also-long-enough-for-hs256"
    elif change == "malformed":
        with pytest.raises(InvalidAccessToken):
            service.verify_access_token("not-a-jwt")
        return
    elif change == "wrong_issuer":
        claims["iss"] = "other-api"
    elif change == "wrong_audience":
        claims["aud"] = "other-client"
    elif change == "missing_subject":
        del claims["sub"]
    else:
        claims["sub"] = "not-a-uuid"

    encoded = jwt.encode(claims, secret, algorithm="HS256")
    with pytest.raises(InvalidAccessToken):
        service.verify_access_token(encoded)


def test_refresh_tokens_are_random_and_have_stable_lookup_hashes():
    first = TokenService.create_refresh_token()
    second = TokenService.create_refresh_token()

    assert first != second
    assert len(first) >= 64
    assert TokenService.hash_refresh_token(first) == TokenService.hash_refresh_token(
        first
    )
    assert TokenService.hash_refresh_token(first) != first
