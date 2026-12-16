// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, test, vi } from 'vitest';

// The engine chunk fails to load (offline, bad deploy): same outcome as no WebGL.
vi.mock('../src/render/engine', () => { throw new Error('chunk load failed'); });

import { Mascot } from '../src/react/mascot';

test('an engine import failure shows the fallback and warns once', async () => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
  const host = document.createElement('div');
  document.body.append(host);
  const root = createRoot(host);
  act(() => root.render(<Mascot fallback={<img alt="" src="/otter.png" />} />));
  await act(async () => { await vi.dynamicImportSettled(); });
  await act(async () => {});
  expect(host.querySelector('canvas')).toBeNull();
  expect(host.querySelector('img')?.getAttribute('src')).toBe('/otter.png');
  expect(warn).toHaveBeenCalledTimes(1);
  expect(String(warn.mock.calls[0]![0])).toContain('PLUSHEE_LOAD_FAILED');
  act(() => root.unmount());
  warn.mockRestore();
});
