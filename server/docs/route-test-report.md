# Route behavior and test report

The suite uses FastAPI's in-process HTTP transport. Provider calls are simulated. Database and cache coverage is noted in the results.

## Expected behavior

| Method and route | Expected behavior |
| --- | --- |
| POST /landing/register | Validate and save registration. Reject duplicate registration. |
| POST /auth/signup | Reject existing users. Send a verification code through the configured EmailEngine and return a pending token. |
| POST /auth/login | Reject a username and email mismatch. Send a code through the configured EmailEngine and return a pending token. |
| POST /auth/verify | Reject incorrect codes and record attempts. Valid signup creates a user before username setup. Valid login reuses the user's graph channel. |
| PATCH /auth/code | Require a verification token. Replace and send the code through the configured EmailEngine. |
| POST /auth/setup | Require a user session. Set the username and provision the AgentMail address. |
| PUT /auth/setup/policies | Require a user session and an active AgentMail address. Generate and save accepting and responding policies together. |
| PATCH /auth/logout | Require a user session, revoke it, and acknowledge logout. |
| GET /home/ | Return valid dashboard JSON and count active tickets and objectives. |
| GET /inbox/ | List the signed-in user's pending requests and resolved activity. |
| GET /inbox/{message_id} | Read an owned inbox message or intervention. |
| PATCH /inbox/{message_id}/read | Mark owned SQL inbox activity as read. |
| POST /inbox/{message_id}/respond | Save a decision once and resume the owned connected email conversation. |
| GET /network/ | Search and paginate the signed-in user's conversations, organizations, and people. |
| GET /network/threads/{thread_id} | Authorize SQL thread ownership before reading saved messages in chronological order. |
| GET /network/{tab}/{entry_id} | Return details only for entries in the signed-in user's network. |
| GET /objectives/ | Return the user's objectives, summary counts, and page cursors. |
| POST /objectives/ | Require an owned sending address and policy. Stage the objective and return 202. |
| GET /objectives/{objective_id} | Return owned objective and thread details. Reject invalid or foreign IDs. |
| PATCH /objectives/{objective_id}/cancel | Cancel an active, owned objective and record the time. |
| PATCH /objectives/{objective_id}/hand-back | Hand an active, owned objective back to the user and record the time. |
| GET /tickets/ | Return pending ticket previews with page cursors and sender addresses. |
| GET /tickets/{ticket_id} | Return owned ticket details and email key. Reject a foreign key. |
| GET /tickets/{ticket_id}/email | Return the original cached email. Reject a foreign key. |
| POST /tickets/{ticket_id}/delegate | Claim the pending ticket, save its delegation, and run the agent after commit. |
| DELETE /tickets/{ticket_id} | Remove the pending ticket and acknowledge. Return 404 when absent. |
| GET /profile/ | Return user and agent details and connected mailboxes. Use null for the list and count when empty. |
| GET /profile/channels | Return owned communication channels and their policy summaries. |
| GET /profile/calendar | Return the user's Google Calendar connection status. |
| POST /profile/calendar/connect | Create a browser-bound Google consent session for the authenticated user. |
| GET /profile/calendar/callback | Validate and consume OAuth state and save encrypted offline credentials. |
| DELETE /profile/calendar | Remove the authenticated user's Calendar connection. |
| POST /profile/emails/connect | Reject invalid or already-connected addresses. Return a hosted OAuth2 URL for new mailboxes. |
| GET /profile/emails/callback | Verify the pending token and EmailEngine account, then save and link the mailbox. |
| PUT /profile/emails/{account_id}/policies | Validate prompts and ownership. Save both generated policies together. |
| POST /webhook/AgentMail/recieved | Verify the signature and handle each inbound inbox message once on sequential retries. |
| POST /webhook/AgentMail/events | Verify the signature and record supported events. |
| POST /webhook/EmailEngine/received | Verify the signature and event ID. Skip processed retries and allow a failed attempt to retry. |
| POST /webhook/EmailEngine/events | Verify the signature, record delivery events, and skip processed retries. |

## Retest after fixes

