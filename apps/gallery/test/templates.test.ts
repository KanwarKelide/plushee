import { expect, test } from 'vitest';
import { CATEGORIES, TEMPLATES } from '../src/templates';

test('every template appears in exactly one category', () => {
  const shown = CATEGORIES.flatMap((c) => c.templates.map((t) => t.name));
  expect([...shown].sort()).toEqual(TEMPLATES.map((t) => t.name).sort());
});
