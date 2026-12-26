"""`/api/core/auth/tokens`: trade a code, renew a session and end one."""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr

from iamsupercb.fastapi.auth.dependencies import CODE_COOKIE_PATH, Idp, code_cookie
from iamsupercb.fastapi.auth.principal import SignInFailed
from iamsupercb.fastapi.auth.tokens import TokenError, TokenPair

router = APIRouter()


class CodeRequest(BaseModel):
    """A one-time sign-in code."""

    code: SecretStr = Field(max_length=200)


class RefreshRequest(BaseModel):
    """A refresh token."""

    refresh_token: SecretStr = Field(max_length=4096)


@router.post("/exchange")
def exchange(body: CodeRequest, idp: Idp, request: Request, response: Response) -> TokenPair:
    """Tokens for the code a Microsoft sign-in ended with."""
    name = code_cookie(request)
    try:
        tokens = idp.redeem(body.code.get_secret_value(), request.cookies.get(name))
    except SignInFailed:
        raise HTTPException(401, "That sign-in code is not valid.") from None
    response.delete_cookie(name, path=CODE_COOKIE_PATH)
    return tokens


@router.post("/refresh")
def refresh(body: RefreshRequest, idp: Idp) -> TokenPair:
    """A new pair for a refresh token, which works once."""
    try:
        return idp.refresh(body.refresh_token.get_secret_value())
    except TokenError:
        raise HTTPException(401, "Your session has ended.") from None


@router.post("/logout", status_code=204)
def logout(body: RefreshRequest, idp: Idp) -> None:
    """End a session. A token that is already dead needs nothing done."""
    try:
        idp.sign_out(body.refresh_token.get_secret_value())
    except TokenError:
        pass
