# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""Parity: do these two pieces of text say the same thing?

One question, asked once, answered for everybody.

Why it is worth its own contract
--------------------------------

"Are these the same" is the question underneath a surprising amount of on chain
work: is this the duplicate of an existing proposal, is this refund request the
one already settled, does this new terms of service differ from the one people
agreed to, is this bug report already filed. Every contract that needs it today
has to open its own consensus round, write its own prompt, and pick its own
equivalence rule, and each one gets a slightly different answer to the same
question.

So this asks it in one place, and **remembers**. A pair is keyed by the two
texts, unordered, so the second caller to ask about the same pair pays nothing
and gets the same answer the first caller got. The cache is not an optimisation
here, it is the point: an oracle that answers the same question differently on
Tuesday is not an oracle.

What goes to consensus
----------------------

One field: SAME or DIFFERENT. Every field bound to an equivalence rule costs
agreement, and on this network a round binding four fields returned NOT_VOTED six
times in a row and completed once a derivable field was removed. The explanation
is recorded and never compared, because two honest readers word it differently.

**An unreadable round records nothing.** Not a default and not a middle value.
The pair stays unasked and can be asked again. A cached wrong answer would be
worse than no cache at all, because everything downstream would inherit it
without knowing.

**Nothing inside the nondeterministic block reads storage or raises.** On chain
id 4221 a round that touches self.<field> from inside ends FINISHED_WITH_ERROR
every time, and a throw there cannot be caught outside: it reverts the whole
transaction, so the pair could never be asked about again.
"""

from genlayer import *
from datetime import datetime, timezone
import json
import hashlib
import typing


SAME = "SAME"
DIFFERENT = "DIFFERENT"

MAX_TEXT = 1500
MAX_WHY = 300


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _addr(address) -> str:
    return str(address).lower()


def _clip(text: str, limit: int = MAX_TEXT) -> str:
    text = str(text).strip()
    return text if len(text) <= limit else text[:limit] + " [...]"


def _fingerprint(text: str) -> str:
    """One text, one fingerprint.

    Whitespace is collapsed and case is folded before hashing, so "Refund the
    buyer" and "refund  the   buyer" are the same question and are not paid for
    twice. Nothing else is normalised: removing punctuation would quietly merge
    texts that a reader would call different, and this contract has no business
    deciding that part deterministically when deciding it is the whole job.
    """
    folded = " ".join(str(text).split()).lower()
    return hashlib.sha256(folded.encode("utf-8")).hexdigest()[:20]


def _pair_key(a: str, b: str) -> str:
    """A pair is unordered: asking about (a, b) is asking about (b, a)."""
    first, second = _fingerprint(a), _fingerprint(b)
    lo, hi = (first, second) if first <= second else (second, first)
    return lo + ":" + hi


def _object(raw: str) -> str:
    """The JSON object inside whatever the model wrapped it in.

    Models fence their output in triple backticks often enough that not
    stripping it is a bug rather than an edge case: the verdict survives, because
    it is found by substring, but the explanation gets stored with the fence
    still attached and every reader downstream sees it.
    """
    text = str(raw).strip()
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) > 1:
            text = parts[1]
            if text.lower().startswith("json"):
                text = text[4:]
    start, end = text.find("{"), text.rfind("}") + 1
    return text[start:end] if start >= 0 and end > start else text.strip()


def _read_verdict(raw: str) -> str:
    """The one field, or the empty string when nothing readable came back.

    The comparison is exact. Asking whether SAME appeared anywhere inside the
    field authorised anything containing it: NOT_THE_SAME, SAME_ONLY_IN_PART,
    SAMENESS_UNCLEAR all carry the word and mean the opposite of it. The prose
    fallback had the same hole one level up, where a sentence explaining why two
    texts are not the same contains both words. Neither route is worth keeping to
    recover a badly formatted answer: an unreadable round costs one repeat, and a
    misread one is cached and inherited by everything downstream.
    """
    try:
        obj = json.loads(_object(raw))
        if isinstance(obj, dict):
            value = str(obj.get("verdict", "")).strip().upper()
            if value == SAME or value == DIFFERENT:
                return value
    except Exception:
        pass
    return ""


def _read_why(raw: str) -> str:
    try:
        obj = json.loads(_object(raw))
        if isinstance(obj, dict):
            return _clip(str(obj.get("why", "")), MAX_WHY)
    except Exception:
        pass
    return _clip(str(raw), MAX_WHY)


def _task(a: str, b: str) -> str:
    """Built from locals only. Nothing here may touch `self`."""
    return f"""Decide whether these two pieces of text say the same thing.

FIRST:
{a}

SECOND:
{b}

They are {SAME} when a reader acting on one would do the same thing as a reader
acting on the other. Wording, order, length, tone and formatting do not matter.
A summary and the thing it summarises are {SAME} only if nothing that would
change what somebody does has been left out.

They are {DIFFERENT} when acting on one would lead somewhere else: a different
amount, a different party, a different condition, a different outcome, or a
detail present in one and absent in the other that a reader would have acted on.

Two texts about the same subject are not automatically {SAME}. Two texts using
completely different words are not automatically {DIFFERENT}.

