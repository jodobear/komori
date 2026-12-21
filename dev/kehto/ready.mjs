// Pinned bootstrap and transport, synthetic window, real Node message ports.
import assert from 'node:assert/strict';
import { getEventListeners, once } from 'node:events';
import { loadPreparation } from './source.mjs';
import { loadTransport } from './transport.mjs';

const root = process.argv[2];
const prepare = await loadPreparation(root);
const { createNip5dTransport, originRegistry, createSessionRegistry, createShellReadyState } =
  await loadTransport(root);
const state = createShellReadyState();
const sessionRegistry = createSessionRegistry();
const calls = [];
const revocations = [];
let domains;
const transport = createNip5dTransport({
  hooks: {
    capabilities: { resolveEnvironment: () => ({ domains, services: [] }) },
    onNappletMessage(id, msg) { calls.push(msg); },
    onNappletRevoked({ windowId, reason }) { revocations.push([windowId, reason]); },
  },
  runtime: {
    sessionRegistry,
    destroyWindow() {},
    handleMessage() { throw Error('unexpected service request'); },
  },
  state,
});

async function trial(enabled, previous) {
  domains = enabled ? ['shell'] : [];
  calls.length = 0;
  const html = prepare('<head></head>', { domains });
  const [, prelude] = html.match(/<script data-kehto-nip5d-injection>([\s\S]*?)<\/script>/);
  const responses = [];
  let child, host;
  const win = {
    length: 0,
    document: { implementation: { createHTMLDocument: () => ({}) } },
    MessageChannel: class extends MessageChannel {
      constructor() { super(); child = this.port1; }
    },
    parent: {
      postMessage(data, target, ports) {
        assert.deepEqual(data, { type: 'napplet.hello' });
        assert.equal(ports.length, 1);
        [host] = structuredClone(ports, { transfer: ports });
        transport.handleMessage({ source: win, origin: 'null', data, ports: [host] });
      },
    },
  };
  const frame = Object.assign(new EventTarget(), {
    ownerDocument: { querySelectorAll: () => [{ content: "frame-src 'none'" }] },
    isConnected: true,
    remove() { this.isConnected = false; },
  });
  originRegistry.register(win, 'A', { dTag: 'fixture', aggregateHash: 'fixture' });
  const stop = transport.observeFrame(frame, 'A');
  new Function('window', prelude)(win);
  // Register after the bootstrap's own listener, before queued messages run.
  child.addEventListener('message', event => responses.push(event.data));
  assert.equal(originRegistry.getPort('A'), host);
  assert.deepEqual(Object.keys(win.napplet), enabled ? ['shell'] : []);
  const ready = { type: 'shell.ready' };
  previous?.({ data: ready });
  assert.deepEqual(calls, []);
  assert.equal(state.isDomainAllowed('A', 'relay'), false);
  assert.equal(state.isDomainAllowed('A', 'shell'), enabled);

  // With shell present the prelude already sent the first ready.
  const first = once(host, 'message');
  if (!enabled) child.postMessage(ready);
  await first;
  const second = once(host, 'message');
  child.postMessage(ready);
  await second;
  // A FIFO marker bounds the negative observation without a sleep.
  const drained = new Promise(resolve => {
    child.addEventListener('message', event => { if (event.data === null) resolve(); });
  });
  host.postMessage(null);
  await drained;
  assert.deepEqual(calls, [ready, ready]);
  const init = { type: 'shell.init', capabilities: { domains: ['shell'] }, services: [] };
  assert.deepEqual(responses, enabled ? [init, null] : [null]);
  if (enabled) {
    const env = await win.napplet.shell.ready();
    assert.deepEqual(env.capabilities.domains, ['shell']);
    assert.ok(Object.isFrozen(env.capabilities.domains));
    assert.deepEqual(env.services, []);
  }

  const callback = host.onmessage;
  assert.equal(typeof callback, 'function');
  const closed = once(child, 'close');
  // Kehto catches exceptions from hooks. Assert on the recorded effects here.
  assert.deepEqual(revocations, []);
  transport.revokeNapplet('A');
  await closed;
  stop();
  frame.remove();
  assert.deepEqual(revocations.splice(0), [['A', 'host']]);
  assert.equal(host.onmessage, null);
  assert.equal(state.environments.size, 0);
  assert.equal(state.sessionRegistration.size, 0);
  assert.deepEqual(sessionRegistry.getAllEntries(), []);
  assert.deepEqual(originRegistry.getAllWindowIds(), []);
  assert.deepEqual(getEventListeners(frame, 'load'), []);
  assert.equal(originRegistry.isSpent(win), true);
  return callback;
}

const first = await trial(true);
const absent = await trial(false, first);
await trial(true, absent);
transport.destroy();
assert.deepEqual(revocations, []);
console.log('Kehto duplicate ready matched 1 0 1 and retired all ports');
