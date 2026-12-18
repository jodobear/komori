"""Verify Cargo's selected SDK and distinguish git checkout from archived replay."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ['src/lib.rs', 'examples/e5.rs', 'Cargo.toml', 'Cargo.lock',
          'dev/run-host.py', 'dev/host_binding.py', 'build.rs',
          'dev/headless/signed-fixtures.json']

def run(args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def tree_digest(root):
    rows = [(str(p.relative_to(root)), hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(root.rglob('*')) if p.is_file()]
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()

def binding():
    archive = ROOT / '.uzel-replay.json'
    if archive.exists():
        context = json.loads(archive.read_text())
        revision = context['app_sha']
    else:
        if Path(run(['git', 'rev-parse', '--show-toplevel'])).resolve() != ROOT:
            raise RuntimeError('not app git checkout or verified replay archive')
        context = {'mode': 'git-checkout'}
        revision = run(['git', 'rev-parse', 'HEAD'])
    metadata = json.loads(run(['cargo', '+1.100.1', 'metadata', '--offline', '--locked', '--format-version', '1']))
    root = metadata['resolve']['root']
    node = next(n for n in metadata['resolve']['nodes'] if n['id'] == root)
    selected = [d['pkg'] for d in node['deps'] if d['name'] == 'applecider']
    if len(selected) != 1:
        raise RuntimeError('require one direct selected applecider package')
    package = next(p for p in metadata['packages'] if p['id'] == selected[0])
    sdk = {'package_id': package['id'], 'source': package['source'],
           'manifest_path': package['manifest_path']}
    if archive.exists() and context['mode'] == 'sdk-archive-replay':
        sdk_root = Path(package['manifest_path']).parent.resolve()
        if package['source'] is not None or sdk_root != Path(context['sdk_dir']).resolve():
            raise RuntimeError('SDK path selection differs from archived SDK')
        digest = tree_digest(sdk_root)
        if digest != context['sdk_tree_sha256']:
            raise RuntimeError('archived SDK tree changed')
        sdk.update(sha=context['sdk_sha'], tree_sha256=digest)
    else:
        source = package['source'] or ''
        sha = source.rsplit('#', 1)[-1]
        if not source.startswith('git+') or len(sha) != 40:
            raise RuntimeError('SDK must have exact git selection')
        sdk['sha'] = sha
        if archive.exists() and sha != context['sdk_sha']:
            raise RuntimeError('mutation SDK differs from selected baseline')
    inputs = {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in INPUTS}
    git_inputs=run(['git','hash-object',*['src/lib.rs','examples/e5.rs','Cargo.toml','Cargo.lock','dev/run-host.py','build.rs']]).replace('\n',',')
    return {'git_inputs':git_inputs,'revision': revision, 'context': context, 'sdk': sdk, 'inputs': inputs}

if __name__ == '__main__':
    b = binding()
    print('UZEL_REVISION=' + b['revision'])
    print('UZEL_BINDING=' + json.dumps(b, sort_keys=True, separators=(',', ':')))
