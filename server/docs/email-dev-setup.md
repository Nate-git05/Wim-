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
