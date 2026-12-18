import { type CSSProperties, useEffect, useState } from 'react';
import { Mascot } from 'plushee/react';
import type { MascotState, Palette, PresetName } from 'plushee';
import { snippet } from './snippet';
import { CATEGORIES, TEMPLATES } from './templates';

const STATES: MascotState[] = ['idle', 'loading', 'error', 'success'];
const REPO = 'https://github.com/KanwarKelide/plushee';

export function App() {
  const [name, setName] = useState(TEMPLATES[0]!.name);
  const [state, setState] = useState<MascotState>('idle');
  const [material, setMaterial] = useState<PresetName>('plush');
  const [palette, setPalette] = useState<Palette | null>(null);
  const [touched, setTouched] = useState(false);
  const [copied, setCopied] = useState(false);
  const tpl = TEMPLATES.find((t) => t.name === name)!;
  const shown = palette ?? tpl.palette;

  // The page demos itself until the visitor touches a control.
  useEffect(() => {
    if (touched) return;
    let i = 0;
    const id = setInterval(() => setState(STATES[++i % STATES.length]!), 2000);
    return () => clearInterval(id);
  }, [touched]);

  const touch = () => setTouched(true);
  const code = snippet(name, palette, material);

  return (
    <main style={{ '--accent': tpl.palette.a } as CSSProperties}>
      <header>
        <h1>plushee</h1>
        <p>Cute 3D mascots that react to your app: loading, error, success, your cursor. All motion is code. Free, MIT, no API key.</p>
        <nav>
          <a href={REPO}>GitHub</a>
          <a href="https://www.npmjs.com/package/plushee">npm</a>
        </nav>
      </header>

      <section className="stage" aria-label="Live mascot">
        <Mascot name={name} basePath="./mascots" state={state} material={material} palette={palette ?? undefined} width={360} height={360} aria-label={`${name} mascot, ${state}`} />
        <div className="row" role="group" aria-label="State">
          {STATES.map((s) => (
            <button key={s} aria-pressed={state === s} onClick={() => { touch(); setState(s); }}>{s}</button>
          ))}
        </div>
        <p className="hint">Move your cursor. Click the mascot.</p>
      </section>

      <section className="controls" aria-label="Look">
        <div className="row" role="group" aria-label="Material">
          {(['plush', 'vinyl'] as const).map((m) => (
            <button key={m} aria-pressed={material === m} onClick={() => { touch(); setMaterial(m); }}>{m}</button>
          ))}
        </div>
        <label>Body <input type="color" value={shown.a} onChange={(e) => { touch(); setPalette({ ...shown, a: e.target.value }); }} /></label>
        <label>Second colour <input type="color" value={shown.b} onChange={(e) => { touch(); setPalette({ ...shown, b: e.target.value }); }} /></label>
        <button disabled={!palette} onClick={() => setPalette(null)}>Reset colours</button>
      </section>

      <section aria-label="Templates">
        <p className="desc">{tpl.description}</p>
        {CATEGORIES.map((c) => (
          <div key={c.id} className="category">
            <h2 id={`category-${c.id}`}>{c.label}</h2>
            <ul className="strip" aria-labelledby={`category-${c.id}`}>
              {c.templates.map((t) => (
                <li key={t.name}>
                  <button aria-pressed={t.name === name} title={t.description} onClick={() => { touch(); setName(t.name); setPalette(null); }}>
                    <img src={`./thumbs/${t.name}.png`} alt="" width={96} height={96} loading="lazy" />
                    <span>{t.name}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <section className="code" aria-label="Use it">
        <pre><code>{code}</code></pre>
        <button onClick={() => { void navigator.clipboard.writeText(code).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); }); }}>
          {copied ? 'Copied' : 'Copy'}
        </button>
        <p>Using an AI coding agent? <code>npx skills add KanwarKelide/plushee</code>, then ask it for a mascot.</p>
      </section>

      <footer>
        <p>The {TEMPLATES.length} templates were generated with FLUX.2 klein and TripoSG on free Kaggle GPUs, then hand-picked. Motion, face and materials are code in the npm package. <a href={`${REPO}/blob/main/LICENSES.md`}>Licences</a>.</p>
      </footer>
    </main>
  );
}
