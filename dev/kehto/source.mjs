// Only reviewed files from kehto/web cce65053597a0145130761c2a3689e3a4649d55d.
// No package install, repository config, or imports from the supplied checkout.
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const sources = {
  'browser-admission': '06f2290787985cf24bb5fbf05211bd1fef9bd9871c9526c255d9e72222350091',
  'frame-policy': '2ab2ddeb13643f2ed56a393a16567c51071faac5077c2a9ffbf908d7c4d56625',
  'intent-uri': '062eb06b767d9c55445534f1153d519815b13711a29ad0842487fab17340267e',
  'napplet-csp': '364018d4f699ef3dbcfc9b52c109fe39431c6828db7790c326cd91867c97a344',
  'napplet-frame-scan': 'a908039f636691654e47ed5f8313487329776da3f4d283433d583bfd714f7666',
  'napplet-head': 'cc57e93c51fef12cd661c560604c0ac648778a0bdbd86d774e4c26410beddcef',
  'napplet-hint-scan': '5a503dcb3bbb72339038db118907266ce0f5f32361d1a9205c8537c6ace6c7ae',
  'napplet-namespace': '0a8101909a304cf3581c0d303bef8c2020c0ac46b29eece5da4faa99fbd7112e',
  'napplet-realm-lock': 'f9b3129b3ce531d74022bedb12f1ddb911e415881a5423514f5c5b35a65ab8b4',
  'napplet-realm-lock-defaults': 'be6216fbf9a23e68a3b577421eab2bf016dafeaeccebf6d1ce491b41bf3075e0',
};

export async function loadAdmission(root) {
  return (await loadShell(root, 'browser-admission')).admitBrowserDocument;
}

export async function loadPreparation(root) {
  return (await loadShell(root, 'napplet-srcdoc')).prepareNappletSrcdoc;
}

async function loadShell(root, entry) {
  if (!root) throw new Error('expected path to extracted kehto/web tree');
  const dir = mkdtempSync(join(tmpdir(), 'kehto-reference-'));
  try {
    writeFileSync(join(dir, 'package.json'), '{"type":"module"}');
    const files = { ...sources };
    if (entry === 'napplet-srcdoc') {
      files[entry] = '23d3906996437f7d2f57a56660556efd08317604a41e5f3332463549df556a97';
    }
    for (const [name, hash] of Object.entries(files)) {
      const bytes = readFileSync(join(root, 'packages/shell/src', name + '.ts'));
      if (createHash('sha256').update(bytes).digest('hex') !== hash) {
        throw new Error('Kehto input changed: ' + name);
      }
      writeFileSync(join(dir, name + '.js'), stripTypeScriptTypes(bytes.toString()));
    }
    return await import(pathToFileURL(join(dir, entry + '.js')));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
