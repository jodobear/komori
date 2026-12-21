// kehto/web cce65053597a0145130761c2a3689e3a4649d55d. Load only pinned modules in memory.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { registerHooks, stripTypeScriptTypes } from 'node:module';
import { join } from 'node:path';

export function transportSources(root) {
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
  return sources;
}

export async function loadTransport(root) {
  const sources = transportSources(root);
  const loader = registerHooks({
    load(url) {
      assert.ok(sources.has(url), 'unexpected Kehto import: ' + url);
      return { shortCircuit: true, format: 'module', source: sources.get(url) };
    },
  });
  try {
    const { createNip5dTransport } = await import('kehto:/nip5d-transport.js');
    const { originRegistry } = await import('kehto:/origin-registry.js');
    const { createSessionRegistry } = await import('kehto:/session-registry.js');
    const { createShellReadyState } = await import('kehto:/shell-ready.js');
    return { createNip5dTransport, originRegistry, createSessionRegistry, createShellReadyState };
  } finally {
    loader.deregister();
  }
}
