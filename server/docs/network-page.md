# Wim Network page

The Network page gives users a searchable view of the conversations, organizations, and communication addresses in their Wim network. Users can discover contacts and relationships, then open the history of a specific conversation.

## Search and storage

Neo4j stores the relationships between communication addresses, organizations, and conversations. The Network page will use a vector database, preferably Qdrant, for semantic search. Users should be able to find relevant conversations, people, and organizations even when they only remember the topic or context.

## Conversations

- List conversations in the authenticated user’s network with pagination.
- When a user selects a conversation, return its name, description, participants, thread count, and thread list.
- When a user selects a thread, return its communication history in chronological order.

## Organizations

- List organizations that have communicated with one of the user’s communication addresses, with pagination.
- When a user selects an organization, return its information and the affiliated email addresses and other supported communication addresses that have communicated with the user.

## People

- List individual communication addresses in the user’s network, including addresses whose owners have yet to register with Wim.
- When a user selects an address, return its information and the conversations it participates in within the user’s network.

## Access scope

Scope every search, list, and detail request to the authenticated user’s authorized network. An organization or communication address can be shared across users in Neo4j. That shared node does not grant access to another user’s conversations, threads, or messages. Apply the same access rules to semantic search results before returning any data to the client.

## Backend design

- Start graph traversal from communication addresses owned by the signed-in user. For an organization, return only affiliated addresses that have communicated with one of those channels.
- Check ownership of each SQL conversation thread before reading its messages. Use the SQL thread ID to retrieve the message documents, ordered by their creation time.
- Index searchable network entries in Qdrant with an owner ID, entity type, and entity ID. Filter by owner and entity type during search, then verify each match against the authorized graph or SQL records before returning it.
- The current Neo4j conversation model stores one SQL thread ID per conversation node. To support multiple threads in a single Network conversation, define a conversation-to-thread association before building the thread count and list.
