"""Key sign-in."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from iamsupercb.fastapi.auth.dependencies import ClientAddress, Idp, require_method
from iamsupercb.fastapi.auth.methods.ed25519 import KEY_ID_PATTERN, Challenge
from iamsupercb.fastapi.auth.principal import SignInFailed
from iamsupercb.fastapi.auth.tokens import TokenPair

router = APIRouter(dependencies=[Depends(require_method("ed25519"))])


class ChallengeRequest(BaseModel):
    """Which key will sign."""

    key_id: str = Field(pattern=KEY_ID_PATTERN)


class SignatureRequest(BaseModel):
    """A signed challenge."""

    challenge_id: str = Field(max_length=200)
    signature: str = Field(max_length=200)


@router.post("/challenge")
def challenge(body: ChallengeRequest, idp: Idp, address: ClientAddress) -> Challenge:
    """Something to sign, for any key id, so none can be found by asking."""
    return idp.key_challenge(body.key_id, address)


@router.post("/token")
def token(body: SignatureRequest, idp: Idp) -> TokenPair:
    """Tokens for a good signature."""
    try:
        return idp.key_sign_in(body.challenge_id, body.signature)
    except SignInFailed:
        raise HTTPException(401, "Sign-in failed.") from None
