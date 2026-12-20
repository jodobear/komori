"""Independent expectations for the scripted API. All times are absolute ms."""

import itertools
import json
from pathlib import Path

FIX = json.loads((Path(__file__).parent / "headless/signed-fixtures.json").read_text())
PAIR = "Aa2000 Ar Ba10000 Br Bf Ah At "
FRESH = " Aa9000 Ar Ad Al Af Bg stop"
CASES = {
    "before": PAIR + "t1999 Ad Bg stop",
    "equal": PAIR + "t2000" + FRESH,
    "cutoff": PAIR + "t2000 Aa9000 Ar Ad Al Bg t5000 Af t6999 t7000 stop",
    "after": PAIR + "t2001" + FRESH,
    "backward": "t1 " + PAIR + "t0 t2000" + FRESH,
    "denied": PAIR + "An Ar" + FRESH,
    "suspended": PAIR + "As Ar" + FRESH,
    "close": PAIR + "Ac Ac Ar Ad Al Bg stop",
    "shutdown": PAIR + "stop Ad Al Ar stop",
    "timeout": "Aa6000 Ar Ah At t5000 Ad Al t5999 t6000 Aa9000 Ar Af stop",
    "tie": "Aa5000 Ar Ah At t5000 Ad Al stop",
    "late-close": "Ap Ac Ay2000 stop",
    "late-stop": "Ap stop Ay2000 stop",
    "new-prompt": "An Ap Ay2000 Ar Af stop",
    "reuse": "Aa1 Ar Ah An Aa2 Ar Ad Af stop",
    "repeat": "Aa1 Ar Ah An Aa2 Ar Ar Ad stop",
    "live-alias": "Aa20 Ar Ah Al t0 Ad stop",
    "live": "Aa1 Ar Ah Ad stop",
    "both": "Aa10 Ar Ba10 Br Bh Ah t10 Ad Bd stop",
}
OPEN = {
    "late-deny": "Ap An Ay2000 stop",
    "late-suspend": "Ap As Ay2000 stop",
    "late-expire": "Aa1 Ap t1 Ay2000 stop",
}


def histories():
    yield from CASES.items()
    alphabet = "Aa2 Aa8 Ar An As Ac Ba2 Br t1 t2 t0 stop".split()
    for size in range(1, 4):
        for words in itertools.product(alphabet, repeat=size):
            yield "-".join(words), " ".join((*words, "stop"))
    for side, retire, renew in itertools.product(
        "AB", ["n", "s", "c", "t2", "t1", "stop"], [False, True]
    ):
        action = side + retire if len(retire) == 1 else retire
        words = [side + "a2", side + "r", side + "h", action]
        if renew:
            words += [side + "a8", side + "r"]
        words += [side + "d", "stop"]
        yield "-".join(words), " ".join(words)


class Account:
    def __init__(self, name):
        self.name = name
        self.source = "wss://r1.example/" if name == "A" else "wss://r2.example/"
        self.retire("waiting")
        self.held = None

    def retire(self, phase):
        self.phase = phase
        self.expiry = None
        self.read = None
        self.events = []
        self.results = []
        self.tail = self.burst = self.queued = False
        self.prompt = False

    def snapshot(self):
        if self.read is None:
            return None
        events = [FIX[key] for key in self.events]
        cache = [[e, [self.source]] for e in sorted(events, key=lambda e: e["id"])]
        return dict(
            caller=self.name,
            source=self.source,
            results=self.results.copy(),
            current=events[-1]["id"] if events else None,
            cache=cache,
            revision=len(events),
            diagnostics=["InvalidInput"] * (8 if self.burst else 0),
            pending_read=self.phase == "active",
            queued_callbacks=int(self.queued),
            terminal="Timeout" if self.phase == "timed_out" else None,
        )

    def tick(self, now):
        if self.expiry is not None and now >= self.expiry:
            self.retire("expired")
        elif self.read is not None and now >= self.deadline:
            self.phase = "timed_out"
            self.queued = self.tail = False
        elif self.tail:
            self.events.append("LOW_42")
            self.tail, self.queued = False, True

    def apply(self, op, now):
        if op in ("s", "c"):
            if self.phase not in ("stopped", "closed"):
                self.retire("closed" if op == "c" else "suspended")
        elif op in ("d", "l"):
            if self.read is None or self.read is not self.held:
                return "revoked"
            if self.phase == "timed_out":
                return "timeout" if op == "d" else "revoked"
            if op == "d":
                return self.deliver("HIGH_42")
            self.tail = True
        elif self.phase == "stopped":
            return "stopped"
        elif self.phase == "closed":
            return "revoked"
        elif op == "p":
            self.prompt = True
        elif op[0] in "ay":
            if op[0] == "y" and not self.prompt:
                return "revoked"
            if int(op[1:]) <= now:
                return "invalid_binding"
            if self.read is not None:
                return "revoked"
            self.phase, self.expiry = "approved", int(op[1:])
        elif op == "n":
            self.retire("denied")
        elif op == "r":
            if self.expiry is None:
                return "revoked"
            if self.read is None:
                self.phase, self.read, self.deadline = "active", object(), now + 5000
        elif op == "t":
            self.burst = self.tail = True
        elif op == "h":
            self.held = self.read
            self.events.append("HIGH_42")
        elif op in ("f", "g"):
            self.events.append("OLD_41" if op == "f" else "LOW_42")
            return self.deliver(self.events[-1])
        else:
            raise ValueError(op)
        return "ok"

    def deliver(self, name):
        event = FIX[name]["id"]
        self.results.append(event)
        return event


def expected(script):
    now = 0
    accounts = {side: Account(side) for side in "AB"}
    for word in script.split():
        effect = "ok"
        if word == "stop":
            for account in accounts.values():
                account.retire("stopped")
        elif word.startswith("t"):
            if int(word[1:]) < now:
                effect = "invalid_input"
            else:
                now = int(word[1:])
                for account in accounts.values():
                    account.tick(now)
        else:
            effect = accounts[word[0]].apply(word[1:], now)
        a, b = accounts.values()
        yield dict(
            A=a.phase,
            B=b.phase,
            effect=effect,
            a=a.snapshot(),
            b=b.snapshot(),
            grants=sum(account.read is not None for account in (a, b)),
        )
