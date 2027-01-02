// Talks to the JARVIS server exactly like the classic web UI (web/app.js) always has.
let onLoginRequired = () => {};

export function setLoginHandler(fn) {
  onLoginRequired = fn;
}

export async function api(path, body, method) {
  const options = { method: method || (body !== undefined && body !== null ? "POST" : "GET"), headers: {} };
  if (options.method !== "GET") {
    options.headers = { "Content-Type": "application/json", "X-Jarvis": "1" };
    options.body = JSON.stringify(body || {});
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("JARVIS isn't running. Start him again and reload this page.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === 401 && data.error === "login") {
    onLoginRequired();
    throw new Error("Please enter your access code.");
  }
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

export const WAKE = /(?:\b(?:hey|hi|hay|hello|ok|okay)[\s,.!-]*(?:jarvis|jarvise|clerk|klark|clack|clock)\b|(?:हे|हेलो|हाय)\s*(?:जार्विस|क्लार्क))[\s,.!?:-]*/i;
export const STOP_WORDS = /^(stop|bye|goodbye|that's all|thank you jarvis|go to sleep)[.!]?$/i;
export const SpeechRec = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

// Browser text-to-speech (the React PWA replaces the APK, so there is no native bridge voice).
export function speak(text) {
  return new Promise((resolve) => {
    if (!window.speechSynthesis) {
      resolve();
      return;
    }
    const clean = (text || "").replace(/[*#_`>]/g, "").slice(0, 1200);
    if (!clean) return resolve();
    const utterance = new SpeechSynthesisUtterance(clean);
    const voices = speechSynthesis.getVoices();
    utterance.voice =
      voices.find((v) => /Ravi|Prabhat|Google UK English Male|David|Daniel|Rishi/i.test(v.name)) ||
      voices.find((v) => v.lang === "en-IN") ||
      null;
    utterance.rate = 1.03;
    const timer = setTimeout(done, 4000 + clean.length * 90); // some browsers never fire onend
    function done() {
      clearTimeout(timer);
      resolve();
    }
    utterance.onend = done;
    utterance.onerror = done;
    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
  });
}

let audioCtx = null;

// An audible alarm for timers/reminders, so the end is heard even if nobody reads the toast.
export function alarmSound() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    audioCtx ||= new Ctx();
    audioCtx.resume();
    [0, 0.45, 0.9].forEach((off) => {
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.0001, audioCtx.currentTime + off);
      gain.gain.exponentialRampToValueAtTime(0.25, audioCtx.currentTime + off + 0.05);
      gain.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + off + 0.35);
      osc.connect(gain).connect(audioCtx.destination);
      osc.start(audioCtx.currentTime + off);
      osc.stop(audioCtx.currentTime + off + 0.4);
    });
  } catch {
    /* browsers may block sound before any tap on the page */
  }
}

export const nice = (iso) =>
  iso ? new Date(iso).toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "";
