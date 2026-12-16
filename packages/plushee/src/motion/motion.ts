export type MascotState = 'idle' | 'loading' | 'error' | 'success';

export interface MotionInput {
  dt: number;
  state: MascotState;
  /** Pointer offset from the mascot in normalised screen units, or null when not tracking. */
  gazeTarget: { x: number; y: number } | null;
  hovered: boolean;
  reducedMotion: boolean;
}

export interface MotionFrame {
  squash: number;
  hop: number;
  yaw: number;
  pitch: number;
  roll: number;
  eyeOpen: number;
  happy: boolean;
  error: number;
  mouth: 'smile' | 'frown' | 'o';
  dots: number;
  dotBounce: [number, number, number];
  burst: boolean;
}

const K = 170;
const C = 11;
const H = 1 / 120;
const MAX_SUB = 6;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

export function createMotion({ random = Math.random }: { random?: () => number } = {}) {
  let t = 0, s = 1, sv = 0, hy = 0, hv = 0, jumpAt = -1;
  let yaw = 0, pitch = 0, err = 0, errT = -9, happyUntil = -1, dots = 0;
  let nextBlink = 1 + random() * 2, bs = -9, dbl = false;
  let prev: MascotState | null = null;
  let acc = 0;

  const jump = (reduced: boolean) => {
    if (reduced) { sv -= 3; return; }
    sv -= 3.5;
    jumpAt = t + 0.13;
  };

  return {
    /** Entrance squash for the first reveal (design D2); no-op under reduced motion. */
    enter(reduced: boolean) {
      if (!reduced) { s = 0.85; sv = 0; }
    },
    poke() {
      sv -= 4;
      happyUntil = t + 0.9;
    },
    step(i: MotionInput): MotionFrame {
      const dt = Number.isFinite(i.dt) ? clamp(i.dt, 0, 0.05) : 0;
      const g = i.gazeTarget;
      const gaze = g && Number.isFinite(g.x) && Number.isFinite(g.y) ? g : null; // NaN would stick in the damped state forever
      t += dt;
      let burst = false;
      if (i.state !== prev) {
        if (i.state === 'error') errT = t;
        if (i.state === 'success') jump(i.reducedMotion); // one celebration per entry; the happy face holds after (design D3)
        prev = i.state;
      }
      const loading = i.state === 'loading';
      const amp = i.reducedMotion ? (loading ? 0.01 : 0.006) : loading ? 0.035 : 0.022;
      const tgt = 1 + amp * Math.sin(t * (loading ? 5 : 2.2));
      if (i.reducedMotion) { jumpAt = -1; hv = 0; hy = 0; }
      if (jumpAt >= 0 && t >= jumpAt) { jumpAt = -1; hv = 4.4; sv += 4; burst = true; }
      // Spring and hop integrate in fixed substeps so 30 fps feels like 60 (the spring is stiff).
      acc += dt;
      const n = Math.min(MAX_SUB, Math.floor(acc / H));
      acc = Math.min(acc - n * H, H);
      for (let k = 0; k < n; k++) {
        sv += (-K * (s - tgt) - C * sv) * H;
        s += sv * H;
        hv -= 15 * H;
        hy += hv * H;
        if (hy <= 0) { if (hv < -1.5) sv -= -hv * 0.9; hy = 0; hv = 0; }
      }

      let ty = 0, tp = 0, roll = 0;
      if (loading) { ty = 0.45 * Math.sin(t * 1.6); tp = -0.18; }
      else if (gaze) { ty = clamp(gaze.x * 0.9, -0.6, 0.6); tp = clamp(-gaze.y * 0.6, -0.35, 0.35); }
      if (i.state === 'error') { tp += 0.18; if (!i.reducedMotion) roll = 0.12 * Math.sin(t * 38) * Math.exp(-(t - errT) * 3.5); }
      if (i.hovered && i.state !== 'error' && !i.reducedMotion) roll += 0.05 * Math.sin(t * 9);
      const e6 = 1 - Math.exp(-dt * 6);
      yaw += (ty - yaw) * e6;
      pitch += (tp - pitch) * e6;

      const happy = i.state === 'success' || i.hovered || t < happyUntil;
      err += ((i.state === 'error' ? 1 : 0) - err) * (1 - Math.exp(-dt * 4));
      if (!happy && t > nextBlink) {
        bs = t;
        if (!dbl && random() < 0.25) { dbl = true; nextBlink = t + 0.3; }
        else { dbl = false; nextBlink = t + 2 + random() * 3; }
      }
      const bp = (t - bs) / 0.16;
      const eyeOpen = !happy && bp >= 0 && bp < 1 ? Math.max(0.08, 1 - Math.sin(Math.PI * bp)) : 1;
      dots += ((loading ? 1 : 0) - dots) * (1 - Math.exp(-dt * 8));
      const bounce = (k: number) => (i.reducedMotion ? 0 : 0.1 * Math.max(0, Math.sin(t * 6 - k * 0.9)));

      return {
        squash: clamp(s, 0.6, 1.4),
        hop: hy,
        yaw,
        pitch,
        roll,
        eyeOpen,
        happy,
        error: err,
        mouth: loading ? 'o' : err > 0.5 ? 'frown' : 'smile',
        dots,
        dotBounce: [bounce(0), bounce(1), bounce(2)],
        burst,
      };
    },
  };
}

export type Motion = ReturnType<typeof createMotion>;
