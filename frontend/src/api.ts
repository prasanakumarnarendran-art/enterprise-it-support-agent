export type Profile = { id: string; name: string; email: string };
export type Chat = { chat_id: string; title: string; created_at: string };
export type Message = { id: number; role: string; content: string };
export type Ticket = {
  ticket_id: string;
  description: string;
  status: string;
  created_at: string;
  chat_id: string;
};
export type Preview = {
  request_id: string;
  description: string;
  expires_at: string;
};
export type Session = {
  session_id: string;
  current: boolean;
  expires_at: string;
};
export type Reply = {
  chat_id: string;
  reply: string;
  ticket_request?: Preview;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  token = "",
  body?: unknown,
  method = body ? "POST" : "GET",
): Promise<T> {
  const headers = new Headers();
  if (token) headers.set("Authorization", "Bearer " + token);
  if (body) headers.set("Content-Type", "application/json");
  const res = await fetch("/api" + path, {
    method,
    headers,
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => null);
  if (!res.ok || data === null) {
    const detail = data?.detail;
    let message = typeof detail === "string" ? detail : detail?.[0]?.msg;
    if (res.status === 503 && message?.includes("OPENAI_API_KEY"))
      message =
        "AI chat needs an API key on the server. You can still open a support ticket.";
    throw new ApiError(
      res.status,
      message || "Cannot reach IT support. Check that the backend is running.",
    );
  }
  return data;
}
