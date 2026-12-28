"""Production path: tokens verified against an identity provider's JWKS."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from rental_assistant.auth import Authenticator
from rental_assistant.settings import Settings

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def fetches(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True) | {"kid": "k1"}

    def get_jwk_set(self: object, refresh: bool = False) -> jwt.PyJWKSet:
        calls.append(1)
        return jwt.PyJWKSet([jwk])

    monkeypatch.setattr(jwt.PyJWKClient, "get_jwk_set", get_jwk_set)
    return calls


@pytest.fixture
def auth() -> Authenticator:
    return Authenticator(
        Settings(
            _env_file=None, jwt_jwks_url="https://idp/jwks", jwt_issuer="idp", jwt_audience="app"
        )
    )


def make(kid: str = "k1", **changes: object) -> str:
    claims = {"sub": "u1", "iss": "idp", "aud": "app", "exp": time.time() + 60, **changes}
    return jwt.encode(claims, KEY, "RS256", headers={"kid": kid})


async def test_valid_token(auth: Authenticator, fetches: list[int]) -> None:
    assert await auth.user_id(make()) == "u1"
    assert await auth.user_id(make(sub="u2")) == "u2"
    assert len(fetches) == 1


@pytest.mark.parametrize("changes", [{"aud": "other"}, {"iss": "other"}, {"exp": 1}])
async def test_wrong_claims(
    auth: Authenticator, fetches: list[int], changes: dict[str, object]
) -> None:
    with pytest.raises(jwt.PyJWTError):
        await auth.user_id(make(**changes))


async def test_unknown_keys_cannot_flood_the_provider(
    auth: Authenticator, fetches: list[int]
) -> None:
    for i in range(20):
        with pytest.raises(jwt.PyJWTError):
            await auth.user_id(make(kid=f"fake{i}"))
    assert len(fetches) == 1


async def test_hs256_is_refused(auth: Authenticator, fetches: list[int]) -> None:
    forged = jwt.encode({"sub": "x", "exp": time.time() + 60}, "a" * 40, headers={"kid": "k1"})
    with pytest.raises(jwt.PyJWTError):
        await auth.user_id(forged)
