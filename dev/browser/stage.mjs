// Experimental only. Extract the one known module before the parser sees the document.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { loadPreparation } from '../kehto/source.mjs';

const input = readFileSync(new URL('../admission/independent.html', import.meta.url), 'utf8');
assert.equal(createHash('sha256').update(input).digest('hex'),
    '13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163');
const [, moduleText] = input.match(/<script type="module">([^<]+)<\/script>/);
const slot = '<script type="module">' + moduleText + '</script>';
const caseName = process.argv[2];
assert.ok(['stage-ready', 'stage-missing', 'stage-frame', 'stage-hint', 'stage-partial'].includes(caseName));
const prepare = await loadPreparation(process.env.KEHTO_WEB);
const prepared = caseName === 'stage-missing' ? input : prepare(input, {
    domains: [],
    experimental: {
        nestedContextLock: caseName !== 'stage-frame',
        resourceHintLock: caseName !== 'stage-hint',
    },
});
assert.equal(prepared.split(slot).length, 2);
const inert = prepared.replace(slot, '');
assert.ok(!inert.includes(moduleText));
process.stdout.write(JSON.stringify({ inert, moduleText }));
