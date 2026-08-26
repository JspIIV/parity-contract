# Parity

**Do these two pieces of text say the same thing? Asked once on chain, answered
for everybody, never answered twice.**

* **Contract:** `0xCeBef83AA4f80DaE8F7EEA1de514bD15e9082f15` on GenLayer Studionet
  (supersedes `0xcFA1e4f929b5658F96994D25FA1b846A8d7b44c4`, see
  [Two boundaries a steward found](#two-boundaries-a-steward-found))
* Source: [`parity.py`](parity.py) · `python tests/reads_the_verdict.py`
* Contract only. The browser app that asks about pairs and shows every answer
  lives in [JspIIV/parity](https://github.com/JspIIV/parity) and is a separate
  submission: this repository is the contract and its test, nothing else.

---

## The gap it fills

"Are these the same" sits underneath a lot of on chain work: is this proposal a
duplicate, is this the refund already settled, do these terms differ from the
ones people agreed to, is this bug already filed. Every contract that needs it
today opens its own round, writes its own prompt, picks its own equivalence rule,
and gets its own answer to the same question.

Parity asks it in one place and **remembers**. A pair is keyed by its two texts,
unordered, with whitespace and case folded, so the second caller pays nothing and
gets exactly what the first caller got.

The cache is not an optimisation, it is the product. An oracle that answers the
same question differently on Tuesday is not an oracle, and a contract acting on
one of its answers has no way to know which day it asked.

## Verified on chain

Three pairs, on the deployment above:

| First | Second | Verdict | Settled by |
|---|---|---|---|
| refund in full within 14 days | repaid the entire amount no later than two weeks | **SAME** | a consensus round |
| refund in full within 14 days | refund **half** the amount within 14 days | **DIFFERENT** | a consensus round |
| refund in full within 14 days | `refund   the BUYER in full within 14 days.` | **SAME** | the contract, no round |

The first two say the interesting part: completely different words, same effect;
nearly identical words, different effect. The third never reached the network,
because paying validators to confirm a string equals itself is paying for
arithmetic.

## What it refuses to do

**An unreadable round records nothing.** Not a default and not a middle value.
The pair stays unasked and can be asked again. A cached wrong answer is worse
than no cache at all, because everything downstream inherits it without knowing.

**One field goes to consensus.** SAME or DIFFERENT. The explanation is recorded
and never compared: two honest readers word it differently, and binding it would
cost agreement for nothing. On this network a round binding four fields returned
`NOT_VOTED` six times in a row and completed once a derivable field was removed.

**Only whitespace and case are folded.** Stripping punctuation would quietly
merge texts a reader would call different, and deciding that is the whole job,
not something to do deterministically behind the reader's back.

## Interface

| | |
|---|---|
| `verdict(first, second)` | view. The answer if the pair has one. Free, and the call another contract should make first |
| `compare(first, second)` | returns the cached answer, or runs one round and records it |
| `page(start, count)`, `answer_at(i)`, `size()` | views |

`compare` checks the cache before the round, so asking about a settled pair costs
nothing and cannot produce a second, different answer.

## Notes for anyone building on it

**Model output arrives fenced.** The first deployment stored explanations with
the triple backticks still attached: the verdict survived because it is found by
substring, and the reason did not. Strip the fence before parsing, and test with
a fenced sample, which `tests/reads_the_verdict.py` does.

**Nothing inside the nondeterministic block reads storage or raises.** On chain
id 4221 a round that touches `self.<field>` from inside ends
`FINISHED_WITH_ERROR` every time, and a throw there cannot be caught outside: it
reverts the whole transaction, so the pair could never be asked about again.

## Two boundaries a steward found

Both were input and output edges rather than reasoning, and both put a wrong
answer into a cache that other contracts read as settled fact. That is the worst
place either could have landed.

**Long texts were trimmed, and the trimmed copy was the question.** Inputs over
1,500 characters were clipped and then fingerprinted, so two texts sharing a long
opening and disagreeing after it collapsed into one pair. A refund clause ending
"pay the worker in full" and the same clause ending "refund the client in full"
were the same cache entry, answered SAME, with no round ever comparing the part
that differed. Nothing is trimmed now: an over-limit text is refused with both
lengths, because a limit that silently drops the deciding words is not a limit,
it is a collision. On chain, that pair comes back
`{"ok": false, ... "lengths": [1524, 1527]}`.

**A verdict was matched by substring.** Asking whether `SAME` appeared anywhere
in the field accepted `NOT_THE_SAME`, `SAME_ONLY_IN_PART` and
`SAMENESS_UNCLEAR`, each of which carries the word and means something else. The
prose fallback had the same hole one level up: a sentence explaining why two
texts are not the same contains both words. The comparison is now `==` against
exactly `SAME` or `DIFFERENT`, and the prose fallback is gone. Recovering a badly
formatted answer was never worth a route where an explanation could vote. An
unreadable round costs one repeat; a misread one is cached forever.

`python tests/no_collision.py` covers both: sixteen verdict shapes, twelve of
which must decide nothing, and the long common-prefix pair, checked to be
identical for the first 1,500 characters and to still produce different
fingerprints and different pair keys.
