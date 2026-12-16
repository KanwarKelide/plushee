import type { Palette, PresetName } from 'plushee';

/** What the visitor copies: the CLI line and the component with only the props they changed. */
export function snippet(name: string, palette: Palette | null, material: PresetName): string {
  const props = [`name="${name}"`, 'state={state}'];
  if (material !== 'plush') props.push(`material="${material}"`);
  if (palette) props.push(`palette={{ a: '${palette.a}', b: '${palette.b}' }}`);
  return [`npx plushee add ${name}`, '', "import { Mascot } from 'plushee/react';", '', `<Mascot ${props.join(' ')} />`].join('\n');
}
