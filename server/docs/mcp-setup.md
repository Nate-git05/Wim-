# Connect Wim to Claude or ChatGPT

Use the public HTTPS URL of the running Wim preview followed by `/mcp`. In Claude, add it as a remote custom connector. In ChatGPT, add it as an app with OAuth in developer mode, where supported. Both clients discover Wim's OAuth endpoints and register automatically. Sign in to Wim when the consent screen opens, then choose **Allow access**.

| Tool | What it does |
| --- | --- |
| `create_objective` | Starts an objective through a communication channel that belongs to the signed-in user. |
| `delegate_ticket` | Delegates a pending ticket identified by its ID or exact title. |
| `list_pending_requests` | Lists pending Wim Inbox requests. Dedicated AgentMail confirmations are delivered by email. |
| `read_email` | Reads a pending ticket's original email or the inbound email attached to a pending Inbox confirmation. |
| `respond_to_confirmation` | Submits a decision and optional instructions and resumes the original conversation. |

Before using a write tool, review the proposed action in the AI app and explicitly approve it. A write can cause Wim to send email.

A Codespace preview uses its forwarded port 8000 origin as the issuer. For a custom HTTPS origin, set `WIM_MCP_PUBLIC_URL` to the origin without `/mcp`. If enabling the endpoint outside the preview, provide the same-origin sign-in UI (served at `/mockup/` in development) and preserve the `mcp_request` handoff to the consent screen.
