import { useCallback, useEffect, useRef, useState } from "react";
import { alarmSound, api, setLoginHandler, speak, SpeechRec, STOP_WORDS, WAKE } from "./api.js";
import Ball from "./Ball.jsx";
import Today from "./Today.jsx";
import Access from "./Access.jsx";

const IDLE_SECONDS = 60;
let bubbleSeq = 0;
let viewerPromise = null;

function loadViewer() {
  if (window.JarvisViewer) return Promise.resolve();
  viewerPromise ||= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "/viewer.js";
    script.onload = resolve;
    script.onerror = () => {
      viewerPromise = null;
      reject(new Error("The 3D viewer did not load."));
    };
    document.head.append(script);
  });
  return viewerPromise;
}

function MediaItem({ item }) {
  const holderRef = useRef(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (item.kind !== "model" || !holderRef.current) return undefined;
    let cancelled = false;
    loadViewer()
      .then(() => {
        if (!cancelled && holderRef.current && window.JarvisViewer) {
          holderRef.current.textContent = "";
          window.JarvisViewer.show(holderRef.current, item.url);
        }
      })
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [item]);
  if (!/^\/creations\/[\w.-]+$/.test(item.url || "")) return null;
  if (item.kind === "image") {
    return (
      <span>
        <img className="creation" src={item.url} alt={item.title || "Picture"} />
        <a href={item.url} download={item.url.split("/").pop()}>Download picture</a>
      </span>
    );
  }
  return (
    <span>
      <div className="creation model" ref={holderRef}>{error || "Loading 3D model…"}</div>
      <em>Drag to turn it, pinch or scroll to zoom.</em>
      <a href={item.url} download={item.url.split("/").pop()}>Download 3D model (.glb)</a>
    </span>
  );
}

