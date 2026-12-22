// Cross-check preflight dispositions only. Neither side executes author code.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { preflight } from './preflight.mjs';
import { observe } from './registry.mjs';
import { loadAdmission } from './source.mjs';

const [, , root, binary] = process.argv;
assert.ok(root && binary, 'expected kehto/web tree and freshly built komori binary');
const admit = await loadAdmission(root);
const fixture = name => fileURLToPath(new URL('../admission/' + name, import.meta.url));

for (const [name, html, expected] of [
  ['valid', 'index', 'committed'],
  ['optional', 'index', 'committed'],
  ['required', 'index', 'denied'],
  ['independent', 'independent', 'committed'],
]) {
  const manifest = fixture(name + '.json');
  const file = fixture(html + '.html');
  const input = readFileSync(file);
  const { id, pubkey, tags } = JSON.parse(readFileSync(manifest));
  const values = key => tags.filter(t => t[0] === key).map(t => t[1]);
  const hash = createHash('sha256').update(input).digest('hex');
  assert.deepEqual(values('x'), [hash]);
  const allowed = expected === 'committed';
  const native = spawnSync(binary, ['--inspect', manifest, file], {
    env: {}, encoding: 'utf8', timeout: 5000,
  });
  assert.ifError(native.error);
  assert.equal(native.status, allowed ? 0 : 1);
  assert.equal(native.stderr, '');
  const lines = allowed ? [
    'Verified build',
    'Identifier    ' + values('d')[0],
    'Publisher     ' + pubkey,
    'Manifest ID   ' + id,
    'SHA-256       ' + hash,
    'Required    None',
    'Optional    ' + (name === 'optional' ? 'shell' : 'None'),
  ] : [
    'Missing required domains',
    'Launch refused. This build requires unavailable domains.',
    'Required    shell',
  ];
  lines.push('No grant · No bound document · No available domains',
    'Execution blocked until browser containment is verified.');
  assert.equal(native.stdout, lines.join('\n') + '\n', name);

  // The synthetic permission service offers no domains. A missing required
  // shell must stop admission before the service is called.
  const { events, result } = await preflight(admit, {
    digest: hash, html: input.toString(), required: values('R'), optional: values('O'),
  });
  assert.equal(result.status, expected, name);
  if (allowed) {
    assert.deepEqual(result.domains, []);
    result.retire();
  } else {
    assert.deepEqual(result.deniedRequired, ['shell']);
  }
  assert.deepEqual(events, allowed ? ['register', 'admit', 'subscribe', 'commit', 'unsubscribe', 'destroy', 'unregister', 'remove'] : []);
  console.log(name, id, 'preflight matched');
}

const pending = ['register', 'admit'];
const traces = {
  active: [...pending, 'resolve', 'subscribe', 'commit', 'committed', 'unsubscribe', 'destroy', 'unregister', 'remove'],
  replaced: [...pending, 'register', 'resolve', 'subscribe', 'unsubscribe', 'cancelled'],
  cancel: [...pending, 'abort', 'destroy', 'unregister', 'resolve', 'subscribe', 'cancelled', 'listener-retained'],
};
for (const [scenario, expected] of Object.entries(traces)) {
  const events = await observe(root, scenario);
  assert.deepEqual(events, expected, scenario);
  console.log(scenario, events.join(' '));
}
console.log('Counterexample reproduced. Kehto retains a listener on late admission after abort. Cleanup unqualified.');
