"""Optional OIDC. Only an operator-provisioned subject can access a local account."""

import os

from authlib.integrations.base_client.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from starlette.middleware.sessions import SessionMiddleware

from . import core


def enabled():
    return (
        not core.DEMO
        and core.SECURE
        and all(
            os.environ.get(k)
            for k in (
                "OIDC_ISSUER",
                "OIDC_CLIENT_ID",
                "OIDC_CLIENT_SECRET",
                "OIDC_REDIRECT_URI",
                "SESSION_SECRET",
            )
        )
    )


def install(app):
    if not enabled():
        return
    from .account import issue_session

    issuer = os.environ["OIDC_ISSUER"]
    redirect = os.environ["OIDC_REDIRECT_URI"]
    if (
        not all(x.startswith("https://") for x in [issuer, redirect])
        or len(os.environ["SESSION_SECRET"]) < 32
    ):
        raise ValueError(
            "OIDC requires HTTPS and a random session secret of at least 32 characters"
        )
    app.add_middleware(
        SessionMiddleware,
        secret_key=os.environ["SESSION_SECRET"],
        https_only=True,
        max_age=600,
    )
    oauth = OAuth()
    provider = oauth.register(
        "managed",
        client_id=os.environ["OIDC_CLIENT_ID"],
        client_secret=os.environ["OIDC_CLIENT_SECRET"],
        server_metadata_url=issuer.rstrip("/") + "/.well-known/openid-configuration",
        client_kwargs={"scope": "openid", "code_challenge_method": "S256"},
    )

    @app.get("/api/oidc")
    async def start(request: Request):
        return await provider.authorize_redirect(request, redirect)

    @app.get("/api/oidc/callback")
    async def callback(request: Request, s=Depends(core.db)):
        try:
            token = await provider.authorize_access_token(request)
        except OAuthError as e:
            raise HTTPException(401, "Unable to sign in.") from e
        claims = token.get("userinfo") or {}
        if claims.get("iss") != issuer or not claims.get("sub"):
            raise HTTPException(401, "Unable to sign in.")
        u = s.scalar(
            select(core.User).filter_by(external_id=issuer + "#" + claims["sub"])
        )
        if not u:
            raise HTTPException(401, "Unable to sign in.")
        response = RedirectResponse("/", 303)
        issue_session(s, u, request, response)
        return response
