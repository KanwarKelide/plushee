import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from 'react';
import type { Palette } from '../contract/types';
import type { MascotState } from '../motion/motion';
import type { MascotEngine } from '../render/engine';
import type { PresetName } from '../render/presets';

export interface MascotProps {
  name?: string;
  src?: string;
  basePath?: string;
  state?: MascotState;
  material?: PresetName;
  palette?: Palette;
  lookAt?: 'cursor' | 'none';
  width?: number | string;
  height?: number | string;
  className?: string;
  style?: CSSProperties;
  'aria-label'?: string;
  /** Called once the engine exists (advanced: read engine.stats, call engine.poke()). */
  onReady?: (engine: MascotEngine) => void;
  /** Rendered in the same box when WebGL can't start (design D6), e.g. a static PNG of the mascot. */
  fallback?: ReactNode;
}

export function resolveSrc(p: Pick<MascotProps, 'name' | 'src' | 'basePath'>): string | null {
  if (p.src) return p.src;
  if (p.name) return `${(p.basePath ?? '/mascots').replace(/\/$/, '')}/${encodeURIComponent(p.name)}.glb`;
  return null;
}

let warnedNoWebgl = false;
// One import promise per page. Browsers dedupe module loads anyway; sharing the promise also keeps
// StrictMode's double-mounted effect from issuing two overlapping imports (vitest 2's mocker hands the
// second of two overlapping imports of a mocked module the real one).
let engineModule: Promise<typeof import('../render/engine')> | null = null;
const loadEngineModule = () =>
  (engineModule ??= import('../render/engine').catch((e: unknown) => {
    engineModule = null; // a failed chunk load may be retried by the next mount
    throw e;
  }));

