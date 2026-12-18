import { mkdir, readFile, stat, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { MAX_GLB_BYTES } from '../contract/types';
import { validateGlb } from '../validate/index';

const USAGE = `usage:
  plushee list [words ...] [--category <name>] [--json] [--from <dir|url>]
  plushee add <name> [--from <dir|url>] [--dest public/mascots] [--force]
  plushee validate <file.glb> [more.glb ...]
  plushee --help`;

export interface Config { templatesBase: string }

interface Parsed { positionals: string[]; values: Record<string, string>; force: boolean; help: boolean; json: boolean }

/** Flags may appear anywhere. A value flag without a value is an error (returned as a string). */
function parseArgs(args: string[]): Parsed | string {
  const out: Parsed = { positionals: [], values: {}, force: false, help: false, json: false };
  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === '--help' || a === '-h') out.help = true;
    else if (a === '--force') out.force = true;
    else if (a === '--json') out.json = true;
    else if (a === '--from' || a === '--dest' || a === '--category') {
      const v = args[i + 1];
      if (v === undefined || v.startsWith('--')) return `flag ${a} needs a value`;
      out.values[a] = v;
      i++;
    } else if (a.startsWith('--')) return `unknown flag ${a}`;
    else out.positionals.push(a);
  }
  return out;
}

function describeError(e: unknown): string {
  const err = e as { name?: string; message?: string; cause?: { code?: string; message?: string } };
  if (err?.name === 'TimeoutError' || err?.name === 'AbortError') return 'timed out after 30 s';
  const cause = err?.cause?.code ?? err?.cause?.message;
  return cause ? `${err?.message ?? String(e)} (${cause})` : (err?.message ?? String(e));
}

const TOO_BIG = `template is larger than the ${MAX_GLB_BYTES} byte limit`;

async function fetchTemplate(from: string, name: string): Promise<Uint8Array> {
  if (/^https?:\/\//.test(from)) {
    const res = await fetch(`${from.replace(/\/$/, '')}/${name}.glb`, { signal: AbortSignal.timeout(30_000) });
    if (!res.ok) throw new Error(`download failed: ${res.status} ${res.statusText}`);
    const declared = Number(res.headers.get('content-length'));
    if (Number.isFinite(declared) && declared > MAX_GLB_BYTES) throw new Error(TOO_BIG);
    const bytes = new Uint8Array(await res.arrayBuffer());
    if (bytes.byteLength > MAX_GLB_BYTES) throw new Error(TOO_BIG);
    return bytes;
  }
  return new Uint8Array(await readFile(join(from, `${name}.glb`)));
}

export interface TemplateEntry {
  name: string;
  /** Missing in indexes published before templates-v3. */
  category?: string;
  description: string;
  tags: string[];
  palette: { a: string; b: string };
}

const NO_SOURCE = 'No template source configured. Pass --from <dir|url> (a local templates folder or the release URL).';

async function fetchIndex(from: string): Promise<TemplateEntry[]> {
  let text: string;
  if (/^https?:\/\//.test(from)) {
    const res = await fetch(`${from.replace(/\/$/, '')}/index.json`, { signal: AbortSignal.timeout(30_000) });
    if (!res.ok) throw new Error(`download failed: ${res.status} ${res.statusText}`);
    text = await res.text();
  } else {
    text = await readFile(join(from, 'index.json'), 'utf8');
  }
  const idx = JSON.parse(text) as { version?: unknown; templates?: unknown };
  if (idx.version !== 1 || !Array.isArray(idx.templates)) throw new Error('index.json is not a version 1 template index');
  return idx.templates as TemplateEntry[];
}

const words = (s: string) => s.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 1);

/** The ADR's deterministic fallback for people without an agent: a name or tag hit scores 2, a description word 1. Ties keep index order. */
export function rankTemplates(templates: TemplateEntry[], query: string): TemplateEntry[] {
  const q = new Set(words(query));
  if (q.size === 0) return templates;
  const score = (t: TemplateEntry) => {
    const desc = new Set(words(t.description));
    let s = 0;
    for (const w of q) {
      if (t.name === w || t.tags.includes(w)) s += 2;
      else if (desc.has(w)) s += 1;
    }
    return s;
  };
  return templates
    .map((t, i) => ({ t, i, s: score(t) }))
    .sort((x, y) => y.s - x.s || x.i - y.i)
    .map((x) => x.t);
}

