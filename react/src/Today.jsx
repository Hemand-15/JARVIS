import { useCallback, useEffect, useState } from "react";
import { api, nice } from "./api.js";

export default function Today({ toast }) {
  const [routines, setRoutines] = useState({ today: [], week: [], all: [] });
  const [reminders, setReminders] = useState([]);
  const [tasks, setTasks] = useState({ tasks: [], open_count: 0, overdue_count: 0 });
  const [pomodoro, setPomodoro] = useState(null);
  const [taskForm, setTaskForm] = useState({ title: "", due: "", priority: "normal" });
  const [pomoForm, setPomoForm] = useState({ label: "", focus_minutes: 25, break_minutes: 5, cycles: 4 });

  const loadAll = useCallback(async () => {
    try {
      const [r, rem, t] = await Promise.all([
        api("/api/routines"),
        api("/api/reminders"),
        api("/api/tasks?status=open"),
      ]);
      setRoutines(r);
      setReminders(rem.reminders || []);
      setTasks(t);
    } catch (error) {
      toast(error.message);
    }
  }, [toast]);

  const loadPomo = useCallback(async () => {
    try {
      setPomodoro(await api("/api/pomodoro"));
    } catch {
      /* the card just stays quiet if the server is momentarily unreachable */
    }
  }, []);

  useEffect(() => {
    loadAll();
    loadPomo();
    const timer = setInterval(loadPomo, 1000); // live Pomodoro countdown
    return () => clearInterval(timer);
  }, [loadAll, loadPomo]);

  const act = async (work, after) => {
    try {
      await work();
      if (after) after();
    } catch (error) {
      toast(error.message);
    }
  };

  const doneCount = routines.today.filter((r) => r.done).length;

  return (
    <div className="tab">
      <div className="card">
        <div className="head">
          <h2>Routine tracker</h2>
          <span className="muted">{routines.today.length ? `${doneCount}/${routines.today.length} done` : ""}</span>
        </div>
        <ul className="list">
          {routines.today.length === 0 && <li className="muted">No routines today.</li>}
          {routines.today.map((r) => (
            <li key={r.id}>
              <input
                type="checkbox"
                checked={!!r.done}
                aria-label={`Done: ${r.name}`}
                onChange={(e) =>
                  act(async () => {
                    await api(`/api/routines/${r.id}/done`, { done: e.target.checked });
                    loadAll();
                  })
                }
              />
              <span className="grow">
                {r.name} {r.time ? `at ${r.time}` : ""} <span className="muted">(streak {r.streak})</span>
              </span>
              <button onClick={() => act(async () => { await api(`/api/routines/${r.id}`, {}, "DELETE"); loadAll(); })}>Delete</button>
            </li>
          ))}
        </ul>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.target);
            act(async () => {
              await api("/api/routines", { name: d.get("name"), time: d.get("time") || null, days: d.get("days") });
              e.target.reset();
              loadAll();
            });
          }}
        >
          <input name="name" placeholder="New routine, e.g. Morning walk" required />
          <input name="time" type="time" aria-label="Time" />
          <select name="days" aria-label="Days">
            <option value="daily">Every day</option>
            <option value="weekdays">Weekdays</option>
            <option value="weekends">Weekends</option>
          </select>
          <button className="primary">Add</button>
        </form>
        <div className="week">
          {(routines.week || []).map((d) => (
            <span key={d.day} className="muted" title={`${d.done}/${d.planned}`}>
              {d.label} {d.done}/{d.planned}
            </span>
          ))}
        </div>
      </div>

      <div className="card">
        <h2>Reminders</h2>
        <ul className="list">
          {reminders.length === 0 && <li className="muted">No upcoming reminders.</li>}
          {reminders.map((r) => (
            <li key={r.id}>
              <span className="grow">
                {r.text} <span className="muted">· {nice(r.due)}{r.repeat !== "none" ? ` · repeats ${r.repeat}` : ""}</span>
              </span>
              <button onClick={() => act(async () => { await api(`/api/reminders/${r.id}`, {}, "DELETE"); loadAll(); })}>Delete</button>
            </li>
          ))}
        </ul>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.target);
            act(async () => {
              await api("/api/reminders", { text: d.get("text"), at: d.get("at"), repeat: d.get("repeat") });
              e.target.reset();
              loadAll();
            });
          }}
        >
          <input name="text" placeholder="Remind me to…" required />
          <input name="at" type="datetime-local" aria-label="When" required />
          <select name="repeat" aria-label="Repeat">
            <option value="none">Once</option>
            <option value="daily">Daily</option>
            <option value="weekdays">Weekdays</option>
            <option value="weekly">Weekly</option>
          </select>
          <button className="primary">Remind me</button>
        </form>
      </div>

      <div className="card">
        <div className="head">
          <h2>Tasks</h2>
          <span className="muted">
            {tasks.open_count} open{tasks.overdue_count ? ` · ${tasks.overdue_count} overdue` : ""}
          </span>
        </div>
        <ul className="list">
          {(tasks.tasks || []).length === 0 && <li className="muted">No open tasks. All clear.</li>}
          {(tasks.tasks || []).map((t) => (
            <li key={t.id}>
              <span className="grow">
                {t.title}{" "}
                <span className="muted">
                  {t.due ? `due ${t.due}` : ""}{t.priority !== "normal" ? ` · ${t.priority}` : ""}
                </span>
              </span>
              <button onClick={() => act(async () => { await api(`/api/tasks/${t.id}/complete`, {}); loadAll(); })}>Done</button>
              <button onClick={() => act(async () => { await api(`/api/tasks/${t.id}`, {}, "DELETE"); loadAll(); })}>Delete</button>
            </li>
          ))}
        </ul>
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            act(async () => {
              await api("/api/tasks", { title: taskForm.title, due: taskForm.due || null, priority: taskForm.priority });
              setTaskForm({ title: "", due: "", priority: "normal" });
              loadAll();
            });
          }}
        >
          <input
            value={taskForm.title}
            onChange={(e) => setTaskForm({ ...taskForm, title: e.target.value })}
            placeholder="New task"
            required
          />
          <input type="date" value={taskForm.due} onChange={(e) => setTaskForm({ ...taskForm, due: e.target.value })} aria-label="Due date" />
          <select value={taskForm.priority} onChange={(e) => setTaskForm({ ...taskForm, priority: e.target.value })} aria-label="Priority">
            <option value="low">Low</option>
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
          <button className="primary">Add</button>
        </form>
      </div>

      <div className="card">
        <h2>Pomodoro focus timer</h2>
        <p className="muted small">JARVIS's own timer — it never uses your phone clock app.</p>
        {pomodoro && pomodoro.active ? (
          <p>
            <strong>
              {pomodoro.phase} cycle {pomodoro.cycle} of {pomodoro.cycles}
              {pomodoro.label ? ` — ${pomodoro.label}` : ""}
            </strong>{" "}
            · {pomodoro.remaining} left ({pomodoro.status})
          </p>
        ) : (
          <p className="muted">{pomodoro?.message || (pomodoro ? `Last Pomodoro: ${pomodoro.status}.` : "Loading…")}</p>
        )}
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            act(async () => {
              await api("/api/pomodoro/start", {
                label: pomoForm.label,
                focus_minutes: Number(pomoForm.focus_minutes),
                break_minutes: Number(pomoForm.break_minutes),
                cycles: Number(pomoForm.cycles),
              });
              loadPomo();
            });
          }}
        >
          <input value={pomoForm.label} onChange={(e) => setPomoForm({ ...pomoForm, label: e.target.value })} placeholder="Focus on… (optional)" />
          <label className="muted small">
            Focus{" "}
            <input type="number" min="1" max="480" style={{ width: 70 }} value={pomoForm.focus_minutes}
              onChange={(e) => setPomoForm({ ...pomoForm, focus_minutes: e.target.value })} /> min
          </label>
          <label className="muted small">
            Break{" "}
            <input type="number" min="0" max="120" style={{ width: 60 }} value={pomoForm.break_minutes}
              onChange={(e) => setPomoForm({ ...pomoForm, break_minutes: e.target.value })} /> min
          </label>
          <label className="muted small">
            Cycles{" "}
            <input type="number" min="1" max="12" style={{ width: 55 }} value={pomoForm.cycles}
              onChange={(e) => setPomoForm({ ...pomoForm, cycles: e.target.value })} />
          </label>
          <button className="primary">Start</button>
        </form>
        {pomodoro && pomodoro.active && (
          <div className="row">
            {pomodoro.status === "running" ? (
              <button onClick={() => act(async () => { await api("/api/pomodoro/pause", {}); loadPomo(); })}>Pause</button>
            ) : (
              <button onClick={() => act(async () => { await api("/api/pomodoro/resume", {}); loadPomo(); })}>Resume</button>
            )}
            <button onClick={() => act(async () => { await api("/api/pomodoro/stop", {}); loadPomo(); })}>Stop</button>
          </div>
        )}
      </div>
    </div>
  );
}
