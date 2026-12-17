"""Redis-backed OAuth grants for Wim's remote MCP server."""
import json
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from urllib.parse import urlsplit

from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizationParams, AuthorizeError,
    RefreshToken, RegistrationError, TokenError, construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import BaseModel

SCOPE = 'wim:connect'


class ConsentRequest(BaseModel):
    client_id: str
    client_name: str
    params: AuthorizationParams


class WimOAuth:
    def __init__(self, app, origin: str):
        self.app = app
        self.origin = origin
        self.resource = f'{origin}/mcp'

    @property
    def redis(self):
        return self.app.state.cache_db.cache_db

    def key(self, kind: str, identifier: str) -> str:
        return f'wim:mcp:{kind}:{sha256(identifier.encode()).hexdigest()}'

    async def save(self, kind, identifier, model, ttl, exclude=None):
        await self.redis.set(
            self.key(kind, identifier), model.model_dump_json(exclude=exclude), ex=ttl
        )

    async def get_client(self, client_id):
        raw = await self.redis.get(self.key('client', client_id))
        return OAuthClientInformationFull.model_validate_json(raw) if raw else None

    async def register_client(self, client_info):
        for uri in client_info.redirect_uris:
            destination = urlsplit(str(uri))
            allowed = (
                destination.hostname == 'claude.ai' and destination.path == '/api/mcp/auth_callback'
                or destination.hostname == 'chatgpt.com' and (
                    destination.path == '/connector_platform_oauth_redirect'
                    or destination.path.startswith('/connector/oauth/')
                )
            )
            if (not allowed or destination.scheme != 'https' or destination.port not in (None, 443)
                    or destination.username is not None or destination.query or destination.fragment):
                raise RegistrationError('invalid_redirect_uri', 'Use a supported Claude or ChatGPT callback.')
        name = 'Claude' if urlsplit(str(client_info.redirect_uris[0])).hostname == 'claude.ai' else 'ChatGPT'
        client_info.client_name = name
        await self.save('client', client_info.client_id, client_info, 365 * 86400)

    async def authorize(self, client, params):
        if params.resource and params.resource != self.resource:
            raise AuthorizeError('invalid_target', 'Use the Wim MCP resource.')
        request_id = token_urlsafe(32)
        await self.save('consent', request_id, ConsentRequest(
            client_id=client.client_id, client_name=client.client_name, params=params
        ), 600)
        return f'{self.origin}/mcp/consent?request_id={request_id}'

    async def consent(self, request_id, consume=False):
        key = self.key('consent', request_id)
        raw = await (self.redis.getdel(key) if consume else self.redis.get(key))
        return ConsentRequest.model_validate_json(raw) if raw else None

    async def approve(self, consent, subject):
        params = consent.params
        code = AuthorizationCode(
            code=token_urlsafe(32), client_id=consent.client_id,
            scopes=params.scopes or [SCOPE], expires_at=time() + 120,
            code_challenge=params.code_challenge, redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=self.resource, subject=subject,
        )
        await self.save('code', code.code, code, 120, {'code'})
        return construct_redirect_uri(str(params.redirect_uri), code=code.code, state=params.state)

    async def load_grant(self, kind, identifier, model, field):
        raw = await self.redis.get(self.key(kind, identifier))
        if not raw:
            return None
        return model.model_validate({**json.loads(raw), field: identifier})

    async def load_authorization_code(self, client, authorization_code):
        code = await self.load_grant('code', authorization_code, AuthorizationCode, 'code')
        return code if code and code.client_id == client.client_id else None

    async def exchange_authorization_code(self, client, authorization_code):
        if not await self.redis.getdel(self.key('code', authorization_code.code)):
            raise TokenError('invalid_grant', 'The authorization code has already been used.')
        return await self.issue(client.client_id, authorization_code.subject, authorization_code.scopes)

    async def issue(self, client_id, subject, scopes):
        access = AccessToken(
            token=token_urlsafe(32), client_id=client_id, subject=subject, scopes=scopes,
            resource=self.resource, expires_at=int(time()) + 3600,
        )
        refresh = RefreshToken(
            token=token_urlsafe(32), client_id=client_id, subject=subject, scopes=scopes,
            resource=self.resource, expires_at=int(time()) + 30 * 86400,
        )
        await self.save('access', access.token, access, 3600, {'token'})
        await self.save('refresh', refresh.token, refresh, 30 * 86400, {'token'})
        return OAuthToken(
            access_token=access.token, refresh_token=refresh.token,
            expires_in=3600, scope=' '.join(scopes),
        )

    async def load_access_token(self, token):
        return await self.load_grant('access', token, AccessToken, 'token')

    async def load_refresh_token(self, client, refresh_token):
        token = await self.load_grant('refresh', refresh_token, RefreshToken, 'token')
        return token if token and token.client_id == client.client_id else None

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        if not await self.redis.getdel(self.key('refresh', refresh_token.token)):
            raise TokenError('invalid_grant', 'The refresh token has already been used.')
        return await self.issue(client.client_id, refresh_token.subject, scopes or refresh_token.scopes)

    async def revoke_token(self, token):
        kind = 'access' if isinstance(token, AccessToken) else 'refresh'
        await self.redis.delete(self.key(kind, token.token))
