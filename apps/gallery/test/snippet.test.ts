import { expect, test } from 'vitest';
import { snippet } from '../src/snippet';

test('default template: add command and the minimal component', () => {
  expect(snippet('otter', null, 'plush')).toBe(
    ['npx plushee add otter', '', "import { Mascot } from 'plushee/react';", '', '<Mascot name="otter" state={state} />'].join('\n'),
  );
});

test('recolour and vinyl show up as props', () => {
  const s = snippet('robot', { a: '#112233', b: '#ddeeff' }, 'vinyl');
  expect(s).toContain(`<Mascot name="robot" state={state} material="vinyl" palette={{ a: '#112233', b: '#ddeeff' }} />`);
});
