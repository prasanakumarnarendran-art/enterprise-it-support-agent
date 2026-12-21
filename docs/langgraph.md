# Step 10 · LangGraph support workflow

Sign in and select **LangGraph agent** below the message field. The API equivalent is POST /langgraph/chat with the same bearer token and message and optional chat_id as POST /chat.

```mermaid
flowchart TD
    start([Start]) --> classify
    classify -->|Wi-Fi or VPN| diagnostic
    classify -->|Ticket with ID| ticket_status
    classify -->|Open a ticket for an issue| request_review
    classify -->|General question| general_help
    classify -->|Clarification needed| finish([End])
    diagnostic --> finish
    ticket_status --> finish
    request_review --> finish
    general_help --> finish
```

| Try this message | Expected behavior |
| --- | --- |
| My Wi-Fi keeps dropping | Simulated wireless diagnostic |
| My VPN is down | Simulated VPN diagnostic |
| My VPN and Wi-Fi are down | Asks which to check first |
| Open a ticket for VPN disconnections | Prepares a preview for employee approval |
| Track ticket followed by the ticket UUID | Reads only the current employee's ticket |
| How can I install a printer? | Uses OpenAI and requires a configured API key |

The classifier uses English keywords and explicit request patterns. It reads only the latest message. General help receives the existing conversation context. Local routes do not send requests to OpenAI.

The graph runs once per turn. Its typed state carries messages, route, optional ticket ID, draft and reply. The signed-in employee and database connection come from server-side runtime context. PostgreSQL stores the conversation history. The graph does not save intermediate checkpoints.

The routing graph hands the draft to a [separate persistent LangGraph review workflow](tickets.md). All three entry points (manual, LangChain and LangGraph) share this approval boundary. It pauses with interrupt and resumes using the authenticated employee decision. Pending previews survive restarts for up to 15 minutes.