Reply with bare JSON and nothing else:
{{"verdict": "{SAME}" or "{DIFFERENT}", "why": "one sentence naming what decided it"}}"""


class Parity(gl.Contract):
    # Answers, keyed by the unordered pair of fingerprints. Append only: an
    # answer is never revised, because contracts downstream have already acted
    # on it.
    answers: TreeMap[str, str]
    keys: DynArray[str]

    def __init__(self) -> None:
        pass

    # ------------------------------------------------------------------ write

    @gl.public.write
    def compare(self, first: str, second: str) -> str:
        """Ask about a pair, or get the answer already on record.

        The cache check happens before the round, so asking about a pair that
        has been settled costs nothing and cannot produce a second, different
        answer. That is what makes this usable by other contracts: the answer to
        a given pair is a fact about the pair, not about when you asked.
        """
        a = str(first).strip()
        b = str(second).strip()
        if len(a) < 2 or len(b) < 2:
            return json.dumps({"ok": False, "error": "both texts have to say something"})

        # Refused, never trimmed. Clipping to the limit and then keying on the
        # clipped copy meant two texts sharing a long opening became one
        # question: "pay 40 USD" and "pay 4000 USD" behind 1500 characters of
        # shared preamble were cached as SAME without a round ever comparing the
        # part that differed. A limit that silently drops the deciding words is
        # not a limit, it is a collision.
        if len(a) > MAX_TEXT or len(b) > MAX_TEXT:
            return json.dumps({
                "ok": False,
                "error": ("each text has to be %d characters or fewer; nothing is trimmed here, "
                          "because trimming decides the question by discarding the part that "
                          "may differ" % MAX_TEXT),
                "lengths": [len(a), len(b)],
            })

        key = _pair_key(a, b)
        if key in self.answers:
            return self.answers[key]

        # Identical once folded: no round needed, and asking the network to
        # confirm that a string equals itself would be paying for arithmetic.
        if _fingerprint(a) == _fingerprint(b):
            answer = json.dumps({
                "ok": True, "key": key, "verdict": SAME,
                "why": "the two texts are identical once whitespace and case are folded",
                "settled_by": "the contract, without a round",
                "at": _now_iso(),
            })
            self.answers[key] = answer
            self.keys.append(key)
            return answer

        task = _task(a, b)

        def run() -> str:
            try:
                return str(gl.nondet.exec_prompt(task))
            except Exception:
                # A throw here cannot be caught outside the block; it would
                # revert the transaction and the pair could never be asked
                # about again.
                return ""

        raw = gl.eq_principle.prompt_comparative(
            run,
            principle=(
                "Both answers must carry the same value in the field named verdict, "
                f"either {SAME} or {DIFFERENT}. That single field is the answer and other "
                "contracts will act on it, so two validators differing on it are not "
                "wording a judgement differently, they are asserting different things "
                "about the same two texts. The accompanying sentence is not compared."
            ),
        )

        verdict = _read_verdict(raw)
        if not verdict:
            # Nothing is written. A cached wrong answer is worse than no cache,
            # because everything downstream inherits it without knowing.
            return json.dumps({
                "ok": False,
                "key": key,
                "error": "the round produced no readable verdict; ask about this pair again",
            })

        answer = json.dumps({
            "ok": True,
            "key": key,
            "verdict": verdict,
            "why": _read_why(raw),
            "settled_by": "a consensus round",
            "asked_by": _addr(gl.message.sender_address.as_hex),
            "at": _now_iso(),
            "first": a,
            "second": b,
        })
        self.answers[key] = answer
        self.keys.append(key)
        return answer

    # ------------------------------------------------------------------ reads

    @gl.public.view
    def verdict(self, first: str, second: str) -> str:
        """The answer for a pair, if it has one. Free, and the call other
        contracts should make before opening a round of their own."""
        first, second = str(first).strip(), str(second).strip()
        if len(first) > MAX_TEXT or len(second) > MAX_TEXT:
            return json.dumps({
                "ok": False,
                "error": "each text has to be %d characters or fewer" % MAX_TEXT,
            })
        key = _pair_key(first, second)
        if key not in self.answers:
            return json.dumps({"ok": False, "key": key, "error": "this pair has not been asked"})
        return self.answers[key]

    @gl.public.view
    def answer_at(self, index: str) -> str:
        position = self._as_index(index)
        if position is None:
            return json.dumps({"ok": False, "error": "no such answer"})
        return self.answers[self.keys[position]]

    @gl.public.view
    def page(self, start: str, count: str) -> str:
        try:
            first = max(0, int(str(start).strip()))
        except Exception:
            first = 0
        try:
            size = max(1, min(50, int(str(count).strip())))
        except Exception:
            size = 20

        out = []
        for position in range(first, min(first + size, len(self.keys))):
            out.append(json.loads(self.answers[self.keys[position]]))
        return json.dumps({"ok": True, "total": len(self.keys), "start": first, "answers": out})

    @gl.public.view
    def size(self) -> str:
        same = 0
        for key in self.keys:
            if json.loads(self.answers[key])["verdict"] == SAME:
                same += 1
        return json.dumps({
            "pairs_answered": len(self.keys),
            "same": same,
            "different": len(self.keys) - same,
            "note": ("each pair cost at most one round, ever: the answer is keyed by the two "
                     "texts unordered, so asking again is free and cannot differ"),
        })

    # ----------------------------------------------------------------- helper

    def _as_index(self, value: str) -> typing.Optional[int]:
        try:
            index = int(str(value).strip().strip('"').strip("'").strip())
        except Exception:
            return None
        if index < 0 or index >= len(self.keys):
            return None
        return index
