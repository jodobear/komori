#!/usr/bin/env python3
"""Build Qt shell, execute only pure QtCore tests. No GUI or backend execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args, log, env):
    log.with_suffix('.command.json').write_text(json.dumps(args, indent=2))
    with log.open('wb') as stream:
        result = subprocess.run(args, stdout=stream, stderr=subprocess.STDOUT,
                                env=env, timeout=180)
    if result.returncode:
        raise RuntimeError(f'{args[0]} failed, see {log}')


def run(source, output, tests_only=False):
    source = source.resolve()
    output = output.resolve()
    if output == source or source in output.parents:
        raise ValueError('build output must be outside source checkout')
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ)
    temporary = str(Path.home() / '.cache/tmp')
    env.update(TMPDIR=temporary, TMP=temporary, TEMP=temporary)
    tools = {}
    for name, args in {'cmake': ['cmake', '--version'],
                       'compiler': ['c++', '--version'],
                       'qt': ['pkg-config', '--modversion', 'Qt6Widgets']}.items():
        tools[name] = subprocess.check_output(args, env=env, timeout=10).decode()
    inputs = {str(p.relative_to(source)): digest(p)
              for p in sorted((source / 'desktop').rglob('*')) if p.is_file()}
    inputs['dev/check-qt.py'] = digest(Path(__file__))
    (output / 'inputs.json').write_text(json.dumps({'sources': inputs, 'tools': tools}, indent=2))
    command(['cmake', '-S', str(source / 'desktop'), '-B', str(output / 'build'),
             '-G', 'Unix Makefiles', '-DCMAKE_BUILD_TYPE=Release'], output / 'configure.log', env)
    build = ['cmake', '--build', str(output / 'build'), '--parallel', '2']
    if tests_only:
        build.extend(['--target', 'uzel-protocol-tests'])
    command(build, output / 'build.log', env)
    command([str(output / 'build/uzel-protocol-tests')], output / 'tests.log', env)
    cache = output / 'build/CMakeCache.txt'
    compiler = next(line.split('=', 1)[1] for line in cache.read_text().splitlines()
                    if line.startswith('CMAKE_CXX_COMPILER:FILEPATH='))
    selected = subprocess.check_output([compiler, '--version'], env=env, timeout=10).decode()
    binaries = {p.name: digest(p) for p in (output / 'build').glob('uzel-*') if p.is_file()}
    (output / 'result.json').write_text(json.dumps({'pure_tests': 'passed', 'binaries': binaries,
                                                  'gui_runtime': 'not run',
                                                  'cmake_cache_sha256': digest(cache),
                                                  'selected_compiler': compiler,
                                                  'selected_compiler_version': selected}, indent=2))
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(run(Path(__file__).resolve().parent.parent, args.output))
