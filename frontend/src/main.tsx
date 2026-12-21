import { useState, useEffect, useRef, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { Usage, type UsageRows } from "./Usage";
import {
  Activity,
  ArrowRight,
  ArrowUp,
  ChevronDown,
  Eye,
  EyeOff,
  Headphones,
  Laptop,
  LockKeyhole,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  Monitor,
  Plus,
  RefreshCw,
  ShieldCheck,
  Ticket as TicketIcon,
  Trees,
  User,
  Wifi,
  X,
} from "lucide-react";
import {
  api,
  ApiError,
  type Profile,
  type Chat,
  type Ticket,
  type Message,
  type Preview,
  type Session,
  type Reply,
} from "./api";
import Landscape from "./Landscape";
import "./style.css";

const date = (value: string) =>
  new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const appName = "Enterprise IT Support Operations Agent";

function Brand() {
  return (
    <div className="brand">
      <Trees size={31} strokeWidth={2.3} />
      <span>{appName}</span>
    </div>
  );
}

type Login = { token: string; profile: Profile };
function App() {
  const [login, setLogin] = useState<Login>();
  const [note, setNote] = useState("");
  const [ready, setReady] = useState(false);
  function leave(message: string) {
    sessionStorage.removeItem("enterprise-it-support-session");
    setLogin(undefined);
    setNote(message);
  }
  useEffect(() => {
    const token = sessionStorage.getItem("enterprise-it-support-session");
    if (!token) {
      setReady(true);
      return;
    }
    api<Profile>("/me", token)
      .then((profile) => setLogin({ token, profile }))
      .catch(() => leave("Please sign in again."))
      .finally(() => setReady(true));
  }, []);
  if (!ready) return <p className="p-8">Opening workspace…</p>;
  return login ? (
    <Workspace {...login} leave={leave} />
  ) : (
    <Auth note={note} enter={setLogin} />
  );
}

function Auth({
  enter,
  note,
}: {
  enter: (login: Login) => void;
  note: string;
}) {
  const [register, toggle] = useState(false),
    [visible, show] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    const values = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (register) await api("/register", "", values);
      const { access_token: token } = await api<{ access_token: string }>(
        "/login",
        "",
        { email: values.email, password: values.password },
      );
      const profile = await api<Profile>("/me", token);
      sessionStorage.setItem("enterprise-it-support-session", token);
      enter({ token, profile });
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? "Check your email and password."
          : (err as Error).message,
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="auth">
      <aside className="poster">
        <Landscape />
        <div className="relative">
          <Brand />
          <h1>
            IT help, right
            <br />
            when you need it.
          </h1>
          <p>
            Find answers, get technical support and track your requests in one
            place.
          </p>
        </div>
      </aside>
      <section className="login">
        <Brand />
        <form onSubmit={submit}>
          <div className="stamp">
            <Headphones size={28} />
          </div>
          <h2>{register ? "Create an account" : "Welcome back"}</h2>
          <p>
            {register
              ? "Set up your employee support profile."
              : "Sign in to your IT support workspace."}
          </p>
          {note && !register && !error && <p role="status">{note}</p>}
          {register && (
            <label>
              Full name
              <div className="field">
                <User />
                <input
                  name="name"
                  placeholder="Your name"
                  required
                  autoComplete="name"
                  maxLength={100}
                />
              </div>
            </label>
          )}
          <label>
            Work email
            <div className="field">
              <Mail />
              <input
                type="email"
                name="email"
                required
                autoComplete="email"
                placeholder="you@company.com"
              />
            </div>
          </label>
          <label>
            Password
            <div className="field">
              <LockKeyhole />
              <input
                name="password"
                autoComplete={register ? "new-password" : "current-password"}
                required
                minLength={12}
                maxLength={128}
                type={visible ? "text" : "password"}
                placeholder={
                  register ? "At least 12 characters" : "Enter your password"
                }
              />
              <button
                type="button"
                aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => show(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="primary w-full mt-7">
            {busy ? "Please wait…" : register ? "Create account" : "Sign in"}
            <ArrowRight />
          </button>
          <div className="switch">
            {register ? "Already registered?" : "Need an account?"}{" "}
            <button
              disabled={busy}
              type="button"
              onClick={() => {
                toggle(!register);
                show(false);
                setError("");
              }}
            >
              {register ? "Sign in" : "Create account"}
            </button>
          </div>
        </form>
        <footer>
          <ShieldCheck size={17} /> Employee access only
        </footer>
      </section>
    </main>
  );
}

type Page = "Support chat" | "Tickets" | "Sessions" | "My usage";
function Workspace({
  token,
  profile,
  leave,
}: Login & { leave: (message: string) => void }) {
  const [usage, setUsage] = useState<UsageRows>([]);
  const [page, setPage] = useState<Page>("Support chat"),
    [drawer, setDrawer] = useState(false);
  const [chats, setChats] = useState<Chat[]>([]),
    [chatId, setId] = useState(""),
    [messages, setMessages] = useState<Message[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]),
    [sessions, setSessions] = useState<Session[]>([]);
  const [draft, setDraft] = useState(""),
    [issue, setIssue] = useState(""),
    [preview, setPreview] = useState<Preview>(),
    [pending, setPending] = useState<Preview[]>([]),
    [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, notify] = useState("");
  const [mode, setMode] = useState("/agent/chat"),
    [more, setMore] = useState(false),
    [older, setOlder] = useState(false),
    [moreTickets, setMoreTickets] = useState(false);
  const feed = useRef<HTMLDivElement>(null),
    box = useRef<HTMLTextAreaElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const call = <T,>(path: string, body?: unknown, method?: string) =>
    api<T>(path, token, body, method);
  async function perform(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    notify("");
    try {
      await action();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401)
        leave("Session expired. Please sign in again.");
      else setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function fetchChats(offset = 0) {
    const items = await call<Chat[]>("/chats?limit=21&offset=" + offset);
    setChats((old) => [...(offset ? old : []), ...items.slice(0, 20)]);
    setMore(items.length > 20);
  }
  async function fetchTickets(offset = 0) {
    if (!offset) setPending(await call<Preview[]>("/tickets/requests"));
    const items = await call<Ticket[]>("/tickets?limit=21&offset=" + offset);
    setTickets((old) => [...(offset ? old : []), ...items.slice(0, 20)]);
    setMoreTickets(items.length > 20);
  }
  async function load(id: string, before?: number) {
    const items = await call<Message[]>(
      "/chats/" +
        id +
        "/messages?limit=51" +
        (before ? "&before_id=" + before : ""),
    );
    setOlder(items.length > 50);
    setMessages((old) => [...items.slice(-50), ...(before ? old : [])]);
    if (!before) scrollEnd();
  }
  function scrollEnd() {
    requestAnimationFrame(() => {
      if (feed.current) feed.current.scrollTop = feed.current.scrollHeight;
    });
  }
  useEffect(() => {
    void perform(() => fetchChats());
    const expiry =
      JSON.parse(
        atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")),
      ).exp * 1000;
    const timer = setTimeout(
      () => leave("Session expired. Please sign in again."),
      Math.max(0, expiry - Date.now()),
    );
    return () => clearTimeout(timer);
  }, []);
  useEffect(() => {
    if (creating) dialog.current?.showModal();
    else dialog.current?.close();
  }, [creating]);
  function navigate(next: Page, id = "") {
    setDrawer(false);
    void perform(async () => {
      if (next === "Support chat") {
        if (id) await load(id);
        else {
          setMessages([]);
          setOlder(false);
        }
        setId(id);
        setDraft("");
      } else if (next === "Tickets") await fetchTickets();
      else if (next === "My usage") setUsage(await call<UsageRows>("/usage"));
      else setSessions(await call<Session[]>("/sessions"));
      setPage(next);
    });
  }
  function send() {
    const message = draft.trim();
    if (!message) return;
    void perform(async () => {
      const r = await call<Reply>(mode, {
        message,
        chat_id: chatId || undefined,
      });
      setId(r.chat_id);
      setDraft("");
      if (r.ticket_request) {
        setPreview(r.ticket_request);
        setCreating(true);
      }
      await load(r.chat_id);
      if (!chatId) await fetchChats();
    });
  }
  function decide(decision: "approve" | "decline") {
    if (!preview) return;
    void perform(async () => {
      const result = await call<Ticket | "declined">(
        "/tickets/requests/" + preview.request_id + "/decision",
        { decision },
      );
      setCreating(false);
      setPreview(undefined);
      setIssue("");
      if (result === "declined") {
        setPending((old) =>
          old.filter((item) => item.request_id !== preview.request_id),
        );
        notify("Request declined. No ticket created.");
        return;
      }
      setPage("Tickets");
      notify("Ticket created · " + result.ticket_id);
      await fetchTickets();
      await fetchChats();
    });
  }
  function openTicket() {
    setIssue(page === "Support chat" ? draft : "");
    setError("");
    setCreating(true);
  }
  function closeTicket() {
    if (!busy) {
      setCreating(false);
      setPreview(undefined);
      setError("");
    }
  }
  const selected = chats.find((c) => c.chat_id === chatId);
  const title =
    page === "Support chat" ? selected?.title || "Support chat" : page;
  return (
    <div className="workspace">
      {drawer && (
        <button
          aria-label="Close navigation"
          className="scrim"
          onClick={() => setDrawer(false)}
        />
      )}
      <aside className={"sidebar " + (drawer ? "shown" : "")}>
        <Brand />
        <button
          className="primary"
          disabled={busy}
          onClick={() => navigate("Support chat")}
        >
          <Plus />
          New chat
        </button>
        <button
          className={page === "Tickets" ? "active" : ""}
          disabled={busy}
          onClick={() => navigate("Tickets")}
        >
          <TicketIcon />
          My tickets
        </button>
        <button
          className={page === "My usage" ? "active" : ""}
          disabled={busy}
          onClick={() => navigate("My usage")}
        >
          <Activity />
          My usage
        </button>
        <button
          className={page === "Sessions" ? "active" : ""}
          disabled={busy}
          onClick={() => navigate("Sessions")}
        >
          <Monitor />
          Active sessions
        </button>
        <h4>Conversations</h4>
        <div className="history">
          {!chats.length && <p className="text-sm p-2">No conversations yet</p>}
          {chats.map((c) => (
            <button
              key={c.chat_id}
              title={c.title}
              className={
                page === "Support chat" && chatId === c.chat_id ? "active" : ""
              }
              disabled={busy}
              onClick={() => navigate("Support chat", c.chat_id)}
            >
              <MessageSquare />
              <span className="truncate">{c.title}</span>
            </button>
          ))}
          {more && (
            <button
              disabled={busy}
              onClick={() => perform(() => fetchChats(chats.length))}
            >
              Show more
            </button>
          )}
        </div>
        <div className="account">
          <b>{profile.name[0]}</b>
          <div className="truncate flex-1">
            <strong>{profile.name}</strong>
            <p className="truncate">{profile.email}</p>
          </div>
          <button
            aria-label="Sign out"
            title="Sign out"
            disabled={busy}
            onClick={() =>
              perform(async () => {
                await call("/logout", {}, "POST");
                leave("You signed out.");
              })
            }
          >
            <LogOut />
          </button>
        </div>
      </aside>
      <main className="desk">
        <header>
          <button
            className="mobile"
            onClick={() => setDrawer(true)}
            aria-label="Open navigation"
          >
            <Menu />
          </button>
          <strong className="truncate">{title}</strong>
          <button
            className="outlineBtn ml-auto"
            disabled={busy}
            onClick={openTicket}
          >
            <Plus />
            New ticket
          </button>
        </header>
        {!creating && error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        {page === "Support chat" ? (
          <>
            <div className="feed" ref={feed}>
              {!messages.length ? (
                <div className="welcome">
                  <div className="stamp">
                    <Trees size={32} />
                  </div>
                  <h2>Hello, {profile.name.split(" ")[0]}.</h2>
                  <p>What can we help you with today?</p>
                  <div className="suggestions">
                    {(
                      [
                        ["Wi-Fi issues", Wifi, "My Wi-Fi keeps disconnecting."],
                        [
                          "VPN access",
                          ShieldCheck,
                          "I cannot connect to the company VPN.",
                        ],
                        [
                          "Software help",
                          Laptop,
                          "I need help installing software.",
                        ],
                      ] as const
                    ).map(([label, Icon, prompt]) => (
                      <button
                        key={label}
                        disabled={busy}
                        onClick={() => {
                          setDraft(prompt);
                          box.current?.focus();
                        }}
                      >
                        <Icon />
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="thread">
                  {older && (
                    <button
                      disabled={busy}
                      onClick={() =>
                        perform(() => load(chatId, messages[0].id))
                      }
                    >
                      Load earlier messages
                    </button>
                  )}
                  {messages.map((m) => (
                    <div key={m.id} className={"bubble " + m.role}>
                      <strong>{m.role === "user" ? "You" : appName}</strong>
                      <div>{m.content}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div className="composer">
              <div className="inputbox">
                <textarea
                  aria-label="Message"
                  ref={box}
                  disabled={busy}
                  maxLength={4000}
                  placeholder="Describe your IT issue…"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (
                      e.key === "Enter" &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault();
                      send();
                    }
                  }}
                />
                <div className="flex items-center justify-between">
                  <div className="relative text-sm font-semibold text-emerald-800">
                    <select
                      aria-label="Chat mode"
                      disabled={busy}
                      value={mode}
                      className="appearance-none cursor-pointer py-2 pr-7"
                      onChange={(e) => {
                        setMode(e.target.value);
                        setError("");
                      }}
                    >
                      <option value="/agent/chat">LangChain agent</option>
                      <option value="/langgraph/chat">LangGraph agent</option>
                      <option value="/chat">Direct chat</option>
                    </select>
                    <ChevronDown
                      size={16}
                      className="absolute right-1 top-2.5 pointer-events-none"
                    />
                  </div>
                  <button
                    className="primary"
                    aria-label="Send message"
                    disabled={busy || !draft.trim()}
                    onClick={send}
                  >
                    <ArrowUp />
                  </button>
                </div>
              </div>
              <small>
                {busy
                  ? "Working…"
                  : "AI responses may be inaccurate. Never share passwords or codes."}
              </small>
            </div>
          </>
        ) : (
          <section className="list">
            <div className="flex justify-between items-center mb-6">
              <h2>
                {page === "Tickets"
                  ? "My tickets"
                  : page === "Sessions"
                    ? "Active sessions"
                    : page}
              </h2>
              <button
                aria-label="Refresh"
                disabled={busy}
                onClick={() => navigate(page)}
              >
                <RefreshCw />
              </button>
            </div>
            {page === "My usage" ? (
              <Usage rows={usage} />
            ) : page === "Tickets" ? (
              <>
                {pending.length > 0 && (
                  <section aria-label="Pending approvals" className="mb-6">
                    <h3>Pending approvals</h3>
                    {pending.map((item) => (
                      <article key={item.request_id}>
                        <small>Review before {date(item.expires_at)}</small>
                        <p>{item.description}</p>
                        <button
                          className="outlineBtn"
                          disabled={busy}
                          onClick={() => {
                            setError("");
                            setPreview(item);
                            setCreating(true);
                          }}
                        >
                          Review ticket
                        </button>
                      </article>
                    ))}
                  </section>
                )}
                {!tickets.length && !pending.length && (
                  <p>No tickets yet. Select New ticket to request help.</p>
                )}
                {tickets.map((t) => (
                  <article key={t.ticket_id}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="tag">{t.status.replace("_", " ")}</span>
                      <small>{date(t.created_at)}</small>
                    </div>
                    <p>{t.description}</p>
                    <small>ID · {t.ticket_id}</small>
                  </article>
                ))}
                {moreTickets && (
                  <button
                    disabled={busy}
                    onClick={() => perform(() => fetchTickets(tickets.length))}
                  >
                    Show more
                  </button>
                )}
              </>
            ) : (
              sessions.map((s) => (
                <article key={s.session_id}>
                  <strong>
                    {s.current ? "This session" : "Other session"}
                  </strong>
                  <p>Expires {date(s.expires_at)}</p>
                  <small>{s.session_id}</small>
                  <button
                    className="outlineBtn mt-3"
                    disabled={busy}
                    onClick={() =>
                      perform(async () => {
                        await call(
                          "/sessions/" + s.session_id,
                          undefined,
                          "DELETE",
                        );
                        if (s.current) leave("You signed out.");
                        else setSessions((old) => old.filter((x) => x !== s));
                      })
                    }
                  >
                    Sign out
                  </button>
                </article>
              ))
            )}
          </section>
        )}
      </main>
      <dialog
        ref={dialog}
        onCancel={(e) => {
          e.preventDefault();
          closeTicket();
        }}
      >
        <div className="flex justify-between items-center">
          <h3>{preview ? "Review ticket" : "New ticket"}</h3>
          <button disabled={busy} aria-label="Close" onClick={closeTicket}>
            <X />
          </button>
        </div>
        {preview ? (
          <>
            <p className="my-4 whitespace-pre-wrap">{preview.description}</p>
            <small>
              Approve before {date(preview.expires_at)}. You can reopen this
              request under My tickets until it expires.
            </small>
            <div className="flex gap-3 mt-6">
              <button
                className="outlineBtn"
                disabled={busy}
                onClick={() => decide("decline")}
              >
                Decline
              </button>
              <button
                className="primary"
                disabled={busy}
                onClick={() => decide("approve")}
              >
                Approve &amp; create
              </button>
            </div>
          </>
        ) : (
          <>
            <label>
              Describe the problem
              <textarea
                value={issue}
                maxLength={2000}
                onChange={(e) => setIssue(e.target.value)}
                placeholder="What happened?"
              />
            </label>
            <button
              className="primary mt-4"
              disabled={busy || !issue.trim()}
              onClick={() =>
                perform(async () =>
                  setPreview(
                    await call<Preview>("/tickets/requests", {
                      description: issue,
                      chat_id: (page === "Support chat" && chatId) || undefined,
                    }),
                  ),
                )
              }
            >
              Review request
              <ArrowRight />
            </button>
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </dialog>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
