"""Check Cargo's unfiltered all-targets transcript for Komori's required cases."""
from pathlib import Path
import re
import sys

REQUIRED = {
    'admission': 'reject_bad_signatures_ambiguous_fields_and_missing_domains',
    'sessions': 'retirement_stales_held_and_queued_work_while_sibling_progresses',
    'host': 'revoke_cancels_pending_and_rejects_queued_delivery_fresh_sibling_succeeds',
    'coordinator': 'approval_expiry_boundary_cancels_old_work_and_preserves_sibling',
    'lifecycle': 'signed_ready_burst_deadline_discards_tail_and_held_callback_sibling_advances',
}


def verify(log):
    passed = ignored = 0
    counts = {}
    for block in re.split(r'^ +Running ', log, flags=re.MULTILINE)[1:]:
        header, _, output = block.partition('\n')
        summaries = re.findall(r'^test result: ok\. (\d+) passed; 0 failed; (\d+) ignored;', output, re.M)
        if len(summaries) != 1:
            raise ValueError(f'missing or ambiguous result for {header}')
        count, skipped = map(int, summaries[0])
        passed += count
        ignored += skipped
        match = re.match(r'tests/(\w+)\.rs ', header)
        if match and match[1] in REQUIRED:
            suite = match[1]
            name = REQUIRED[suite]
            rows = [line for line in output.splitlines() if line.startswith(f'test {name} ... ')]
            if suite in counts or not count or rows != [f'test {name} ... ok']:
                raise ValueError(f'expected one passing {suite} case {name}')
            counts[suite] = count
    if missing := REQUIRED.keys() - counts.keys():
        raise ValueError(f'missing required suites: {sorted(missing)}')
    return passed, ignored, counts


def controls():
    blocks = [f'     Running tests/{suite}.rs (target)\ntest {name} ... ok\n'
              'test result: ok. 1 passed; 0 failed; 0 ignored;\n'
              for suite, name in REQUIRED.items()]
    if verify(''.join(blocks))[:2] != (len(blocks), 0):
        raise AssertionError('incorrect native totals')
    for block in blocks:
        for bad in ('', block * 2, block.replace(' ... ok', '_other ... ok'),
                    block.replace(' ... ok', ' ... ignored'),
                    block.replace('1 passed', '0 passed').replace('0 ignored', '1 ignored'),
                    block.split('test result:')[0]):
            try:
                verify(''.join(blocks).replace(block, bad))
            except ValueError:
                continue
            raise AssertionError(f'accepted invalid suite: {bad!r}')


if __name__ == '__main__':
    controls()
    try:
        passed, ignored, _ = verify(Path(sys.argv[1]).read_text())
    except ValueError as error:
        raise SystemExit(str(error))
    print(f'Passed {passed}, ignored {ignored}')