export default function App() {
  const [needsLogin, setNeedsLogin] = useState(false);
  const [loginCode, setLoginCode] = useState("");
  const [loginError, setLoginError] = useState("");
  const [status, setStatus] = useState(null);
  const [tab, setTab] = useState("today");
  const [bubbles, setBubbles] = useState([]);
  const [input, setInput] = useState("");
  const [toasts, setToasts] = useState([]);
  const [ballState, setBallState] = useState("idle");
  const [stateLabel, setStateLabel] = useState("Tap Talk to speak, or type below");
  const [voiceOn, setVoiceOn] = useState(false);
  const [wakeOn, setWakeOn] = useState(false);
  const [soundNeeded, setSoundNeeded] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [installPrompt, setInstallPrompt] = useState(null);
  const [notifPerm, setNotifPerm] = useState(
    () => (typeof Notification !== "undefined" ? Notification.permission : "unsupported")
  );

  const logRef = useRef(null);
  const audioBoxRef = useRef(null);
  const voiceRef = useRef({ mode: "off", run: 0, room: null, recognizer: null, idle: null, last: 0 });
  const wakeRef = useRef({ on: false, recognizer: null, timer: null, pending: null });
  const liveIds = useRef(new Map());
  const lastNoteRef = useRef(null);
  const statusRef = useRef(status);
  statusRef.current = status;

  const toast = useCallback((text, keep = false) => {
    const id = ++bubbleSeq;
    setToasts((t) => [...t, { id, text }]);
    if (!keep) setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 9000);
  }, []);

  const setState = useCallback((kind, label) => {
    setBallState(kind);
    if (label !== undefined) setStateLabel(label);
  }, []);

  const addBubble = useCallback((who, text, extra = {}) => {
    const id = ++bubbleSeq;
    setBubbles((b) => [...b, { id, who, text, ...extra }]);
    return id;
  }, []);

  const updateBubble = useCallback((id, patch) => {
    setBubbles((b) => b.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  }, []);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [bubbles]);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await api("/api/status"));
    } catch (error) {
      toast(error.message);
    }
  }, [toast]);

  /* ---------- auth gate (hosted installs) ---------- */
  useEffect(() => {
    setLoginHandler(() => setNeedsLogin(true));
    fetch("/api/auth")
      .then((r) => r.json())
      .then((d) => {
        if (d.required && !d.ok) setNeedsLogin(true);
        else loadStatus();
      })
      .catch(() => loadStatus());
  }, [loadStatus]);

  const submitLogin = async (e) => {
    e.preventDefault();
    setLoginError("");
    try {
      const r = await fetch("/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Jarvis": "1" },
        body: JSON.stringify({ code: loginCode }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data.error || "That code is not right.");
      setNeedsLogin(false);
      loadStatus();
    } catch (error) {
      setLoginError(error.message);
    }
  };

  /* ---------- chat ---------- */
  const ask = useCallback(
    async (message) => {
      addBubble("me", message);
      setState("thinking", "Thinking…");
      try {
        const result = await api("/api/chat", { message });
        addBubble("jarvis", result.reply, {
          actions: result.actions || [],
          sources: result.sources || [],
          media: result.media || [],
        });
        setRefreshKey((k) => k + 1);
        return result.reply;
      } catch (error) {
        addBubble("jarvis", error.message, { error: true });
        return error.message;
      }
    },
    [addBubble, setState]
  );

  /* ---------- browser voice ---------- */
  const listenOnce = useCallback(
    (waitMs, onPartial) =>
      new Promise((resolve) => {
        if (!SpeechRec) return resolve("");
        const recognizer = new SpeechRec();
        Object.assign(recognizer, { lang: "en-IN", interimResults: true, continuous: false });
        let finished = "";
        const timer = setTimeout(() => {
          try { recognizer.stop(); } catch { /* already stopped */ }
        }, waitMs);
        recognizer.onresult = (event) => {
          clearTimeout(timer);
          let partial = "";
          finished = "";
          for (const result of event.results) {
            if (result.isFinal) finished += result[0].transcript;
            else partial += result[0].transcript;
          }
          if (onPartial) onPartial(finished || partial);
        };
        recognizer.onerror = () => {};
        recognizer.onend = () => {
          clearTimeout(timer);
          resolve(finished.trim());
        };
        voiceRef.current.recognizer = recognizer;
        try {
          recognizer.start();
        } catch {
          resolve("");
        }
      }),
    []
  );

  const stopVoice = useCallback(async () => {
    const voice = voiceRef.current;
    voice.run += 1;
    clearInterval(voice.idle);
    voice.idle = null;
    window.speechSynthesis?.cancel();
    try { voice.recognizer?.abort(); } catch { /* not started */ }
    voice.recognizer = null;
    if (voice.room) {
      const room = voice.room;
      voice.room = null;
      await room.disconnect().catch(() => {});
      document.querySelectorAll(".agent-audio").forEach((n) => n.remove());
    }
    voice.mode = "off";
    setVoiceOn(false);
    setSoundNeeded(false);
    if (wakeRef.current.on) startStandby();
    else setState("idle", "Tap Talk to speak, or type below");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setState]);

  const browserConversation = useCallback(
    async (command, run, greeted = false) => {
      if (!SpeechRec) {
        toast("Talking needs Google Chrome or Microsoft Edge. You can still type.", true);
        return stopVoice();
      }
      voiceRef.current.mode = "browser";
      if (!command && !greeted) {
        addBubble("jarvis", statusRef.current?.wake_reply || "Yes boss, how can I help you?");
        setState("speaking", statusRef.current?.wake_reply);
        await speak(statusRef.current?.wake_reply || "Yes boss");
      }
      while (run === voiceRef.current.run) {
        if (!command) {
          setState("listening", "I'm listening…");
          command = await listenOnce(9000, (t) => setStateLabel(t || "I'm listening…"));
        }
        if (run !== voiceRef.current.run) return;
        if (!command || STOP_WORDS.test(command)) break;
        const reply = await ask(command);
        command = "";
        if (run !== voiceRef.current.run) return;
        setState("speaking", "Speaking…");
        await speak(reply);
      }
      if (run === voiceRef.current.run) await stopVoice();
      return undefined;
    },
    [addBubble, ask, listenOnce, setState, stopVoice, toast]
  );

  const startLiveKit = useCallback(
    async (command, run, greeted, greeting) => {
      const { Room, RoomEvent } = window.LivekitClient;
      setState("thinking", "Connecting…");
      const access = await api("/api/voice/token", { greeted });
      const room = new Room({ adaptiveStream: true, dynacast: true });
      const voice = voiceRef.current;
      voice.room = room;
      voice.last = Date.now();
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind !== "audio") return;
        const audio = track.attach();
        audio.className = "agent-audio";
        (audioBoxRef.current || document.body).append(audio);
      });
      room.on(RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((n) => n.remove()));
      room.on(RoomEvent.AudioPlaybackStatusChanged, () => setSoundNeeded(!room.canPlaybackAudio));
      room.on(RoomEvent.ParticipantAttributesChanged, (changed) => {
        const s = changed["lk.agent.state"];
        if (!s) return;
        voice.last = Date.now();
        const labels = { listening: "I'm listening…", thinking: "Thinking…", speaking: "Speaking…" };
        if (labels[s]) setState(s, labels[s]);
        if (s !== "speaking") setRefreshKey((k) => k + 1);
      });
      room.on(RoomEvent.Disconnected, () => {
        if (voice.room === room) stopVoice();
      });
      room.registerTextStreamHandler("lk.transcription", async (reader, participant) => {
        const seg = reader.info.attributes?.["lk.segment_id"] || reader.info.id;
        const who = participant.identity === room.localParticipant.identity ? "me" : "jarvis";
        let text = "";
        for await (const chunk of reader) {
          text += chunk;
          voice.last = Date.now();
          if (!text.trim()) continue;
          const existing = liveIds.current.get(seg);
          if (existing) updateBubble(existing, { text });
          else liveIds.current.set(seg, addBubble(who, text));
        }
      });
      await room.connect(access.url, access.token);
      if (run !== voice.run) return room.disconnect();
      await greeting;
      if (run !== voice.run) return;
      await room.localParticipant.setMicrophoneEnabled(true);
      const deadline = Date.now() + 12000;
      while (room.remoteParticipants.size === 0) {
        if (Date.now() > deadline) throw new Error("the voice agent did not join");
        await new Promise((r) => setTimeout(r, 250));
        if (run !== voice.run) return undefined;
      }
      voice.mode = "live";
      setSoundNeeded(!room.canPlaybackAudio);
      setState("listening", "Connected");
      if (command) {
        addBubble("me", command);
        voice.last = Date.now();
        await room.localParticipant.sendText(command, { topic: "lk.chat" });
      }
      voice.idle = setInterval(() => {
        const busy = ["speaking", "thinking"].includes(ballState) || room.localParticipant.isSpeaking;
        if (busy) voice.last = Date.now();
        else if (Date.now() - voice.last > IDLE_SECONDS * 1000) stopVoice();
      }, 3000);
      return undefined;
    },
    [addBubble, setState, stopVoice, updateBubble, ballState]
  );

  const activate = useCallback(
    async (command = "") => {
      const voice = voiceRef.current;
      if (voice.mode !== "off") return;
      voice.mode = "starting";
      setVoiceOn(true);
      const run = ++voice.run;
      stopStandby();
      const greeted = !command;
      let greeting = Promise.resolve();
      if (greeted) {
        const reply = statusRef.current?.wake_reply || "Yes boss, how can I help you?";
        addBubble("jarvis", reply);
        setState("speaking", reply);
        greeting = speak(reply);
      }
      if (statusRef.current?.voice && window.LivekitClient) {
        try {
          await startLiveKit(command, run, greeted, greeting);
          return;
        } catch (error) {
          if (run !== voice.run) return;
          toast(`LiveKit voice isn't available (${error.message}). Using the browser's voice.`);
          if (voice.room) {
            const room = voice.room;
            voice.room = null;
            await room.disconnect().catch(() => {});
          }
        }
      }
      await greeting;
      await browserConversation(command, run, greeted);
    },
    [addBubble, browserConversation, setState, startLiveKit, toast]
  );

  /* ---------- "Hey JARVIS" standby ---------- */
  const stopStandby = useCallback(() => {
    const wake = wakeRef.current;
    clearTimeout(wake.timer);
    clearTimeout(wake.pending);
    const recognizer = wake.recognizer;
    wake.recognizer = null;
    if (recognizer) {
      recognizer.onend = null;
      recognizer.onresult = null;
      try { recognizer.abort(); } catch { /* already stopped */ }
    }
  }, []);

  const startStandby = useCallback(() => {
    stopStandby();
    const wake = wakeRef.current;
    if (!wake.on || voiceRef.current.mode !== "off" || !SpeechRec) return;
    setState("standby", "Listening for “Hey JARVIS”");
    const recognizer = new SpeechRec();
    Object.assign(recognizer, { lang: "en-IN", continuous: true, interimResults: true });
    const fire = (text) => {
      clearTimeout(wake.pending);
      if (wake.recognizer !== recognizer) return;
      const match = text.match(WAKE);
      activate(match ? text.slice(match.index + match[0].length).trim() : "");
    };
    recognizer.onresult = (event) => {
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const text = result[0].transcript;
        const match = text.match(WAKE);
        if (!match) continue;
        clearTimeout(wake.pending);
        if (result.isFinal) return fire(text);
        const rest = text.slice(match.index + match[0].length).trim();
        wake.pending = setTimeout(() => fire(text), rest ? 2500 : 800);
        return undefined;
      }
      return undefined;
    };
    recognizer.onerror = (event) => {
      if (["not-allowed", "service-not-allowed", "audio-capture"].includes(event.error)) {
        wake.on = false;
        setWakeOn(false);
        toast("I can't use the microphone. Allow it in the browser address bar, then turn “Hey JARVIS” on again.", true);
      }
    };
    recognizer.onend = () => {
      wake.timer = setTimeout(startStandby, 400);
    };
    wake.recognizer = recognizer;
    try {
      recognizer.start();
    } catch {
      wake.timer = setTimeout(startStandby, 1500);
    }
  }, [activate, setState, stopStandby, toast]);

  const setWake = useCallback(
    (on) => {
      if (on && !SpeechRec) {
        toast("“Hey JARVIS” needs Google Chrome or Microsoft Edge.", true);
        return;
      }
      wakeRef.current.on = on;
      setWakeOn(on);
      try {
        localStorage.setItem("jarvis-wake", on ? "1" : "0");
      } catch { /* private window */ }
      if (on) startStandby();
      else {
        stopStandby();
        if (voiceRef.current.mode === "off") setState("idle", "Tap Talk to speak, or type below");
      }
    },
    [setState, startStandby, stopStandby, toast]
  );

  useEffect(() => {
    let saved = null;
    try {
      saved = localStorage.getItem("jarvis-wake");
    } catch { /* private window */ }
    if (saved === "1" && SpeechRec) {
      wakeRef.current.on = true;
      setWakeOn(true);
      startStandby();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* ---------- notifications (incl. Pomodoro phase ends) ---------- */
  useEffect(() => {
    if (needsLogin) return undefined;
    let stopped = false;
    const poll = async () => {
      try {
        const first = lastNoteRef.current === null;
        const { notifications } = await api("/api/notifications" + (first ? "" : `?after=${lastNoteRef.current}`));
        if (first) lastNoteRef.current = 0;
        for (const note of notifications) {
          lastNoteRef.current = note.id;
          if (first || stopped) continue;
          if (note.kind === "pomodoro" || note.kind === "reminder") alarmSound();
          toast(`${note.title}\n${note.body}`, note.kind === "reminder" || note.kind === "pomodoro");
          if (window.Notification?.permission === "granted") {
            try { new Notification(`JARVIS: ${note.title}`, { body: note.body }); } catch { /* unsupported */ }
          }
          if (voiceRef.current.mode === "off" && !note.spoken_by) {
            const { claimed } = await api(`/api/notifications/${note.id}/claim`, {});
            if (claimed) {
              stopStandby();
              await speak(note.speech);
              if (wakeRef.current.on) startStandby();
            }
          }
          setRefreshKey((k) => k + 1);
        }
      } catch {
        /* offline or logged out: try again next tick */
      }
    };
    poll();
    const timer = setInterval(poll, 5000);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }, [needsLogin, startStandby, stopStandby, toast]);

  /* ---------- PWA install prompt ---------- */
  useEffect(() => {
    const onPrompt = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("beforeinstallprompt", onPrompt);
    return () => window.removeEventListener("beforeinstallprompt", onPrompt);
  }, []);

  /* ---------- render helpers ---------- */
  const quickNames =
    status?.mode === "cloud"
      ? []
      : status?.mode === "phone"
        ? ["YouTube", "Instagram", "WhatsApp", "Gmail", "Maps", "Camera", "Settings"]
        : ["YouTube", "Instagram", "WhatsApp", "Gmail", "Calculator", "File Explorer"];

  if (needsLogin) {
    return (
      <div className="login-wrap">
        <form className="card login-card stack" onSubmit={submitLogin}>
          <h1>JARVIS</h1>
          <p className="muted">Enter your access code to open your assistant.</p>
          <input type="password" placeholder="Access code" autoComplete="current-password" required
            value={loginCode} onChange={(e) => setLoginCode(e.target.value)} />
          {loginError && <p role="alert">{loginError}</p>}
          <button className="primary">Open JARVIS</button>
        </form>
      </div>
    );
  }

  return (
    <>
      <header>
        <div className="brand">
          <span className="dot" />
          <h1>JARVIS</h1>
          <small>your personal AI · React app</small>
        </div>
        <div className="chips">
          <span className={`chip${status?.brain ? " ok" : ""}`}>{status ? (status.brain ? "Brain ready" : "Brain: add Gemini key") : "…"}</span>
          <span className={`chip${status?.voice ? " ok" : ""}`}>{status ? (status.voice ? "LiveKit voice" : "Browser voice") : "…"}</span>
          {notifPerm === "default" && (
            <button
              className="chip"
              onClick={async () => {
                try {
                  setNotifPerm(await Notification.requestPermission());
                } catch {
                  setNotifPerm("denied");
                }
              }}
            >
              Enable alerts
            </button>
          )}
          {installPrompt && (
            <button
              className="primary chip"
              onClick={async () => {
                installPrompt.prompt();
                await installPrompt.userChoice.catch(() => {});
                setInstallPrompt(null);
              }}
            >
              Install app
            </button>
          )}
        </div>
      </header>

      <main>
        <section className="card assistant">
          <Ball state={ballState} />
          <p className="state" aria-live="polite">{stateLabel}</p>
          <div className="row center">
            <button className="primary" onClick={() => (voiceOn ? stopVoice() : activate(""))}>
              {voiceOn ? "Stop" : "Talk to JARVIS"}
            </button>
            <button aria-pressed={wakeOn} onClick={() => setWake(!wakeOn)}>
              “Hey JARVIS”: {wakeOn ? "on" : "off"}
            </button>
            {soundNeeded && (
              <button
                className="primary"
                onClick={async () => {
                  await voiceRef.current.room?.startAudio().catch(() => {});
                  setSoundNeeded(false);
                }}
              >
                Enable sound
              </button>
            )}
          </div>
          {quickNames.length > 0 && (
            <div className="quick">
              {quickNames.map((name) => (
                <button
                  key={name}
                  onClick={async () => {
                    try { await api("/api/open", { name }); } catch (e) { toast(e.message); }
                  }}
                >
                  {name}
                </button>
              ))}
              {status?.mode === "desktop" && (
                <button onClick={async () => { try { await api("/api/lock", {}); } catch (e) { toast(e.message); } }}>
                  Lock screen
                </button>
              )}
            </div>
          )}
          <div className="log" ref={logRef}>
            {bubbles.map((b) => (
              <div key={b.id} className={`bubble ${b.who}${b.error ? " error" : ""}`}>
                {b.text}
                {b.actions?.length > 0 && <span className="used">Used: {b.actions.join(", ")}</span>}
                {(b.sources || []).filter((s) => /^https?:\/\//.test(s.url)).map((s) => (
                  <a key={s.url} href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>
                ))}
                {(b.media || []).map((item, i) => (
                  <MediaItem key={i} item={item} />
                ))}
              </div>
            ))}
          </div>
          <form
            className="row"
            onSubmit={async (e) => {
              e.preventDefault();
              const text = input.trim();
              if (!text) return;
              setInput("");
              await ask(text);
            }}
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask anything, or say “open YouTube”"
              autoComplete="off"
              maxLength={8000}
            />
            <button className="primary">Send</button>
          </form>
        </section>

        <section className="panels">
          <nav className="tabs">
            <button className={tab === "today" ? "on" : ""} onClick={() => setTab("today")}>Today</button>
            <button className={tab === "access" ? "on" : ""} onClick={() => setTab("access")}>Files, keys &amp; memory</button>
          </nav>
          {tab === "today" ? (
            <Today key={refreshKey} toast={toast} />
          ) : (
            <Access status={status} toast={toast} />
          )}
          <p className="muted small">
            Markets, Diet and Video studio are in the <a href="/classic" style={{ color: "var(--accent)" }}>classic interface</a> for now — this React app covers chat, voice, routines, reminders, tasks and the Pomodoro timer.
          </p>
        </section>
      </main>

      <div ref={audioBoxRef} hidden />
      <div id="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className="toast">
            <span>{t.text}</span>
            <button aria-label="Dismiss" onClick={() => setToasts((x) => x.filter((y) => y.id !== t.id))}>×</button>
          </div>
        ))}
      </div>
    </>
  );
}
