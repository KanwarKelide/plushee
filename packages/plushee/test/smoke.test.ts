import { expect, test } from 'vitest';
import { VERSION } from '../src/index';

test('version', () => expect(VERSION).toBe('0.3.0'));
