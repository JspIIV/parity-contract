"""The two boundaries a steward found, tested offline against the real helpers.

Both bugs were input/output edges rather than reasoning, and both could put a
wrong answer into a cache that other contracts read as settled fact. That is the
worst place for either of them, so they are tested where they live.

    python tests/no_collision.py
"""

import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACT = os.path.join(HERE, "..", "parity.py")


def load_helpers():
    source = io.open(CONTRACT, encoding="utf-8").read()
    head = source[:source.index("class Parity")].replace("from genlayer import *", "")
    namespace = {}
    exec(compile(head, "parity-helpers", "exec"), namespace)
    return namespace


H = load_helpers()
MAX_TEXT = H["MAX_TEXT"]

# Every one of these carries SAME or DIFFERENT somewhere and decides nothing.
# Under substring matching each was read as a verdict.
VERDICTS = [
    ('{"verdict": "SAME", "why": "same effect"}', "SAME"),
    ('{"verdict": "DIFFERENT", "why": "half the amount"}', "DIFFERENT"),
    ('```json\n{"verdict": "SAME"}\n```', "SAME"),
    ('{"verdict": " same "}', "SAME"),

    ('{"verdict": "NOT_THE_SAME"}', ""),
    ('{"verdict": "NOT SAME"}', ""),
    ('{"verdict": "SAME_ONLY_IN_PART"}', ""),
    ('{"verdict": "SAMENESS_UNCLEAR"}', ""),
    ('{"verdict": "MAYBE_DIFFERENT_MAYBE_SAME"}', ""),
    ('{"verdict": "UNSURE"}', ""),
    ('{"verdict": ""}', ""),
    ('{"why": "no verdict field at all"}', ""),
    ("These two are not the same, so the verdict is DIFFERENT.", ""),
    ("They say the SAME thing.", ""),
    ("", ""),
    ("{ not json", ""),
]

# Two texts that are identical for the first MAX_TEXT characters and say
# opposite things after it. The old code clipped both to the limit, so they
# fingerprinted identically and the pair was cached as SAME.
PREFIX = "The buyer is to be reimbursed under clause 4. " * 60
LONG_A = PREFIX[:MAX_TEXT] + " Pay the worker in full."
LONG_B = PREFIX[:MAX_TEXT] + " Refund the client in full."


def main():
    read_verdict, fingerprint, pair_key = H["_read_verdict"], H["_fingerprint"], H["_pair_key"]
    failures = 0

    for raw, expected in VERDICTS:
        got = read_verdict(raw)
        ok = got == expected
        failures += not ok
        shown = repr(raw if len(raw) <= 44 else raw[:44] + "...")
        print(("  ok  " if ok else " FAIL "), shown.ljust(50), "->", repr(got))

    print()

    same_prefix = LONG_A[:MAX_TEXT] == LONG_B[:MAX_TEXT]
    distinct = fingerprint(LONG_A) != fingerprint(LONG_B)
    keys_differ = pair_key(LONG_A, "x") != pair_key(LONG_B, "x")
    over_limit = len(LONG_A) > MAX_TEXT and len(LONG_B) > MAX_TEXT

    for label, ok in [
        ("the two long texts are identical for the first %d characters" % MAX_TEXT, same_prefix),
        ("both are over the limit, so compare() refuses rather than trimming", over_limit),
        ("nothing collapses them: the fingerprints differ", distinct),
        ("and so do the pair keys, so neither can read the other's answer", keys_differ),
    ]:
        failures += not ok
        print(("  ok  " if ok else " FAIL "), label)

    print()
    if failures:
        print("%d check(s) failed" % failures)
        return 1
    print("only an exact SAME or DIFFERENT is a verdict, and no two texts share a key "
          "by being trimmed to the same prefix")
    return 0


if __name__ == "__main__":
    sys.exit(main())
