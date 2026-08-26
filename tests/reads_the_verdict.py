"""The two things that must never happen, tested offline.

An unreadable answer must not become a cached verdict, and a pair must key the
same way whichever order it is given in. Everything downstream inherits both.

    python tests/reads_the_verdict.py
"""
import io, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = io.open(os.path.join(HERE, "..", "parity.py"), encoding="utf-8").read()
ns = {}
exec(compile(SRC[:SRC.index("class Parity")].replace("from genlayer import *", ""), "p", "exec"), ns)
read_verdict, read_why, pair_key, fingerprint = (
    ns["_read_verdict"], ns["_read_why"], ns["_pair_key"], ns["_fingerprint"])

fenced = '```json\n{"verdict": "SAME", "why": "identical effect"}\n```'
cases = [
    ('{"verdict":"SAME"}', "SAME"),
    ('{"verdict":"DIFFERENT"}', "DIFFERENT"),
    ('  {"verdict":"same"} ', "SAME"),
    (fenced, "SAME"),
    # Prose no longer decides anything, however clear it reads. The route that
    # recovered these is the route that let "not the same" cache as SAME.
    ("They are DIFFERENT.", ""),
    ("Normally SAME, here DIFFERENT.", ""),
    ("", ""),
    ("no verdict in here", ""),
    ('{"verdict":"MAYBE"}', ""),
    ('{"verdict":""}', ""),
]

fails = 0
for raw, want in cases:
    got = read_verdict(raw)
    ok = got == want
    fails += not ok
    print(("  ok  " if ok else " FAIL "), repr(raw)[:36].ljust(38), "->", got or "(nothing cached)")

# A fenced answer must also yield a clean explanation, not the fence.
why = read_why(fenced)
clean = "`" not in why and why.startswith("identical")
fails += not clean
print(("  ok  " if clean else " FAIL "), "a fenced answer yields a clean reason".ljust(38), "->", why)

# The key is unordered and folds whitespace and case.
checks = [
    ("unordered", pair_key("alpha", "beta") == pair_key("beta", "alpha")),
    ("folds case and spacing", fingerprint("Refund  the BUYER") == fingerprint("refund the buyer")),
    ("keeps real differences", fingerprint("refund 10") != fingerprint("refund 20")),
]
for name, ok in checks:
    fails += not ok
    print(("  ok  " if ok else " FAIL "), name)

print()
print("nothing unreadable is ever cached" if not fails else "%d failed" % fails)
sys.exit(1 if fails else 0)
