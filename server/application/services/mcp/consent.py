"""Browser consent for connecting an AI client to a Wim account."""
from html import escape
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from mcp.server.auth.provider import construct_redirect_uri
from pydantic import BaseModel, StringConstraints

from server.application.services.auths.utils import authenticate_user_session
from server.models.relational.users.user import Users

from .oauth import WimOAuth

RequestID = Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9_-]{43}$')]


class ConsentDecision(BaseModel):
    request_id: RequestID
    approve: bool


def consent_router(provider: WimOAuth):
    router = APIRouter(prefix='/mcp/consent', include_in_schema=False)

    @router.get('')
    async def show(request_id: RequestID):
        consent = await provider.consent(request_id)
        if not consent:
            raise HTTPException(404, 'This connection request has expired.')
        client = escape(consent.client_name)
        nonce = token_urlsafe(24)
        return HTMLResponse(f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Connect Wim</title></head><body>
<main>
<h1>Connect {client} to Wim</h1>
<p>{client} can read pending requests and their emails, start objectives, delegate tickets, and submit confirmation responses. These actions can send email.</p>
<p>Only connect from an AI session you trust.</p>
<p id="status" role="status"></p>
<a id="sign-in" href="/mockup/?mcp_request={request_id}#login">Sign in to Wim</a>
<button id="connect" hidden>Allow access</button>
<button id="cancel" hidden>Cancel</button>
</main>
<script nonce="{nonce}">
const status = document.getElementById('status');
const signIn = document.getElementById('sign-in');
const connect = document.getElementById('connect');
const cancel = document.getElementById('cancel');
let session;
try {{ session = JSON.parse(sessionStorage.getItem('wim.auth.mockup')); }} catch {{}}
if (session?.stage === 'ready' && session.token) {{
    signIn.hidden = true;
    connect.hidden = cancel.hidden = false;
}}
async function submit(approve) {{
    connect.disabled = cancel.disabled = true;
    try {{
        const response = await fetch('/mcp/consent/decision', {{
            method: 'POST',
            headers: {{'Content-Type': 'application/json', 'Authorization': 'Bearer ' + session.token}},
            body: JSON.stringify({{request_id: '{request_id}', approve}})
        }});
        if ([400, 401, 403, 405].includes(response.status)) {{
            sessionStorage.removeItem('wim.auth.mockup');
            signIn.hidden = false;
            throw new Error('Sign in to Wim again to continue.');
        }}
        if (!response.ok) throw new Error('Unable to connect. Start again from your AI app.');
        location.assign((await response.json()).redirect_url);
    }} catch (error) {{
        status.textContent = error.message;
        connect.disabled = cancel.disabled = false;
    }}
}}
connect.onclick = () => submit(true);
cancel.onclick = () => submit(false);
</script></body></html>""", headers={
            'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
            'Content-Security-Policy': f"default-src 'none'; script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        })

    @router.post('/decision')
    async def decide(decision: ConsentDecision, user: Annotated[Users, Depends(authenticate_user_session)]):
        consent = await provider.consent(decision.request_id, consume=True)
        if not consent:
            raise HTTPException(404, 'This connection request has expired.')
        if decision.approve:
            redirect = await provider.approve(consent, str(user.id))
        else:
            redirect = construct_redirect_uri(
                str(consent.params.redirect_uri), error='access_denied', state=consent.params.state
            )
        return {'redirect_url': redirect}

    return router
