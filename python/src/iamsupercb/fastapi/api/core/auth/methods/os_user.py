"""Password sign-in."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, SecretStr

from iamsupercb.fastapi.auth.dependencies import ClientAddress, Idp, require_method
from iamsupercb.fastapi.auth.methods.os_user import LockedOut
from iamsupercb.fastapi.auth.principal import MethodUnavailable, SignInFailed
from iamsupercb.fastapi.auth.tokens import TokenPair

router = APIRouter(dependencies=[Depends(require_method("os_user"))])


class PasswordRequest(BaseModel):
    """The password of the account the server runs as."""

    password: SecretStr = Field(max_length=1024)


@router.post("/token")
def token(body: PasswordRequest, idp: Idp, address: ClientAddress) -> TokenPair:
    """Tokens for the right password."""
    try:
        return idp.password_sign_in(body.password.get_secret_value(), address)
    except MethodUnavailable:
        raise HTTPException(503, "Password sign-in is not available.") from None
    except LockedOut:
        raise HTTPException(429, "Too many attempts. Try again later.") from None
    except SignInFailed:
        raise HTTPException(401, "Wrong password.") from None
