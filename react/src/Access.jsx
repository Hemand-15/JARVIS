import { useCallback, useEffect, useState } from "react";
import { api } from "./api.js";

const KEY_FIELDS = [
  ["GEMINI_API_KEY", "Gemini key (free: aistudio.google.com/apikey)", " stayed-on-this-computer"],
  ["LIVEKIT_URL", "LiveKit URL, e.g. wss://yourproject.livekit.cloud", ""],
  ["LIVEKIT_API_KEY", "LiveKit API key", ""],
  ["LIVEKIT_API_SECRET", "LiveKit API secret", ""],
  ["JARVIS_VOICE_ID", "Optional: LiveKit voice ID", ""],
  ["EMAIL_ADDRESS", "Your email address (so JARVIS can send mail for you)", ""],
  ["EMAIL_APP_PASSWORD", "Email app password (Gmail: myaccount.google.com/apppasswords)", ""],
];

export default function Access({ status, toast }) {
  const [contacts, setContacts] = useState([]);
  const [memories, setMemories] = useState([]);
  const [sent, setSent] = useState([]);
  const [keys, setKeys] = useState({});

  const load = useCallback(async () => {
    try {
      const [c, m, o] = await Promise.all([api("/api/contacts"), api("/api/memories"), api("/api/outbox")]);
      setContacts(c.contacts || []);
      setMemories(m.memories || []);
      setSent(o.sent || []);
    } catch (error) {
      toast(error.message);
    }
  }, [toast]);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (work) => {
    try {
      await work();
    } catch (error) {
      toast(error.message);
    }
  };

  const desktopOnly = status?.mode === "desktop";

  return (
    <div className="tab">
      {status?.mode !== "cloud" && (
        <div className="card">
          <h2>Folders JARVIS can read</h2>
          <ul className="list">
            {(status?.folders || []).map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
          <p className="muted small">Change with JARVIS_FOLDERS in .env. JARVIS never deletes files or opens password/key files.</p>
        </div>
      )}

      <div className="card">
        <h2>Keys</h2>
        <p className="muted small">Paste a key and press Save. Keys stay on this computer and are never shown again. Leave a box empty to keep it.</p>
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const values = Object.fromEntries(Object.entries(keys).filter(([, v]) => (v || "").trim()));
            act(async () => {
              await api("/api/settings", values);
              setKeys({});
              toast("Keys saved.");
            });
          }}
        >
          {KEY_FIELDS.map(([name, placeholder]) =>
            desktopOnly || !name.startsWith("LIVEKIT") && !name.startsWith("JARVIS_VOICE") ? (
              <input
                key={name}
                name={name}
                type={name.includes("KEY") || name.includes("SECRET") || name.includes("PASSWORD") ? "password" : "text"}
                placeholder={placeholder}
                autoComplete="off"
                value={keys[name] || ""}
                onChange={(e) => setKeys({ ...keys, [name]: e.target.value })}
              />
            ) : null
          )}
          <div className="row">
            <button className="primary">Save keys</button>
          </div>
        </form>
      </div>

      <div className="card">
        <h2>Contacts</h2>
        <p className="muted small">JARVIS only messages or emails people saved here.</p>
        <ul className="list">
          {contacts.map((c) => (
            <li key={c.id}>
              <span className="grow">
                {c.name} <span className="muted">{c.phone || c.email}</span>
              </span>
              <button onClick={() => act(async () => { await api(`/api/contacts/${c.id}`, {}, "DELETE"); load(); })}>Delete</button>
            </li>
          ))}
        </ul>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.target);
            act(async () => {
              await api("/api/contacts", { name: d.get("name"), phone: d.get("phone"), email: d.get("email") });
              e.target.reset();
              load();
            });
          }}
        >
          <input name="name" placeholder="Name" required />
          <input name="phone" placeholder="Phone (with country code)" inputMode="tel" />
          <input name="email" type="email" placeholder="Email" />
          <button className="primary">Save contact</button>
        </form>
      </div>

      <div className="card">
        <h2>Sent by JARVIS</h2>
        <ul className="list">
          {sent.length === 0 && <li className="muted">Nothing sent yet.</li>}
          {sent.map((s, i) => (
            <li key={i}>
              <span className="grow">
                {s.kind} to {s.recipient}: {s.preview}
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="card">
        <h2>What JARVIS remembers</h2>
        <ul className="list">
          {memories.length === 0 && <li className="muted">Nothing remembered yet. Say “remember …”.</li>}
          {memories.map((m) => (
            <li key={m.id}>
              <span className="grow">{m.text}</span>
              <button onClick={() => act(async () => { await api(`/api/memories/${m.id}`, {}, "DELETE"); load(); })}>Delete</button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
