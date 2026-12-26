/* The JARVIS ball on the page: concentric HUD rings (outer shell, tick marks, a segmented light-blue band,
   a white inner ring and a yellow marker) around the name. It stays in one place and the rings keep turning. */
(function () {
  const canvas = document.getElementById("ball");
  if (!canvas || !canvas.getContext) return;
  const ctx = canvas.getContext("2d");
  const RAD = Math.PI / 180;
  let size = 0, speed = 1;

  function arc(r, from, sweep, width, colour, cap) {
    ctx.beginPath();
    ctx.arc(0, 0, r, from * RAD, (from + sweep) * RAD);
    ctx.lineWidth = width; ctx.strokeStyle = colour; ctx.lineCap = cap || "butt";
    ctx.stroke();
  }
  function resize() {
    const box = canvas.getBoundingClientRect();
    const next = Math.max(60, Math.round(box.width * (window.devicePixelRatio || 1)));
    if (next !== size) { size = next; canvas.width = canvas.height = size; }
  }
  function draw(t) {
    const state = document.getElementById("state")?.dataset.state;
    const goal = state === "speaking" ? 3.2 : state === "listening" ? 2.2 : state === "thinking" ? 2.6 : 1;
    speed += (goal - speed) * 0.05;
    const grow = state === "speaking" ? 1 + 0.03 * Math.sin(t * 9) : 1;
    resize();
    const u = size / 2;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, size, size);
    ctx.translate(u, u);
    ctx.scale(u * grow, u * grow);
    const px = 1 / u;                       // one device pixel, in ball units
    ctx.save();

    // black glass disc with a cyan glow
    const glow = ctx.createRadialGradient(0, 0, 0.2, 0, 0, 1);
    glow.addColorStop(0, "#02070d"); glow.addColorStop(0.78, "#041019"); glow.addColorStop(1, "#06202c");
    ctx.beginPath(); ctx.arc(0, 0, 0.985, 0, 7); ctx.fillStyle = glow; ctx.fill();

    const a = t * speed * 12;               // degrees turned so far
    // outer shell: broken thin ring with small brackets
    ctx.save(); ctx.rotate(-a * 0.35 * RAD);
    const shell = "#6fdcf0";
    arc(0.935, 8, 70, 0.026, shell); arc(0.935, 92, 100, 0.026, shell); arc(0.935, 205, 62, 0.026, shell);
    arc(0.935, 280, 66, 0.026, shell);
    arc(0.905, 98, 14, 0.05, "#c8f6ff"); arc(0.905, 300, 10, 0.05, "#c8f6ff"); arc(0.905, 160, 5, 0.05, "#c8f6ff");
    ctx.restore();

    // tick marks
    ctx.save(); ctx.rotate(a * 0.2 * RAD);
    ctx.strokeStyle = "rgba(190,238,248,.85)"; ctx.lineWidth = Math.max(0.012, px * 1.2); ctx.lineCap = "butt";
    for (let k = 0; k < 72; k++) {
      if (k > 54 && k < 60) continue;
      const ang = k * 5 * RAD, long = k % 6 === 0;
      ctx.beginPath();
      ctx.moveTo(Math.cos(ang) * 0.79, Math.sin(ang) * 0.79);
      ctx.lineTo(Math.cos(ang) * (long ? 0.87 : 0.84), Math.sin(ang) * (long ? 0.87 : 0.84));
      ctx.stroke();
    }
    ctx.restore();

    // thick segmented light-blue band
    ctx.save(); ctx.rotate(a * 0.55 * RAD);
    for (let s = 0; s < 21; s++) {
      const from = -20 + s * 12.4, shade = 0.55 + 0.45 * Math.abs(Math.sin(s * 0.55));
      arc(0.675, from, 10.2, 0.15, `rgba(${Math.round(70 + 40 * shade)},${Math.round(165 + 55 * shade)},${Math.round(205 + 35 * shade)},0.92)`);
    }
    arc(0.755, -20, 258, 0.012, "#d9fbff"); arc(0.595, -20, 258, 0.012, "#d9fbff");
    ctx.restore();

    // yellow marker with dots
    ctx.save(); ctx.rotate(-a * 0.8 * RAD);
    arc(0.555, 120, 62, 0.022, "#f2b632", "round");
    ctx.fillStyle = "#f6c544";
    for (const d of [5, 24, 43]) { ctx.beginPath(); ctx.arc(Math.cos(d * RAD) * 0.555, Math.sin(d * RAD) * 0.555, 0.017, 0, 7); ctx.fill(); }
    ctx.restore();

    // white inner ring
    ctx.save(); ctx.rotate(a * 0.3 * RAD);
    arc(0.5, 0, 338, 0.045, "#f3fdff", "round");
    ctx.restore();
    arc(0.445, 0, 360, 0.01, "rgba(120,220,240,.5)");

    // the name
    ctx.restore();
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, u, u);
    ctx.shadowColor = "#7fe9ff"; ctx.shadowBlur = size / 18;
    ctx.fillStyle = "#ffffff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `700 ${u * 0.118 * grow}px "Segoe UI", system-ui, sans-serif`;
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${u * 0.012}px`;
    ctx.fillText("J.A.R.V.I.S.", 0, u * 0.01, u * 0.8);
    ctx.restore();
    requestAnimationFrame((n) => draw(n / 1000));
  }
  requestAnimationFrame((n) => draw(n / 1000));
})();
