import { mkdtemp, readFile, writeFile, mkdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterEach, describe, expect, test, vi } from 'vitest';
import { run } from '../src/cli/index';
import { MAX_GLB_BYTES } from '../src/contract/types';
import { buildFixtureGlb } from './fixtures';

const dirs: string[] = [];
afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  await Promise.all(dirs.splice(0).map((d) => rm(d, { recursive: true, force: true })));
});

async function setup() {
  const dir = await mkdtemp(join(tmpdir(), 'lm-'));
  dirs.push(dir);
  const templates = join(dir, 'templates');
  await mkdir(templates);
  await writeFile(join(templates, 'otter.glb'), await buildFixtureGlb());
  await writeFile(join(templates, 'broken.glb'), await buildFixtureGlb({ extras: null }));
  return { dir, templates };
}

const INDEX = {
  version: 1,
  templates: [
    { name: 'otter', file: 'otter.glb', description: 'A playful otter. Friendly apps.', tags: ['otter', 'animal', 'playful'], palette: { a: '#8a5a3c', b: '#f3dcc0' }, bytes: 1, source: { seed: 1 } },
    { name: 'robot', file: 'robot.glb', description: 'A small robot. Developer tools.', tags: ['robot', 'tech'], palette: { a: '#6f8fb0', b: '#e8eef5' }, bytes: 1, source: { seed: 1 } },
  ],
};

async function withIndex(index: unknown = INDEX) {
  const { dir, templates } = await setup();
  await writeFile(join(templates, 'index.json'), JSON.stringify(index));
  return { dir, templates };
}

