import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Mascot } from 'plushee/react';
import type { MascotEngine, MascotState, PresetName } from 'plushee';

/** Reads the engine's own counters: frames it actually rendered per second, and smoothed CPU ms per render. */
function Fps({ engine }: { engine: MascotEngine | null }) {
  const [s, setS] = useState({ fps: 0, ms: 0 });
  useEffect(() => {
    if (!engine) return;
    let prev = engine.stats.frames;
    const id = setInterval(() => {
      setS({ fps: engine.stats.frames - prev, ms: engine.stats.renderMs });
      prev = engine.stats.frames;
    }, 1000);
    return () => clearInterval(id);
  }, [engine]);
  return <p>mascot fps: {s.fps} · render {s.ms.toFixed(1)} ms</p>;
}

function App() {
  const name = new URLSearchParams(location.search).get('name') ?? undefined;
  const [state, setState] = useState<MascotState>('idle');
  const [material, setMaterial] = useState<PresetName>('plush');
  const [show, setShow] = useState(true);
  const [engine, setEngine] = useState<MascotEngine | null>(null);
  return (
    <main style={{ padding: 24 }}>
      {show && <Mascot name={name} state={state} material={material} width={360} height={360} aria-label={name ? `${name} mascot` : 'Placeholder mascot'} onReady={setEngine} />}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {(['idle', 'loading', 'error', 'success'] as const).map((s) => <button key={s} onClick={() => setState(s)}>{s}</button>)}
        {(['plush', 'vinyl'] as const).map((m) => <button key={m} onClick={() => setMaterial(m)}>{m}</button>)}
        <button onClick={() => { setEngine(null); setShow((v) => !v); }}>mount / unmount</button>
      </div>
      <Fps engine={show ? engine : null} />
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