async function list(args: string[], cfg: Config): Promise<number> {
  const parsed = parseArgs(args);
  if (typeof parsed === 'string') { console.error(`${parsed}
${USAGE}`); return 1; }
  if (parsed.help) { console.log(USAGE); return 0; }
  const from = parsed.values['--from'] ?? cfg.templatesBase;
  if (!from) { console.error(NO_SOURCE); return 1; }
  let templates: TemplateEntry[];
  try {
    templates = await fetchIndex(from);
  } catch (e) {
    console.error(`could not read the template index: ${describeError(e)}`);
    return 1;
  }
  const wanted = parsed.values['--category']?.toLowerCase();
  if (wanted !== undefined) {
    const known = [...new Set(templates.flatMap((t) => t.category ?? []))];
    if (!known.includes(wanted)) {
      console.error(known.length ? `unknown category "${wanted}"; use one of: ${known.join(', ')}` : 'this template source has no categories');
      return 1;
    }
    templates = templates.filter((t) => t.category === wanted);
  }
  const query = parsed.positionals.join(' ');
  const ranked = rankTemplates(templates, query);
  if (parsed.json) {
    console.log(JSON.stringify(ranked.map(({ name, category, description, tags, palette }) => ({ name, category, description, tags, palette })), null, 2));
    return 0;
  }
  const width = Math.max(10, ...ranked.map((t) => t.name.length));
  const line = (t: TemplateEntry) => console.log(`${t.name.padEnd(width)} ${t.palette.a} ${t.palette.b}  ${t.description}`);
  if (words(query).length > 0) ranked.forEach(line); // a search is ranked, so it stays one list
  else {
    for (const c of new Set(ranked.map((t) => t.category))) {
      if (c) console.log(`\n${c}`);
      ranked.filter((t) => t.category === c).forEach(line);
    }
  }
  return 0;
}

async function add(args: string[], cfg: Config): Promise<number> {
  const parsed = parseArgs(args);
  if (typeof parsed === 'string') { console.error(`${parsed}\n${USAGE}`); return 1; }
  if (parsed.help) { console.log(USAGE); return 0; }
  const name = parsed.positionals[0];
  if (!name) { console.error(USAGE); return 1; }
  if (!/^[a-z0-9-]+$/.test(name)) { console.error(`invalid mascot name "${name}": use a-z0-9 and "-" only`); return 1; }
  const from = parsed.values['--from'] ?? cfg.templatesBase;
  if (!from) {
    console.error(NO_SOURCE);
    return 1;
  }
  const dest = parsed.values['--dest'] ?? 'public/mascots';
  const out = join(dest, `${name}.glb`);
  if (!parsed.force && (await stat(out).then(() => true, () => false))) {
    console.error(`${out} already exists; pass --force to overwrite it`);
    return 1;
  }
  let bytes: Uint8Array;
  try {
    bytes = await fetchTemplate(from, name);
  } catch (e) {
    console.error(`could not get template "${name}": ${describeError(e)}`);
    return 1;
  }
  const v = await validateGlb(bytes);
  if (!v.ok) { console.error(`template "${name}" failed validation:\n  ${v.errors.join('\n  ')}`); return 1; }
  try {
    await mkdir(dirname(out), { recursive: true });
    await writeFile(out, bytes);
  } catch (e) {
    console.error(`could not write ${out}: ${describeError(e)}`);
    return 1;
  }
  console.log(`added ${out}\nuse it: <Mascot name="${name}" state="idle" />`);
  return 0;
}

async function validate(args: string[]): Promise<number> {
  if (args.includes('--help') || args.includes('-h')) { console.log(USAGE); return 0; }
  const files = args;
  if (files.length === 0) { console.error(USAGE); return 1; }
  let bad = 0;
  for (const f of files) {
    let bytes: Uint8Array;
    try {
      bytes = new Uint8Array(await readFile(f));
    } catch (e) {
      bad++;
      console.error(`FAIL ${f}\n  cannot read file: ${(e as Error).message}`);
      continue;
    }
    const v = await validateGlb(bytes);
    if (v.ok) console.log(`ok   ${f}`);
    else { bad++; console.error(`FAIL ${f}\n  ${v.errors.join('\n  ')}`); }
  }
  return bad === 0 ? 0 : 1;
}

async function readConfig(): Promise<Config> {
  try {
    const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8')) as { plushee?: Config };
    return { templatesBase: pkg.plushee?.templatesBase ?? '' };
  } catch {
    return { templatesBase: '' };
  }
}

export async function run(argv: string[], cfg?: Config): Promise<number> {
  const [cmd, ...rest] = argv;
  const config = cfg ?? (await readConfig());
  if (cmd === '--help' || cmd === '-h') { console.log(USAGE); return 0; }
  if (cmd === 'list') return list(rest, config);
  if (cmd === 'add') return add(rest, config);
  if (cmd === 'validate') return validate(rest);
  console.error(USAGE);
  return 1;
}
