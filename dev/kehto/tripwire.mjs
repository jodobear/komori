// kehto/web cce65053597a0145130761c2a3689e3a4649d55d. Load only pinned modules in memory.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { getEventListeners } from 'node:events';
import { readFileSync } from 'node:fs';
import { registerHooks, stripTypeScriptTypes } from 'node:module';
import { join } from 'node:path';

const root = process.argv[2];
assert.ok(root, 'expected path to extracted kehto/web tree');
const sources = new Map();
for (const [name, hash] of Object.entries({
  'frame-policy': '2ab2ddeb13643f2ed56a393a16567c51071faac5077c2a9ffbf908d7c4d56625',
  'napplet-url-privacy': '93a45ba4a8c93edce3513d464f87f441ac281322c0e2274298a1d42c4f154749',
  'nested-context-tripwire': 'b9157a9e0c05067304470d937b0d4c546362c75364836b0ccf6cce8dccaf543f',
  'nip5d-transport': '5e06cddb6d5d5552d6d08f82e076eaaaeb4e758c65e71889b8411b770cf74147',
  'origin-registry': 'd5108a981b52d597b8fb03b2f5ae400bd64c2de14eb9935d8996e37c548317d5',
  'random-uuid': '7b8437e06002c7d0ed1dc729036566ed81302410b77097f1d807cfa1202fcafb',
  'shell-init': 'dbde2ac9ccda505f93841cdc3c713ff31e643da8257f3862a80cba1313b97dea',
  'shell-ready': 'c0f942015fc228e1fb1b55cb3c33470e828bcea6a2f088cf41975ea9921aa5d9',
  'session-registry': '0abac18af7beb0a7540b1deb67d82cbaf698217a33847d49bff93252f1ce1272',
})) {
  const owner = name === 'session-registry' ? 'runtime' : 'shell';
  const bytes = readFileSync(join(root, 'packages', owner, 'src', name + '.ts'));
  assert.equal(createHash('sha256').update(bytes).digest('hex'), hash, 'Kehto input changed: ' + name);
  sources.set('kehto:/' + name + '.js', stripTypeScriptTypes(bytes.toString()));
}
const loader = registerHooks({
  load(url) {
    assert.ok(sources.has(url), 'unexpected Kehto import: ' + url);
    return { shortCircuit: true, format: 'module', source: sources.get(url) };
  },
});
const { createNip5dTransport } = await import('kehto:/nip5d-transport.js');
const { originRegistry } = await import('kehto:/origin-registry.js');
const { createSessionRegistry } = await import('kehto:/session-registry.js');
const { createShellReadyState } = await import('kehto:/shell-ready.js');
loader.deregister();

function run(phase) {
  const events = [];
  const win = { length: 0 };
  const frame = Object.assign(new EventTarget(), {
    ownerDocument: { querySelectorAll: () => [{ content: "frame-src 'none'" }] },
    isConnected: true,
    remove() { events.push('remove'); this.isConnected = false; },
  });
  const port = Object.assign(new EventTarget(), {
    onmessage: null,
    start() { events.push('start'); },
    close() {
      events.push(this.onmessage === null && !originRegistry.getPort('A') ? 'close' : 'still bound');
    },
  });
  const state = createShellReadyState();
  const sessionRegistry = createSessionRegistry(undefined,
    id => events.push('register ' + id), id => events.push('unregister ' + id));
  const envelope = Object.freeze({ type: 'test' });
  const hooks = {
    capabilities: { resolveEnvironment: () => ({ domains: [], services: [] }) },
    onNappletRevoked({ windowId, reason }) { events.push(reason + ' ' + windowId); },
    onNappletMessage(id, msg) { events.push(['receive', id, msg]); },
    filterNappletMessage(id, msg) { events.push(['defer', id, msg]); return 'defer'; },
  };
  const runtime = {
    sessionRegistry,
    destroyWindow(id) { events.push('destroy ' + id); },
    handleMessage(id, msg) { events.push(['delivery', id, msg]); },
  };
  const transport = createNip5dTransport({ hooks, runtime, state });
  originRegistry.register(win, 'A', { dTag: 'fixture', aggregateHash: 'fixture' });
  const stop = transport.observeFrame(frame, 'A');
  const bound = ['start', 'register A'];
  const held = [...bound, ['receive', 'A', envelope], ['defer', 'A', envelope]];
  const delivered = [...held, ['delivery', 'A', envelope]];
  const clean = phase === 'clean';
  if (phase === 'hello') win.length = 1;
  transport.handleMessage({ source: win, origin: 'null', data: { type: 'napplet.hello' }, ports: [port] });
  const receive = port.onmessage;
  if (phase !== 'hello') {
    assert.deepEqual(events, bound);
    assert.equal(originRegistry.getPort('A'), port);
    assert.equal(typeof receive, 'function');
    if (phase === 'load') win.length = 1;
    frame.dispatchEvent(new Event('load'));
  }
  if (phase === 'port' || phase === 'release' || clean) {
    assert.deepEqual(events, bound);
    if (phase === 'port') win.length = 1;
    port.onmessage({ data: envelope });
  }
  if (phase === 'release' || clean) {
    assert.deepEqual(events, held);
    if (phase === 'release') win.length = 1;
    assert.equal(transport.releaseDeferred('A'), clean ? 1 : 0);
  }

  const before = { hello: [], load: bound, port: bound, release: held, clean: delivered };
  if (clean) {
    assert.equal(transport.releaseDeferred('A'), 0);
    assert.deepEqual(events, delivered);
    assert.equal(frame.isConnected, true);
    assert.equal(originRegistry.getPort('A'), port);
    assert.equal(sessionRegistry.isRegistered('A'), true);
    transport.revokeNapplet('A');
    assert.equal(frame.isConnected, true);
    frame.remove();
  }
  assert.equal(frame.isConnected, false);
  assert.equal(port.onmessage, null);
  assert.equal(originRegistry.isSpent(win), true);
  assert.deepEqual(originRegistry.getAllWindowIds(), []);
  assert.deepEqual(sessionRegistry.getAllEntries(), []);
  assert.equal(state.environments.size, 0);
  assert.equal(state.sessionRegistration.size, 0);
  stop();
  assert.deepEqual(getEventListeners(frame, 'load'), []);
  // Revisit a queued callback after teardown with no child left to trigger a second check.
  win.length = 0;
  receive?.({ data: envelope });
  assert.equal(transport.releaseDeferred('A'), 0);
  transport.destroy();
  assert.deepEqual(events, [
    ...before[phase],
    'close', 'destroy A', ...(phase === 'hello' ? [] : ['unregister A']),
    clean ? 'host A' : 'nested-context A', 'remove',
  ], phase);
}

const phases = ['hello', 'load', 'port', 'release', 'clean'];
for (const phase of phases) run(phase);
console.log('Kehto transport matched', ...phases);
