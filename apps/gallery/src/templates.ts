import index from '../../../templates/index.json';
import type { Palette } from 'plushee';

export interface Template { name: string; category: string; description: string; palette: Palette }

export const TEMPLATES: Template[] = index.templates.map(({ name, category, description, palette }) => ({ name, category, description, palette }));

/** Display order and labels. A category with no templates is left out. */
const LABELS: Array<[id: string, label: string]> = [
  ['festivals', 'Festivals'],
  ['animals', 'Animals'],
  ['objects', 'Everyday objects'],
  ['food', 'Food'],
  ['people', 'People'],
  ['characters', 'Characters'],
];

export const CATEGORIES = LABELS
  .map(([id, label]) => ({ id, label, templates: TEMPLATES.filter((t) => t.category === id) }))
  .filter((c) => c.templates.length > 0);
