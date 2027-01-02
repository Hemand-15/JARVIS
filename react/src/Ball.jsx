import { useEffect, useRef } from "react";

// The JARVIS ball: concentric HUD rings around the name, sped up by voice state.
// (Ported from web/ball.js, which drew on #state's dataset; React passes state via a ref.)
export default function Ball({ state }) {
  const canvasRef = useRef(null);
  const stateRef = useRef(state);
  stateRef.current = state;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !canvas.getContext) return undefined;
    const ctx = canvas.getContext("2d");
    const RAD = Math.PI / 180;
    let size = 0;
    let speed = 1;
    let raf = 0;

    function arc(r, from, sweep, width, colour, cap) {
      ctx.beginPath();
      ctx.arc(0, 0, r, from * RAD, (from + sweep) * RAD);
      ctx.lineWidth = width;
      ctx.strokeStyle = colour;
      ctx.lineCap = cap || "butt";
      ctx.stroke();
    }

    function resize() {
      const box = canvas.getBoundingClientRect();
      const next = Math.max(60, Math.round(box.width * (window.devicePixelRatio || 1)));
      if (next !== size) {
        size = next;
        canvas.width = canvas.height = size;
      }
    }

    function draw(tms) {
      const t = tms / 1000;
      const s = stateRef.current;
      const goal = s === "speaking" ? 3.2 : s === "listening" ? 2.2 : s === "thinking" ? 2.6 : 1;
      speed += (goal - speed) * 0.05;
      const grow = s === "speaking" ? 1 + 0.03 * Math.sin(t * 9) : 1;
      resize();
      const u = size / 2;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, size, size);
      ctx.translate(u, u);
      ctx.scale(u * grow, u * grow);
      const px = 1 / u;
      ctx.save();

      const glow = ctx.createRadialGradient(0, 0, 0.2, 0, 0, 1);
      glow.addColorStop(0, "#02070d");
      glow.addColorStop(0.78, "#041019");
      glow.addColorStop(1, "#06202c");
      ctx.beginPath();
      ctx.arc(0, 0, 0.985, 0, 7);
      ctx.fillStyle = glow;
      ctx.fill();

      const a = t * speed * 12;
      ctx.save();
      ctx.rotate(-a * 0.35 * RAD);
      const shell = "#6fdcf0";
      arc(0.935, 8, 70, 0.026, shell);
      arc(0.935, 92, 100, 0.026, shell);
      arc(0.935, 205, 62, 0.026, shell);
      arc(0.935, 280, 66, 0.026, shell);
      arc(0.905, 98, 14, 0.05, "#c8f6ff");
      arc(0.905, 300, 10, 0.05, "#c8f6ff");
      arc(0.905, 160, 5, 0.05, "#c8f6ff");
      ctx.restore();

      ctx.save();
      ctx.rotate(a * 0.2 * RAD);
      ctx.strokeStyle = "rgba(190,238,248,.85)";
      ctx.lineWidth = Math.max(0.012, px * 1.2);
      ctx.lineCap = "butt";
      for (let k = 0; k < 72; k++) {
        if (k > 54 && k < 60) continue;
        const ang = k * 5 * RAD;
        const lng = k % 6 === 0;
        ctx.beginPath();
        ctx.moveTo(Math.cos(ang) * 0.79, Math.sin(ang) * 0.79);
        ctx.lineTo(Math.cos(ang) * (lng ? 0.87 : 0.84), Math.sin(ang) * (lng ? 0.87 : 0.84));
        ctx.stroke();
      }
      ctx.restore();

      ctx.save();
      ctx.rotate(a * 0.55 * RAD);
      for (let s2 = 0; s2 < 21; s2++) {
        const from = -20 + s2 * 12.4;
        const shade = 0.55 + 0.45 * Math.abs(Math.sin(s2 * 0.55));
        arc(0.675, from, 10.2, 0.15, `rgba(${Math.round(70 + 40 * shade)},${Math.round(165 + 55 * shade)},${Math.round(205 + 35 * shade)},0.92)`);
      }
      arc(0.755, -20, 258, 0.012, "#d9fbff");
      arc(0.595, -20, 258, 0.012, "#d9fbff");
      ctx.restore();

      ctx.save();
      ctx.rotate(-a * 0.8 * RAD);
      arc(0.555, 120, 62, 0.022, "#f2b632", "round");
      ctx.fillStyle = "#f6c544";
      for (const d of [5, 24, 43]) {
        ctx.beginPath();
        ctx.arc(Math.cos(d * RAD) * 0.555, Math.sin(d * RAD) * 0.555, 0.017, 0, 7);
        ctx.fill();
      }
      ctx.restore();

      ctx.save();
      ctx.rotate(a * 0.3 * RAD);
      arc(0.5, 0, 338, 0.045, "#f3fdff", "round");
      ctx.restore();
      arc(0.445, 0, 360, 0.01, "rgba(120,220,240,.5)");
      ctx.restore();

      ctx.save();
      ctx.setTransform(1, 0, 0, 1, u, u);
      ctx.shadowColor = "#7fe9ff";
      ctx.shadowBlur = size / 18;
      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = `700 ${u * 0.118 * grow}px "Segoe UI", system-ui, sans-serif`;
      if ("letterSpacing" in ctx) ctx.letterSpacing = `${u * 0.012}px`;
      ctx.fillText("J.A.R.V.I.S.", 0, u * 0.01, u * 0.8);
      ctx.restore();

      raf = requestAnimationFrame(draw);
    }
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, []);

  return <canvas ref={canvasRef} className="ball" aria-label="JARVIS" />;
}
