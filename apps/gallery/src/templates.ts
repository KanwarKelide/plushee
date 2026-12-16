import index from '../../../templates/index.json';
import type { Palette } from 'plushee';

export interface Template { name: string; description: string; palette: Palette }

export const TEMPLATES: Template[] = index.templates.map(({ name, description, palette }) => ({ name, description, palette }));
