# Local email integration

Run these commands from the server directory when you are ready to test live email.

## Start EmailEngine

Generate an encryption secret once with `openssl rand -hex 32` and save it locally. Enter the same secret when restarting EmailEngine with the existing Redis volume.

```bash
read -rsp 'EmailEngine encryption secret: ' EENGINE_SECRET
echo
export EENGINE_SECRET
docker compose -f docker/emailengine.compose.yaml up -d
curl --fail http://localhost:3000/health
```

Open `http://localhost:3000` and activate a developer license or trial. Create an API access token for Wim. Set the dev EmailEngine API URL to `http://localhost:3000`, use that token for `email_engine_access_token`, and use EmailEngine’s Service secret for `email_engine_private_key`. The Service secret verifies webhook requests. The Docker encryption secret protects stored credentials.

## Expose Wim for callback delivery

Reserve an HTTPS URL for Wim using your tunnel provider. With ngrok installed and authenticated, open the tunnel in a separate terminal. The app can start after the webhook secrets are in place.

```bash
ngrok http 8000
```

Use the HTTPS forwarding URL as the callback base for both providers. Keep the EmailEngine admin interface on localhost.

## Configure AgentMail

In the AgentMail dashboard or through the API, create two subscriptions with explicit event lists.

| Callback path | Event |
| --- | --- |
| `/webhook/AgentMail/recieved` | `message.received` |
| `/webhook/AgentMail/events` | `message.rejected` |

Use the signing secret returned for each subscription. Enter both in the shell that will start Wim.

```bash
read -rsp 'AgentMail received webhook secret: ' WIM_AGENT_MAIL_RECEIVED_WEBHOOK_SECRET
echo
read -rsp 'AgentMail events webhook secret: ' WIM_AGENT_MAIL_EVENTS_WEBHOOK_SECRET
echo
export WIM_AGENT_MAIL_RECEIVED_WEBHOOK_SECRET WIM_AGENT_MAIL_EVENTS_WEBHOOK_SECRET
```

## Configure EmailEngine

In **Integrations → Webhook Routes**, create two routes with event filters. Send the original payload to preserve Wim’s expected fields and delivery identifier.

| Callback path | Events |
| --- | --- |
| `/webhook/EmailEngine/received` | `messageNew` |
| `/webhook/EmailEngine/events` | `messageSent`, `messageDeliveryError`, `messageFailed`, `messageBounce` |

Start Wim once its dev settings and dependencies are available.

```bash
.venv/bin/python app.py
```

For a live round trip, choose the mailbox to connect and the test address to send to before submitting a message. Wim’s EmailEngine handlers expect the connected account ID to match the corresponding `UserEmail.id`.

## Connect a mailbox from Profile

Configure a Google or Microsoft OAuth2 app in EmailEngine. Set the OAuth provider’s redirect URI to the URL shown in EmailEngine under **Integrations → OAuth2 Apps**. Set these variables in the Wim server environment and restart Wim.

```bash
export WIM_EMAIL_ENGINE_OAUTH2_APP_ID='<EmailEngine OAuth2 app ID>'
export WIM_EMAIL_ENGINE_CALLBACK_URL='https://<wim-host>/profile/emails/callback'
```

Run the PostgreSQL migration before connecting the first mailbox. From Profile, send an authenticated `POST /profile/emails/connect` with `{"email":"you@example.com"}` and open the returned `url` in a browser. After authorization, EmailEngine redirects to Wim and the callback returns the saved account ID, email address, and EmailEngine connection state. Refresh `GET /profile/` to see the mailbox.

Use the returned account ID in an authenticated `PUT /profile/emails/{account_id}/policies` request with `accepting_prompt` and `responding_prompt` strings. Wim generates and saves both policies and returns the generated pair.

## Google Calendar

Enable Google Calendar API in your Google Cloud project. Create a Web OAuth
client and add the exact callback URI to **Authorized redirect URIs**. In a
Codespace, use the forwarded port 8000 URL followed by
`/profile/calendar/callback`. For a local browser, you can use
`http://localhost:8000/profile/calendar/callback`.

Set these in the server environment:

- `WIM_GOOGLE_CALENDAR_CLIENT_ID`
- `WIM_GOOGLE_CALENDAR_CLIENT_SECRET`
- `WIM_GOOGLE_CALENDAR_REDIRECT_URI`

Keep the client secret in local credentials or a deployment secret. Apply the
PostgreSQL migration and restart Wim. Use `--no-access-log` for Uvicorn so
OAuth authorization codes do not appear in request logs. Register your account
as a Google OAuth test user if the consent screen is in Testing.

In Wim, open **Profile → Google Calendar → Connect Google Calendar** and
complete consent. Wim uses the primary calendar. It checks free/busy and
reserves agreed times on the calendar. The scheduling confirmation goes out
in the AgentMail thread. Disconnecting in Profile deletes the stored token
from Wim. You can revoke the Google consent from your Google account.

When adding a Gmail or Google Workspace mailbox in Profile, you can also
select **Also connect Google Calendar for scheduling**. Wim saves the mailbox
first, then opens Google Calendar consent for the same address. If you skip
or decline Calendar consent, the mailbox stays connected.
