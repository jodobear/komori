// Only the pinned, independently authored fixture. No script rewriting.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { loadPreparation } from '../kehto/source.mjs';

const prepare = await loadPreparation(process.env.KEHTO_WEB);
const input = readFileSync(new URL('../admission/independent.html', import.meta.url), 'utf8');
const prepared = prepare(input, {domains: []});
// The fixture's html tag has attributes. Kehto inserts a new head after the doctype.
const prefix = '<!doctype html>\n';
assert.ok(input.startsWith(prefix));
const suffix = '</head>' + input.slice(prefix.length);
assert.ok(prepared.startsWith(prefix + '<head>') && prepared.endsWith(suffix));
process.stdout.write(JSON.stringify(prepared));
