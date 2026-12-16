import { renderToString } from 'react-dom/server';
import { expect, test } from 'vitest';
import { Mascot, resolveSrc } from '../src/react/mascot';

test('server render touches no browser globals', () => {
  expect(typeof (globalThis as { window?: unknown }).window).toBe('undefined');
  const html = renderToString(<Mascot name="otter" state="loading" aria-label="Otter mascot" />);
  expect(html).toContain('<canvas');
  expect(html).toContain('aria-label="Otter mascot"');
  expect(html).toContain('role="img"');
});

test('without a label the mascot is decorative', () => {
  const html = renderToString(<Mascot name="otter" />);
  expect(html).toContain('aria-hidden="true"');
  expect(html).not.toContain('role="img"');
});

test('name resolves under basePath; src wins', () => {
  expect(resolveSrc({ name: 'otter' })).toBe('/mascots/otter.glb');
  expect(resolveSrc({ name: 'otter', basePath: '/assets/m' })).toBe('/assets/m/otter.glb');
  expect(resolveSrc({ src: '/x.glb', name: 'otter' })).toBe('/x.glb');
  expect(resolveSrc({})).toBeNull();
  expect(resolveSrc({ name: 'my otter/../x' })).toBe('/mascots/my%20otter%2F..%2Fx.glb');
});

test('user style cannot skip the reveal', () => {
  const html = renderToString(<Mascot name="otter" style={{ opacity: 1, transition: 'none', margin: 4 }} />);
  expect(html).toMatch(/opacity:\s*0/);
  expect(html).not.toMatch(/opacity:\s*1/);
  expect(html).toContain('transition:opacity 150ms ease-out');
  expect(html).toContain('margin:4px');
});