export function Mascot(props: MascotProps) {
  const { state = 'idle', material = 'plush', palette, lookAt = 'cursor', width = 240, height = 240 } = props;
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const engineRef = useRef<MascotEngine | null>(null);
  const revealRef = useRef<() => void>(() => {});
  const [noWebgl, setNoWebgl] = useState(false);
  const src = resolveSrc(props);
  // Latest props. Read when the engine is created (after an async import) and by event handlers,
  // so changes made before the engine exists are not lost.
  const latest = useRef({ state, material, palette, lookAt, src, onReady: props.onReady });
  latest.current = { state, material, palette, lookAt, src, onReady: props.onReady };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let cancelled = false;
    let raf = 0;
    let last = performance.now();
    let visible = true;
    const cleanups: Array<() => void> = [];

    const message = (e: unknown) => (e as Error)?.message ?? String(e);
    loadEngineModule().then(
      ({ MascotEngine }) => {
        if (cancelled) return;
        let engine: MascotEngine;
        try {
          engine = new MascotEngine({ canvas });
        } catch (e) {
          // No WebGL (or context creation failed): leave the canvas empty, never throw into the host app.
          if (!warnedNoWebgl) {
            warnedNoWebgl = true;
            console.warn(`PLUSHEE_WEBGL_UNAVAILABLE: ${message(e)}`);
          }
          setNoWebgl(true);
          return;
        }
        engineRef.current = engine;
        const p = latest.current;
        // Hidden until the requested mascot (or the failure placeholder) is mounted: no wrong-mascot flash (design D2).
        let revealed = false;
        revealRef.current = () => {
          if (revealed || cancelled) return;
          revealed = true;
          // Shaders compile first (MeshPhysical is slow to compile), so the pop-in doesn't hitch.
          void engine.precompile().then(() => {
            if (cancelled) return;
            canvas.style.opacity = '1'; // 150 ms CSS fade; the engine adds the entrance squash unless reduced motion
            engine.enter();
          });
        };

        try {
          engine.setState(p.state);
          engine.setMaterial(p.material);
          engine.setPalette(p.palette ?? null);

          const mq = matchMedia('(prefers-reduced-motion: reduce)');
          const onMq = () => engine.setReducedMotion(mq.matches);
          onMq();
          if (mq.addEventListener) {
            mq.addEventListener('change', onMq);
            cleanups.push(() => mq.removeEventListener('change', onMq));
          } else {
            mq.addListener(onMq); // Safari < 14
            cleanups.push(() => mq.removeListener(onMq));
          }

          // After the reduced-motion flag is known, so enter() can respect it.
          if (p.src) void engine.load(p.src).then((mounted) => { if (mounted) revealRef.current(); });
          else revealRef.current();

          const size = () => engine.resize(canvas.clientWidth, canvas.clientHeight);
          const ro = new ResizeObserver(size);
          ro.observe(canvas);
          size();
          cleanups.push(() => ro.disconnect());

          const io = new IntersectionObserver(([e]) => { visible = !!e?.isIntersecting; });
          io.observe(canvas);
          cleanups.push(() => io.disconnect());

          const ndc = (e: PointerEvent): [number, number] => {
            const r = canvas.getBoundingClientRect();
            return [((e.clientX - r.left) / r.width) * 2 - 1, -(((e.clientY - r.top) / r.height) * 2 - 1)];
          };
          const onMove = (e: PointerEvent) => {
            if (latest.current.lookAt === 'none') return;
            engine.setPointer(...ndc(e), true);
          };
          // The pointer left the window (pointerout to nowhere): stop tracking.
          const onOut = (e: PointerEvent) => { if (!e.relatedTarget) engine.setPointer(0, 0, false); };
          // Hit-test where the press happened: touch sends no pointermove first, and lookAt="none" never tracks.
          const onDown = (e: PointerEvent) => { if (engine.hitTest(...ndc(e))) engine.poke(); };
          window.addEventListener('pointermove', onMove);
          document.documentElement.addEventListener('pointerout', onOut);
          canvas.addEventListener('pointerdown', onDown);
          cleanups.push(() => {
            window.removeEventListener('pointermove', onMove);
            document.documentElement.removeEventListener('pointerout', onOut);
            canvas.removeEventListener('pointerdown', onDown);
          });
        } catch (e) {
          // A missing browser API must not leave the canvas invisible: show whatever the engine has mounted.
          console.warn(`plushee: setup failed, continuing without it: ${message(e)}`);
          revealRef.current();
        }

        const loop = (now: number) => {
          const dt = (now - last) / 1000;
          last = now;
          if (visible && document.visibilityState !== 'hidden') {
            try {
              engine.tick(dt);
            } catch (e) {
              console.warn(`plushee: render loop stopped: ${message(e)}`); // once: the loop is not rescheduled
              return;
            }
          }
          raf = requestAnimationFrame(loop);
        };
        raf = requestAnimationFrame(loop);

        try {
          p.onReady?.(engine);
        } catch (e) {
          console.warn(`plushee: onReady threw: ${message(e)}`);
        }
      },
      (e: unknown) => {
        console.warn(`PLUSHEE_LOAD_FAILED: engine module: ${message(e)}`);
        if (!cancelled) setNoWebgl(true); // same outcome as no WebGL: the fallback, if given
      },
    );

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      cleanups.forEach((c) => c());
      engineRef.current?.dispose();
      engineRef.current = null;
    };
  }, []);

  useEffect(() => { engineRef.current?.setState(state); }, [state]);
  useEffect(() => { engineRef.current?.setMaterial(material); }, [material]);
  useEffect(() => { engineRef.current?.setPalette(palette ?? null); }, [palette?.a, palette?.b]);
  useEffect(() => {
    if (src) void engineRef.current?.load(src).then((mounted) => { if (mounted) revealRef.current(); });
    else engineRef.current?.cancelLoad(); // src removed: keep the current mascot, drop any pending load
  }, [src]);
  useEffect(() => { if (lookAt === 'none') engineRef.current?.setPointer(0, 0, false); }, [lookAt]);

  if (noWebgl && props.fallback !== undefined) {
    return <div className={props.className} style={{ width, height, ...props.style }}>{props.fallback}</div>;
  }
  const label = props['aria-label'];
  return (
    <canvas
      ref={canvasRef}
      // Decorative unless the developer labels it: the app already announces its own loading/error states (design D4).
      {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}
      className={props.className}
      // opacity/transition last: user style must not skip the reveal (design D2)
      style={{ width, height, display: 'block', ...props.style, opacity: 0, transition: 'opacity 150ms ease-out' }}
    />
  );
}
