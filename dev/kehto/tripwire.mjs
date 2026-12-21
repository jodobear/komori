import assert from 'node:assert/strict';
import { getEventListeners } from 'node:events';
import { loadTransport } from './transport.mjs';

const { createNip5dTransport, originRegistry, createSessionRegistry, createShellReadyState } =
  await loadTransport(process.argv[2]);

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