describe('cli', () => {
  test('add copies a template into public/mascots', async () => {
    const { dir, templates } = await setup();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    const code = await run(['add', 'otter', '--from', templates, '--dest', join(dir, 'public/mascots')]);
    expect(code).toBe(0);
    const copied = await readFile(join(dir, 'public/mascots/otter.glb'));
    expect(copied.byteLength).toBeGreaterThan(0);
    log.mockRestore();
  });
  test('add refuses an invalid template', async () => {
    const { dir, templates } = await setup();
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', 'broken', '--from', templates, '--dest', join(dir, 'out')])).toBe(1);
    err.mockRestore();
  });
  test('add without a source explains what to do', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', 'otter'], { templatesBase: '' })).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/--from/);
    err.mockRestore();
  });
  test('validate returns 0 for good, 1 for bad', async () => {
    const { templates } = await setup();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['validate', join(templates, 'otter.glb')])).toBe(0);
    expect(await run(['validate', join(templates, 'broken.glb')])).toBe(1);
    log.mockRestore();
    err.mockRestore();
  });
  test('add rejects names that could escape the destination', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', '../evil', '--from', '.'])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/a-z0-9/);
    err.mockRestore();
  });
  test('validate reports an unreadable file instead of crashing', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['validate', join(tmpdir(), 'lm-does-not-exist.glb')])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/cannot read file/);
    err.mockRestore();
  });
  test('unknown command prints usage', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['nope'])).toBe(1);
    err.mockRestore();
  });

  test('add refuses to overwrite without --force, and --force overwrites', async () => {
    const { dir, templates } = await setup();
    const dest = join(dir, 'out');
    vi.spyOn(console, 'log').mockImplementation(() => {});
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', 'otter', '--from', templates, '--dest', dest])).toBe(0);
    await writeFile(join(dest, 'otter.glb'), 'mine');
    expect(await run(['add', 'otter', '--from', templates, '--dest', dest])).toBe(1);
    expect(String(err.mock.calls.at(-1)![0])).toMatch(/--force/);
    expect((await readFile(join(dest, 'otter.glb'), 'utf8'))).toBe('mine');
    expect(await run(['add', 'otter', '--force', '--from', templates, '--dest', dest])).toBe(0);
    expect((await readFile(join(dest, 'otter.glb'))).byteLength).toBeGreaterThan(4);
  });
  test('flags can come before the name', async () => {
    const { dir, templates } = await setup();
    vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['add', '--from', templates, '--dest', join(dir, 'o'), 'otter'])).toBe(0);
  });
  test('a flag without a value is an error', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', 'otter', '--from'])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/--from needs a value/);
    expect(await run(['add', 'otter', '--from', '--force'])).toBe(1);
  });
  test('--help and -h print usage and exit 0', async () => {
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['--help'])).toBe(0);
    expect(await run(['add', '-h'])).toBe(0);
    expect(await run(['validate', '--help'])).toBe(0);
    expect(String(log.mock.calls[0]![0])).toMatch(/usage/);
  });
  test('add reports a write failure with exit 1', async () => {
    const { dir, templates } = await setup();
    const blocker = join(dir, 'file');
    await writeFile(blocker, 'x');
    vi.spyOn(console, 'log').mockImplementation(() => {});
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['add', 'otter', '--from', templates, '--dest', join(blocker, 'sub')])).toBe(1);
    expect(String(err.mock.calls.at(-1)![0])).toMatch(/could not write/);
  });

  test('list ranks templates by tag and description overlap', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', 'a', 'tech', 'robot', '--from', templates])).toBe(0);
    expect(String(log.mock.calls[0]![0])).toMatch(/^robot\b/);
  });
  test('list --json prints the ranked entries', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', 'friendly', '--json', '--from', templates])).toBe(0);
    const out = JSON.parse(String(log.mock.calls[0]![0])) as Array<{ name: string; palette: { a: string } }>;
    expect(out.map((t) => t.name)).toEqual(['otter', 'robot']);
    expect(out[0]!.palette.a).toBe('#8a5a3c');
  });
  test('list with no words keeps index order', async () => {
    const { templates } = await withIndex();
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', '--from', templates])).toBe(0);
    expect(log.mock.calls.map((c) => String(c[0]).split(/\s+/)[0])).toEqual(['otter', 'robot']);
  });
  const CATEGORISED = { ...INDEX, templates: [
    { ...INDEX.templates[0]!, category: 'animals' },
    { ...INDEX.templates[1]!, category: 'characters' },
    { ...INDEX.templates[0]!, name: 'cat', category: 'animals' },
  ] };
  test('list groups by category, but keeps a search as one ranked list', async () => {
    const { templates } = await withIndex(CATEGORISED);
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    const firstWords = () => log.mock.calls.map((c) => String(c[0]).trim().split(/\s+/)[0]);
    expect(await run(['list', '--from', templates])).toBe(0);
    expect(firstWords()).toEqual(['animals', 'otter', 'cat', 'characters', 'robot']);
    log.mockClear();
    expect(await run(['list', 'robot', '--from', templates])).toBe(0);
    expect(firstWords()).toEqual(['robot', 'otter', 'cat']);
  });
  test('list --category filters, and names the valid ones when it is unknown', async () => {
    const { templates } = await withIndex(CATEGORISED);
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list', '--category', 'Animals', '--json', '--from', templates])).toBe(0);
    const out = JSON.parse(String(log.mock.calls[0]![0])) as Array<{ name: string; category: string }>;
    expect(out.map((t) => [t.name, t.category])).toEqual([['otter', 'animals'], ['cat', 'animals']]);
    expect(await run(['list', '--category', 'cars', '--from', templates])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/animals, characters/);
  });
  test('list --category on an index without categories says so', async () => {
    const { templates } = await withIndex();
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list', '--category', 'animals', '--from', templates])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/no categories/);
  });
  test('list reads index.json from a URL source', async () => {
    const fetchMock = vi.fn(async (_url: string) => new Response(JSON.stringify(INDEX), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    const log = vi.spyOn(console, 'log').mockImplementation(() => {});
    expect(await run(['list', '--from', 'https://example.test/t/'])).toBe(0);
    expect(fetchMock.mock.calls[0]![0]).toBe('https://example.test/t/index.json');
    expect(log).toHaveBeenCalled();
  });
  test('list rejects an index that is not version 1', async () => {
    const { templates } = await withIndex({ version: 2, templates: [] });
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list', '--from', templates])).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/version 1/);
  });
  test('list without a source explains what to do', async () => {
    const err = vi.spyOn(console, 'error').mockImplementation(() => {});
    expect(await run(['list'], { templatesBase: '' })).toBe(1);
    expect(String(err.mock.calls[0]![0])).toMatch(/--from/);
  });

  describe('downloads', () => {
    const url = 'https://example.test/t';
    const stub = (f: () => Promise<unknown>) => vi.stubGlobal('fetch', vi.fn(f));
    async function attempt() {
      const { dir } = await setup();
      const err = vi.spyOn(console, 'error').mockImplementation(() => {});
      const code = await run(['add', 'otter', '--from', url, '--dest', join(dir, 'o')]);
      return { code, msg: String(err.mock.calls.at(-1)?.[0]) };
    }
    test('404', async () => {
      stub(async () => new Response('', { status: 404, statusText: 'Not Found' }));
      const { code, msg } = await attempt();
      expect(code).toBe(1);
      expect(msg).toMatch(/404/);
    });
    test('timeout', async () => {
      stub(async () => { throw new DOMException('signal timed out', 'TimeoutError'); });
      const { code, msg } = await attempt();
      expect(code).toBe(1);
      expect(msg).toMatch(/timed out/);
    });
    test('abort', async () => {
      stub(async () => { throw new DOMException('aborted', 'AbortError'); });
      expect((await attempt()).msg).toMatch(/timed out/);
    });
    test('network error includes the cause', async () => {
      stub(async () => { throw new TypeError('fetch failed', { cause: { code: 'ENOTFOUND' } }); });
      expect((await attempt()).msg).toMatch(/fetch failed \(ENOTFOUND\)/);
    });
    test('oversize by content-length', async () => {
      stub(async () => new Response('x', { headers: { 'content-length': String(MAX_GLB_BYTES + 1) } }));
      const { code, msg } = await attempt();
      expect(code).toBe(1);
      expect(msg).toMatch(/larger than/);
    });
    test('oversize by received bytes', async () => {
      stub(async () => new Response(new Uint8Array(MAX_GLB_BYTES + 1)));
      const { code, msg } = await attempt();
      expect(code).toBe(1);
      expect(msg).toMatch(/larger than/);
    });
  });
});
