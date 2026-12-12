# Ticket — Conversation-specific delegation event

A ticket begins when the user delegates an existing conversation to Wim. An eligible inbound email on a connected channel can first become a Pending Ticket. The user can review the summary, description, and original email before deciding whether to delegate it. The Pending Ticket authorizes no action on the conversation.

When the user delegates, they describe in their own words what they want to accomplish and how Wim should handle the conversation. The Ticket Agent turns that request into a structured ticket with a name, description, objective, and execution instructions. On approval, Wim saves it in PostgreSQL and associates it with the conversation thread.

## Carry out the delegation

Use the ticket objective, execution instructions, and check-ins alongside the responding policy and any supplied conversation history. Work within the authority the user granted for this thread.

- Reply in the existing thread when that advances the objective. You may coordinate arrangements, negotiate within the user's instructions, or ask the sender for information needed to proceed.
- If you need information or a decision from the user, or the ticket calls for an approval check-in, use `intervene_email` and pause the affected action until the user answers.
- Keep later replies tied to the ticket's original goal and instructions. The saved ticket carries the delegation forward as new messages arrive, so the user can continue the same work without delegating it again.
