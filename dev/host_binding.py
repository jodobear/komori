"""Verify Cargo's selected SDK and distinguish git checkout from archived replay."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ['src/admission.rs', 'src/sessions.rs', 'tests/admission.rs', 'tests/sessions.rs',
          'examples/verify_fixture.rs', 'dev/admission/check.py', 'dev/admission/SHA256SUMS',
          'examples/history.rs', 'dev/histories.py', 'src/lifecycle.rs', 'examples/lifecycle.rs', 'dev/run-lifecycle.py',
          *[str(p.relative_to(ROOT)) for p in sorted((ROOT/'dev/lifecycle').glob('*.py'))],
          'tests/lifecycle.rs', 'tests/coordinator.rs', 'examples/ranks.rs', 'src/lib.rs', 'examples/e5.rs', 'Cargo.toml', 'Cargo.lock',
          'dev/run-host.py', 'dev/host_binding.py', 'build.rs',
          'dev/headless/signed-fixtures.json']

def run(args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def native_target():
    # Cargo supplies TARGET to build scripts; never substitute host for a foreign build.
    version = run(['rustc', '+1.100.1', '-vV'])
    hosts = [line[6:] for line in version.splitlines() if line.startswith('host: ')]
    if len(hosts) != 1:
        raise RuntimeError('rustc native host unavailable')
    target = hosts[0]
    for name in ['TARGET', 'CARGO_BUILD_TARGET']:
        if os.environ.get(name, target) != target:
            raise RuntimeError(f'{name} differs from supported native target {target}')
    return target

def metadata_command(target):
    if target != native_target():
        raise RuntimeError('metadata requires checked native target')
    return ['cargo', '+1.100.1', 'metadata', '--offline', '--locked',
            '--format-version', '1', '--filter-platform', target]

def metadata_env():
    env = dict(os.environ)
    # Python closes inherited FDs. Do not pass stale jobserver descriptors to Cargo.
    for name in ['CARGO_MAKEFLAGS', 'MAKEFLAGS', 'MFLAGS']:
        env.pop(name, None)
    return env

def cargo_metadata(target):
    return subprocess.check_output(metadata_command(target), cwd=ROOT,
                                   env=metadata_env(), text=True).strip()

def tree_digest(root):
    rows = [(str(p.relative_to(root)), hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(root.rglob('*')) if p.is_file()]
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()

def binding():
    archive = ROOT / '.komori-replay.json'
    if archive.exists():
        context = json.loads(archive.read_text())
        revision = context['app_sha']
    else:
        if Path(run(['git', 'rev-parse', '--show-toplevel'])).resolve() != ROOT:
            raise RuntimeError('not app git checkout or verified replay archive')
        context = {'mode': 'git-checkout'}
        revision = run(['git', 'rev-parse', 'HEAD'])
    target = native_target()
    metadata = json.loads(cargo_metadata(target))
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
    git_inputs=run(['git','hash-object',*['src/lib.rs', 'src/admission.rs', 'src/sessions.rs', 'examples/e5.rs','Cargo.toml','Cargo.lock','dev/run-host.py','build.rs']]).replace('\n',',')
    return {'target':target,'git_inputs':git_inputs,'revision': revision, 'context': context, 'sdk': sdk, 'inputs': inputs}

if __name__ == '__main__':
    b = binding()
    print('KOMORI_REVISION=' + b['revision'])
    print('KOMORI_BINDING=' + json.dumps(b, sort_keys=True, separators=(',', ':')))
