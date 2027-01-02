package app.jarvis.assistant;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.view.View;

/**
 * The JARVIS ball: concentric HUD rings (a broken outer shell, tick marks, a segmented light-blue band,
 * a white inner ring and a yellow marker) around the name. The rings keep turning, faster while it listens.
 */
public class BallView extends View {

    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private boolean active;
    private double speed = 1;
    private double angle;
    private long last;

    /** Speeds up and glows while JARVIS is listening or working. */
    public void setActive(boolean on) { active = on; invalidate(); }

    public BallView(Context context) {
        super(context);
        stroke.setStyle(Paint.Style.STROKE);
        fill.setStyle(Paint.Style.FILL);
        text.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
        text.setTextAlign(Paint.Align.CENTER);
        text.setLetterSpacing(0.08f);
        setLayerType(LAYER_TYPE_HARDWARE, null);
    }

    /** One arc of a ring: radius r (ball units, 1 = the edge), degrees, thickness, colour. */
    private void arc(Canvas c, float u, float r, float from, float sweep, float width, int color, boolean round) {
        stroke.setColor(color);
        stroke.setStrokeWidth(Math.max(1f, width * u));
        stroke.setStrokeCap(round ? Paint.Cap.ROUND : Paint.Cap.BUTT);
        box.set(-r * u, -r * u, r * u, r * u);
        c.drawArc(box, from, sweep, false, stroke);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        long now = System.currentTimeMillis();
        double dt = last == 0 ? 0.03 : Math.min(0.1, (now - last) / 1000.0);
        last = now;
        speed += ((active ? 3.0 : 1.0) - speed) * 0.08;
        angle += dt * 12 * speed;
        float a = (float) angle;

        float size = Math.min(getWidth(), getHeight());
        float u = size / 2f;
        canvas.save();
        canvas.translate(getWidth() / 2f, getHeight() / 2f);

        // black glass disc with a cyan edge glow
        fill.setShader(new RadialGradient(0, 0, u, new int[]{0xFF02070D, 0xFF041019, 0xFF06202C},
                new float[]{0.2f, 0.78f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0, 0, u * 0.985f, fill);
        fill.setShader(null);

        // outer shell with small brackets
        canvas.save();
        canvas.rotate(-a * 0.35f);
        int shell = 0xFF6FDCF0;
        arc(canvas, u, 0.935f, 8, 70, 0.026f, shell, false);
        arc(canvas, u, 0.935f, 92, 100, 0.026f, shell, false);
        arc(canvas, u, 0.935f, 205, 62, 0.026f, shell, false);
        arc(canvas, u, 0.935f, 280, 66, 0.026f, shell, false);
        arc(canvas, u, 0.905f, 98, 14, 0.05f, 0xFFC8F6FF, false);
        arc(canvas, u, 0.905f, 300, 10, 0.05f, 0xFFC8F6FF, false);
        arc(canvas, u, 0.905f, 160, 5, 0.05f, 0xFFC8F6FF, false);
        canvas.restore();

        // tick marks
        canvas.save();
        canvas.rotate(a * 0.2f);
        stroke.setColor(0xD9BEEEF8);
        stroke.setStrokeWidth(Math.max(1f, u * 0.012f));
        stroke.setStrokeCap(Paint.Cap.BUTT);
        for (int k = 0; k < 72; k++) {
            if (k > 54 && k < 60) continue;
            double ang = Math.toRadians(k * 5);
            float outer = (k % 6 == 0) ? 0.87f : 0.84f;
            canvas.drawLine((float) Math.cos(ang) * 0.79f * u, (float) Math.sin(ang) * 0.79f * u,
                    (float) Math.cos(ang) * outer * u, (float) Math.sin(ang) * outer * u, stroke);
        }
        canvas.restore();

        // thick segmented light-blue band
        canvas.save();
        canvas.rotate(a * 0.55f);
        for (int s = 0; s < 21; s++) {
            double shade = 0.55 + 0.45 * Math.abs(Math.sin(s * 0.55));
            int colour = Color.argb(235, (int) (70 + 40 * shade), (int) (165 + 55 * shade), (int) (205 + 35 * shade));
            arc(canvas, u, 0.675f, -20 + s * 12.4f, 10.2f, 0.15f, colour, false);
        }
        arc(canvas, u, 0.755f, -20, 258, 0.012f, 0xFFD9FBFF, false);
        arc(canvas, u, 0.595f, -20, 258, 0.012f, 0xFFD9FBFF, false);
        canvas.restore();

        // yellow marker with dots
        canvas.save();
        canvas.rotate(-a * 0.8f);
        arc(canvas, u, 0.555f, 120, 62, 0.022f, 0xFFF2B632, true);
        fill.setColor(0xFFF6C544);
        for (int d : new int[]{5, 24, 43}) {
            double ang = Math.toRadians(d);
            canvas.drawCircle((float) Math.cos(ang) * 0.555f * u, (float) Math.sin(ang) * 0.555f * u, 0.017f * u, fill);
        }
        canvas.restore();

        // white inner ring
        canvas.save();
        canvas.rotate(a * 0.3f);
        arc(canvas, u, 0.5f, 0, 338, 0.045f, 0xFFF3FDFF, true);
        canvas.restore();
        arc(canvas, u, 0.445f, 0, 360, 0.01f, 0x8078DCF0, false);

        // listening glow
        if (active) {
            stroke.setColor(0xAA5CD6FF);
            stroke.setStrokeWidth(Math.max(2f, u * 0.05f));
            canvas.drawCircle(0, 0, u * 0.97f, stroke);
        }

        // the name
        text.setColor(0xFFFFFFFF);
        text.setTextSize(u * 0.118f);
        float wide = text.measureText("J.A.R.V.I.S.");
        if (wide > u * 0.82f) text.setTextSize(u * 0.118f * u * 0.82f / wide);
        text.setShadowLayer(u * 0.08f, 0, 0, 0xFF7FE9FF);
        canvas.drawText("J.A.R.V.I.S.", 0, u * 0.04f, text);
        canvas.restore();
        postInvalidateDelayed(33);
    }
}
