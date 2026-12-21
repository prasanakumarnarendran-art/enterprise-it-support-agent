# Step 8 · Conversations and sessions

Open [Swagger UI](http://127.0.0.1:8000/docs). Sign in through POST /login and paste the access_token value into Authorize. After a server restart, sign in again.

## Start or resume a chat

1. Run POST /chats with `{"title":"VPN support"}`. Copy the returned chat_id.
2. Run GET /chats to find your saved conversations, newest created first. Use limit and offset for another page.
3. To send a message, use POST /chat or POST /agent/chat. Replace the sample ID below with your own.

```json
{
  "chat_id": "00000000-0000-0000-0000-000000000000",
  "message": "My name is Priya. I need help connecting to the VPN."
}
```

4. Use the same chat_id for a follow-up. Omit it for a new conversation. Sending messages requires an OpenAI key. Creating and browsing chats works without one.
5. Run GET /chats/{chat_id}/messages to read the latest page in chronological order. For older messages, set before_id to the first ID on the current page.

PostgreSQL keeps the full history. For both model routes, the server sends up to 10 recent messages plus the current question. When there are more than 10 prior messages, it also includes a short extractive summary of older user messages. It takes up to 240 characters each from the first and four most recent older requests. Details outside those excerpts may be omitted.

## Manage logins

GET /sessions lists your session IDs, expiration times and current login. DELETE /sessions/{session_id} signs out the selected login. POST /logout signs out only this login.

The server tracks active sessions in memory for 30 minutes. Restarting the API clears sessions. Pending ticket requests remain in local SQLite until expiry. Saved chats and approved tickets stay in PostgreSQL. Another account receives 404 when requesting a private chat or revoking a session it does not own.
