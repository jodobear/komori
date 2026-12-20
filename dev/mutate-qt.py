#!/usr/bin/env python3
"""Focused protocol mutations. Build private copies; execute pure tests only."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil

spec = importlib.util.spec_from_file_location('qt_check', Path(__file__).with_name('check-qt.py'))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)

MUTATIONS = {
    'expiry-phase': ('"timed_out","expired"', '"timed_out"'),
    'expiry-event': ('(kind == "timeout" || kind == "expired")', '(kind == "timeout")'),
    'duplicate-key': ('require(!keys.contains(key), "duplicate JSON key");', '(void)key;'),
    'frame-bound': ('buffer.size() <= lineLimit', 'buffer.size() <= outputLimit'),
    'sequence': ('number(o["seq"]) == sequence', 'true'),
    'ack': ('number(o["ack"]) == acknowledgements + 1', 'true'),
    'stale-delivery': ('d["incarnation"] == panels[slot].toObject()["incarnation"]', 'true'),
    'stop-observed': ('quitSent && stopped && !pending', 'quitSent'),
    'child-exit': ('normal && code == 0 && drained', '(normal || code == 0) && drained'),
    'truncated-eof': ('require(buffer.isEmpty(), "truncated output record");', '(void)buffer;'),
    'failure-sticky': ('return !failed && stopping', 'return stopping'),
}


FLOW_MUTATIONS = {
    'partial-stop-failure': ('if (frames.partial()) return {};',
                             'if (frames.partial()) throw ProtocolError("command during partial reply");'),
    'partial-intent-loss': ('if (frames.partial()) return {};',
                            'if (frames.partial()) { if (!commands.isEmpty()) commands.dequeue(); return {}; }'),
    'completion-deadline': ('if (!check(now())) throw ProtocolError("Backend record completion deadline");',
                            'if (false) throw ProtocolError("Backend record completion deadline");'),
    'finish-deadline': ('const bool timely = check(now);', 'const bool timely = (now >= 0);'),
    'reply-deadline': ('now > replyDeadline', 'now < -1'),
    'deadline-equality': ('now > replyDeadline', 'now >= replyDeadline'),
    'stop-equality': ('now > stopDeadline', 'now >= stopDeadline'),
    'fragment-resets-deadline': ('!bytes.isEmpty() && partialDeadline < 0', '!bytes.isEmpty()'),
    'pending-stop-bypass': ('session.pending && !session.quitSent',
                            'session.pending && !session.quitSent && !session.stopping'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    output = parser.parse_args().output.resolve()
    source = Path(__file__).resolve().parent.parent
    if output == source or source in output.parents:
        raise ValueError('mutation output must be outside checkout')
    output.mkdir(parents=True, exist_ok=False)
    results = {}
    for name, (old, new) in (MUTATIONS | FLOW_MUTATIONS).items():
        copy = output / name / 'source'
        shutil.copytree(source / 'desktop', copy / 'desktop')
        path = copy / ('desktop/flow.cpp' if name in FLOW_MUTATIONS else 'desktop/protocol.cpp')
        text = path.read_text()
        if text.count(old) != 1:
            raise RuntimeError(f'{name}: mutation anchor changed')
        path.write_text(text.replace(old, new))
        build = output / name / 'check'
        try:
            checker.run(copy, build, tests_only=True)
        except RuntimeError:
            log = build / 'tests.log'
            # Compiler rejection never counts as a killed behavioral mutation.
            if not log.exists() or 'FAIL ' not in log.read_text():
                raise RuntimeError(f'{name}: build/infrastructure failure')
            results[name] = {'killed': True, 'tests': str(log)}
        else:
            raise RuntimeError(f'{name}: survived')
    (output / 'results.json').write_text(json.dumps(results, indent=2))
    print(f'{len(results)} selected, {len(results)} killed')


if __name__ == '__main__':
    main()
