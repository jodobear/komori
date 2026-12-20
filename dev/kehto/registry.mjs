// Fixed host and permission decision. Kehto owns admission and the registry.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { getEventListeners } from 'node:events';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { join } from 'node:path';
import { loadAdmission } from './source.mjs';

async function loadRegistry(root) {
  const bytes = readFileSync(join(root, 'packages/runtime/src/session-registry.ts'));
  const hash = '0abac18af7beb0a7540b1deb67d82cbaf698217a33847d49bff93252f1ce1272';
  if (createHash('sha256').update(bytes).digest('hex') !== hash) {
    throw new Error('Kehto input changed: session-registry');
  }
  const js = stripTypeScriptTypes(bytes.toString());
  return (await import('data:text/javascript;base64,' + Buffer.from(js).toString('base64'))).createSessionRegistry;
}

function entry(windowId, instanceId) {
  return {
    windowId, instanceId, pubkey: '', dTag: 'same', origin: 'null', type: 'nip5d',
    provenance: 'nip-5d', registeredAt: 0, aggregateHash: 'fixture',
    permissionPrincipal: { artifactHash: 'fixture' },
  };
}

export async function observe(root, scenario) {
  assert.ok(['active', 'cancel', 'replaced'].includes(scenario), 'unknown registry scenario');
  const admit = await loadAdmission(root);
  const createRegistry = await loadRegistry(root);
  const events = [];
  const retired = [];
  const registry = createRegistry(undefined,
    id => { if (id === 'A') events.push('register'); },
    id => {
      retired.push(id);
      if (id === 'A') events.push('unregister');
    });
  const decision = Promise.withResolvers();
  const controller = new AbortController();
  const listeners = new Set();
  let current = true;
  const pending = admit({
    hostDocument: { querySelectorAll: () => [{ content: "frame-src 'none'" }] },
    entry: entry('A', 'old'), verifiedHtml: '<head></head>',
    required: [], available: [], optional: [], remoteSources: [],
    signal: controller.signal, isCurrentSource: () => true,
    runtime: {
      sessionRegistry: registry,
      destroyWindow(id) { assert.equal(id, 'A'); events.push('destroy'); },
      permissions: {
        admit(id) { assert.equal(id, 'A'); events.push('admit'); return decision.promise; },
        isAdmissionCurrent: () => current,
        subscribeInvalidation(listener) {
          events.push('subscribe');
          listeners.add(listener);
          return () => { events.push('unsubscribe'); listeners.delete(listener); };
        },
      },
    },
    commit(_, result) { assert.equal(result.windowId, 'A'); events.push('commit'); },
    onRetire() { events.push('remove'); },
  });
  const original = registry.getEntryByWindowId('A');
  assert.ok(original && Object.isFrozen(original) && Object.isFrozen(original.permissionPrincipal));
  registry.register('B', entry('B', 'sibling'));
  const sibling = registry.getEntryByWindowId('B');
  assert.equal(sibling.instanceId, 'sibling');
  assert.equal(registry.getWindowIdByDTag('same'), undefined);

  let replacement;
  if (scenario === 'cancel') {
    events.push('abort');
    controller.abort();
  } else if (scenario === 'replaced') {
    registry.register('A', entry('A', 'fresh'));
    replacement = registry.getEntryByWindowId('A');
    assert.equal(replacement.instanceId, 'fresh');
  }
  events.push('resolve');
  decision.resolve({ status: 'admitted', domains: [], deniedRequired: [] });
  const result = await pending;
  events.push(result.status);
  if (result.status === 'committed') {
    result.retire();
    result.retire();
  }

  // Probe after settlement. Retirement may leave a permission listener behind.
  current = false;
  for (const listener of [...listeners]) listener();
  listeners.forEach(() => events.push('listener-retained'));
  listeners.clear();
  assert.deepEqual(getEventListeners(controller.signal, 'abort'), []);
  assert.equal(registry.getEntryByWindowId('B'), sibling);
  assert.equal(registry.getEntryByWindowId('A'), replacement);
  const observed = events.slice();
  if (replacement) registry.unregister('A');
  assert.equal(registry.getWindowIdByDTag('same'), 'B');
  registry.clear();
  assert.deepEqual(registry.getAllEntries(), []);
  assert.deepEqual(retired, ['A', 'B']);
  return observed;
}