All 48 tests passed with live Redis and zero skips. Each original finding passed its focused route test before the full run. The PostgreSQL migration allowing signup before username selection also completed on the dev database.

- Home now serializes the date as an ISO 8601 string and counts active tickets and objectives.
- Signup, login, and both resend branches use the configured EmailEngine URL.
- Signup can save a user before username selection. Returning-user verification reuses the existing graph channel.
- Two additional onboarding regressions were reproduced and fixed. Setup saves the mailbox node before linking it. Successful verification consumes the code, and a new login code replaces an older pending challenge.

The suite used simulated EmailEngine and AgentMail calls. Live email delivery and mailbox consent were not exercised.

## Results from the original audit

Ran `WIM_TEST_REDIS_PORT=16379 .venv/bin/python -B -m unittest discover -s config/tests -q` with a disposable Redis instance. The run reported **45 tests, 40 passes, five expected failures, and zero skips**. The first contract run reproduced the failures before they were marked as expected. OpenAPI matched all **26** documented application routes.

| Route group | Verified behavior |
| --- | --- |
| Registration | Successful insert and duplicate rejection. |
| Authentication | Duplicate signup, mismatched login, incorrect verification code, username collision, and logout passed. The configured send URL, signup verification, and returning-user graph behavior failed the contract checks below. |
| Home | Response construction and active-job queries both failed. |
| Objectives | Staging and outbound correlation, list pagination and counts, owned detail, cancel and hand-back, and missing active records. |
| Tickets | List, detail, and original email through real Redis, including cursors and foreign keys. Decline removes the exact cached entry. Delegation restores it when a policy is missing and calls the agent only after commit on success. |
| Profile | Connected and empty mailbox responses, hosted form request and callback, duplicate and mismatched account rejection, graph-linking branches, and policy validation, creation, and updates. |
| Webhooks | AgentMail inbound signature rejection and rejection-event caching. EmailEngine inbound failure and retry, delivery deduplication, and rejection of an invalid signature. |

Redis ran live for the ticket reads and Profile OAuth state. The tests simulated PostgreSQL and Neo4j operations, provider authorization, email delivery, and model runs. A live setup success path, a real AgentMail inbound delivery, and a full email round trip remain unverified. The tests live under the existing ignored `config/tests/` directory.

## Defects reproduced in the original audit

| Route | Observed behavior | Cause |
| --- | --- | --- |
| GET /home/ | Pydantic raises `ValidationError` in `HomePageInfo.current_date`, which produces HTTP 500. | The route passes a `datetime` to a field declared as `str`. [Home response](../application/routes/pages/home/home_page.py#L152) |
| GET /home/ | Both queries compiled with a `COMPLETED` filter for the displayed active-job count. | The count uses completed tickets and completed objectives. [Home queries](../application/routes/pages/home/home_page.py#L73) |
| POST /auth/signup, POST /auth/login, PATCH /auth/code | All three attempted to send to `https://emailengine.example.com` despite the injected EmailEngine URL. | Each handler builds the URL with a hard-coded example hostname. The automatic resend branch in verification has the same hostname by inspection. [Signup](../application/routes/auth/onboard/signup.py#L106) · [Login](../application/routes/auth/login.py#L107) · [Code resend](../application/routes/auth/onboard/verify.py#L238) · [Automatic resend](../application/routes/auth/onboard/verify.py#L76) |
| POST /auth/verify, new user | Returns HTTP 500 with “Unable to create your account” when the flush enforces the model’s username constraint. | Signup creates the user without a username. The PostgreSQL model declares `username` as `NOT NULL`, and the separate setup route sets it later. The test simulated that constraint. [Verification insert](../application/routes/auth/onboard/verify.py#L150) · [User model](../models/relational/users/user.py#L31) |
| POST /auth/verify, returning user | The login branch calls the graph constructor and saves a new channel even when the user's channel already exists. | Channel creation runs for both verification types. The graph model declares `user_id` unique, so a duplicate save can fail against Neo4j. The test observed the attempted duplicate write with a mock. [Channel save](../application/routes/auth/onboard/verify.py#L194) · [Graph constraint](../models/graph/users/user_channel.py#L19) |

The retest above records the fixes and their verification.
