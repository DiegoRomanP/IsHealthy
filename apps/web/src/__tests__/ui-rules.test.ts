import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { runUiRules } from '../../scripts/check-ui-rules.mjs';

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');

describe('UI deterministic style guardrails', () => {
  it('passes all project UI rules without violations', () => {
    expect(runUiRules(webRoot)).toEqual([]);
  });
});
