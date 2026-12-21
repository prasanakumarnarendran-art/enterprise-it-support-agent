# Step 7 · Ticket walkthrough

Open [Swagger UI](http://127.0.0.1:8000/docs) and expand **Tickets**. The three ticket endpoints work without an OpenAI key.

## 1. Sign in

Use POST /login with your registered email and password. Copy only the access_token value into Authorize. If you have no account, use POST /register first.

## 2. Prepare a request

Choose POST /tickets/requests → Try it out. Replace the entire example body with

```json
{
  "description": "My VPN disconnects every five minutes."
}
```

Click Execute. Review the description and copy request_id from the response. No ticket exists yet. A chat_id is optional and must belong to you.

## 3. Approve or decline

Choose POST /tickets/requests/{request_id}/decision and paste the request ID into the path field. To create the ticket, submit

```json
{"decision": "approve"}
```

Alternatively, submit `{"decision":"decline"}` to discard the request. Each request can be used once. If the description is wrong, decline it and prepare another one.

## 4. Track the ticket

Copy ticket_id from the approval response into GET /tickets/{ticket_id}. The initial status is open. Only the owner can read it. Approved tickets are stored in PostgreSQL. This version has no external help desk or staff status update interface.

## Using the agent

With an OpenAI key configured, ask POST /agent/chat to open a ticket. Review ticket_request and use its request_id in step 3. A chat message cannot authorize creation. To look up status, include the ticket ID in your question.

## Recover a paused request

Close the preview and open **My tickets → Pending approvals → Review ticket**. After a server restart, sign in again with the same account. GET /tickets/requests returns only your unexpired previews. Each employee can have up to 20 pending requests. The original 15-minute deadline still applies after a restart.

The shared LangGraph review workflow calls interrupt with the exact preview. The authenticated decision endpoint verifies owner and expiry before calling Command(resume=...). The model cannot resume a request. A decline creates no ticket. Only approval allows the server to save the ticket in PostgreSQL.

If the database is interrupted during approval, check GET /tickets/{ticket_id} using the request ID. A saved ticket uses the same ID. If no ticket was saved, retry the same decision before expiry. A recorded approval cannot be changed to a decline.

## Local storage

Run one API worker. The SQLite checkpointer stores preview text, request IDs, employee IDs and expiry locally under backend/.checkpoints/. Keep this directory private and persistent. It is ignored by Git. Completed checkpoints are removed after processing. Expired ones are rejected and cleaned up on access. Sessions still expire on API restart.
