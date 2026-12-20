import assert from 'node:assert/strict';

// Fake host callbacks expose the order of provisional registration, commit and cleanup.
export async function preflight(admit, {
  available = [], required = [], optional = [], policy = true,
  html, digest = 'fixture', hash = digest, replace = false,
}) {
  const events = [];
  const registry = new Map();
  let current = true;
  let notify, prepared;
  const result = await admit({
    hostDocument: { querySelectorAll: () => policy ? [{ content: "frame-src 'none'" }] : [] },
    entry: { windowId: 'frame', aggregateHash: digest, permissionPrincipal: { artifactHash: hash } },
    verifiedHtml: html, available, required, optional, remoteSources: [],
    isCurrentSource: () => current,
    runtime: {
      sessionRegistry: {
        register(id, entry) { events.push('register'); registry.set(id, entry); },
        getEntryByWindowId: id => registry.get(id),
        unregister(id) { events.push('unregister'); registry.delete(id); },
      },
      permissions: {
        async admit(id, request) {
          events.push('admit');
          assert.equal(id, 'frame');
          assert.deepEqual(request.required, []);
          assert.deepEqual(request.optional, []);
          if (replace) current = false;
          return { status: 'admitted', domains: [] };
        },
        subscribeInvalidation(fn) {
          events.push('subscribe');
          notify = fn;
          return () => events.push('unsubscribe');
        },
        isAdmissionCurrent: () => true,
      },
      destroyWindow(id) { assert.ok(registry.has(id)); events.push('destroy'); },
    },
    commit(srcdoc) {
      events.push('commit');
      assert.ok(registry.has('frame'));
      prepared = srcdoc;
    },
    onRetire() { assert.equal(registry.size, 0); events.push('remove'); },
  });
  assert.equal(typeof prepared === 'string', result.status === 'committed');
  return { result, events, prepared, invalidate() { current = false; notify(); } };
}
