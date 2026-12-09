#!/usr/bin/env python3
"""ledger_check.py: parses a DELEGATION.md ledger and reports its state.

Structural enforcement for the delegation half: the gate is only satisfied when every
unit row is `verified` and the evidence section is non-empty.

Usage:
  python3 ledger_check.py [path/to/DELEGATION.md]

Exit codes:
  0  ledger complete (every row verified, evidence present)
  1  ledger incomplete (pending/done rows, or missing evidence), OR the ledger changed on
     disk before the verdict was printed (verdict VOID, no receipt signed)
  2  not a ledger (no header, no rows, or unparseable)

Port of ledger-check.mjs. The JavaScript test suite is the oracle: it runs unchanged
against this implementation (`AD_RUNTIME=python node tests/ledger-tests.mjs`), so any
divergence is a porting defect rather than a re-specified test.
"""

import hashlib
import os
import re
import subprocess
import sys
import time
import json
import math
import stat as statmod
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))
from gates import (  # noqa: E402  # type: ignore[import-not-found]
    node_fs_message, read_stable_regular_file, write_atomic)
from jsapi import (  # noqa: E402  # type: ignore[import-not-found]
    force_utf8_streams, normalize_argv)

# BEFORE anything can print -- see the function's docstring. MEASURED under
# `PYTHONCOERCECLOCALE=0 PYTHONUTF8=0 LC_ALL=C`, a DELEGATION.md whose unit name carries one
# non-ASCII character killed this script with UnicodeEncodeError at the row-listing print, where
# the oracle printed the row. A ledger checker that dies on the ledger it was handed is the
# loudest possible divergence.
force_utf8_streams()

# AND BEFORE anything can READ an argument -- see the function's docstring. This script takes the
# ledger PATH from argv, so a bad byte there changes which file the two runtimes even look for.
normalize_argv()

# why: cmdrun (lib/cmdrun.py, TRDD-2U56GG7S) is the one acceptance runner of both ledger
# checkers, so the re-run shares its shell semantics with the JS port. pipefail is built in, a
# refused construct comes back as a named FAIL row, and ledger mode discards the acceptance output
# and kills the whole process group, so an inherited pipe cannot hold this call open.
CMDRUN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib", "cmdrun.py")
ACCEPTANCE_TIMED_OUT = "timed out — the re-run budget ran out while this acceptance was running"


def run_acceptance(cmd, cwd, remaining_ms):
    """Run one acceptance command through cmdrun in ledger mode and map its answer to a code:
    0 for a pass, a non-zero int for a failed exit, or a message naming the timeout, the refusal
    or the runner failure. The outer call gets 15 s more than the budget, so the cmdrun timeout
    fires first and reports itself."""
    timeout_ms = min(86400000, max(1, math.ceil(remaining_ms)))
    req = {"command": cmd, "cwd": cwd, "mode": "ledger", "timeout_ms": timeout_ms}
    try:
        result = subprocess.run(
            [sys.executable, CMDRUN],
            input=json.dumps(req),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            timeout=(timeout_ms + 15000) / 1000,
            # cwd=None: the checker's own cwd is only where cmdrun starts; the acceptance runs in the cwd named in the request.
            cwd=None,
        )
    except subprocess.TimeoutExpired:
        return ACCEPTANCE_TIMED_OUT
    except OSError as err:
        return "cannot run cmdrun — " + str(err)
    # split on newline only, like the JS checker: str.splitlines() also splits on U+2028, U+001C and other separators that can occur inside a JSON reason
    lines = result.stdout.strip().split("\n")
    try:
        answer = json.loads(lines[0]) if len(lines) == 1 else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        return "cmdrun gave no valid answer"
    if answer.get("timed_out") is True:
        return ACCEPTANCE_TIMED_OUT
    if answer.get("refused") is True:
        return "refused by cmdrun: " + str(answer.get("reason"))
    if answer.get("bad_request") is True or answer.get("internal_error") is True:
        return "cmdrun: " + str(answer.get("reason"))
    status = answer.get("status")
    if isinstance(status, int) and not isinstance(status, bool):
        return 1 if status < 0 else status
    return "cmdrun gave no valid answer"


# why: the same runner vocabulary as a word set — a regex alternation of shell names trips the
# publish gate's injection scanner, and a dynamically built pattern trips its ReDoS rule.
RUNNER_WORDS = {
    "node", "python", "python3", "pytest", "git", "npx", "npm", "pnpm",
    "make", "tsc", "deno", "bash", "sh", "ruby", "go", "cargo",
}

# JavaScript's \w, \b and \d are ASCII-only; Python's are Unicode by default. re.ASCII fixes
# those three -- but it ALSO narrows \s, which JavaScript leaves Unicode-wide, so a pattern
# containing both cannot use the flag. Measured: with re.ASCII, `12\xa0tests passed` (a
# non-breaking space, what a paste out of a browser or a word processor routinely carries) is
# NOT a measured result to the port while it IS one to the oracle -- honest evidence silently
# demoted. So the flag is used only where no \s appears, and elsewhere \d and \b are spelled
# out as their ASCII selves.
NOT_WORD_BEFORE = r"(?<![0-9A-Za-z_])"
NOT_WORD_AFTER = r"(?![0-9A-Za-z_])"

# DEFINED HERE, ABOVE EVERY PATTERN, and that placement is forced rather than tidy: the first
# `\s` conversion below is `MEASURED_RESULT`, so a class defined after the patterns is a
# NameError at import. The block used to sit lower, which was fine only while `UNIT_HEADER` was
# its sole consumer.
#
# JS `String.prototype.trim()` strips WhiteSpace + LineTerminator, which is NOT Python's
# `str.strip()` set. Measured across 0..0x10FFFF (surrogates skipped) on 2026-09-07:
#   JS strips, Python does NOT:  U+FEFF
#   Python strips, JS does NOT:  U+001C U+001D U+001E U+001F U+0085
# The divergence runs BOTH WAYS, so "strip more" is not the fix -- the port must strip exactly
# this set and no other. A ledger saved as UTF-8-with-BOM by a Windows editor put U+FEFF on a
# Status cell and exited 0 under node, 1 under python3: same bytes, same command, opposite
# verdicts, and no differential could see it (tests/whitespace-diff.sh now does).
# SPELLED AS CODE POINTS, never as the characters themselves. Written literally, this constant
# is a run of invisible glyphs: unreadable in review, and silently destroyed by an editor that
# trims whitespace or a paste through anything that normalizes. Numbers survive all of that, and
# they are the only form in which a reader can check the set against the measurement above.
# Every converted regex reads this set through JS_WS_CLASS, so a change here rewrites all of them
# at once, far from here and invisible at every call site.
# Re-derive it by finding, in each runtime, the code points cp where (cp + "x" + cp) trims to "x".
_JS_TRIM_CODEPOINTS = (
    0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680,
    0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007,
    0x2008, 0x2009, 0x200A, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000,
    0xFEFF,
)
JS_TRIM = "".join(map(chr, _JS_TRIM_CODEPOINTS))

# The SAME set spelled as a character class, because ECMAScript defines `\s` as exactly the
# WhiteSpace + LineTerminator that `trim()` strips -- so one constant serves both, and the two
# cannot drift apart. Python's `\s` is NOT that set (see the divergence table above), so any
# ported pattern whose JS original wrote `\s` must write THIS instead.
# Measured 2026-09-07, and this is the defect that motivated it: with `\s+` here, the evidence
# line `**Unit<U+FEFF>1 --** the endpoint was retired.` opened a block under node and opened
# NOTHING under python3, so the abandoned-row marker stayed silent in the oracle and FIRED in
# the port. Same bytes, opposite output, no test covering it.
# JS_WS_CLASS_BODY is the escaped whitespace set WITHOUT the surrounding brackets, so it can go
# inside a NEGATED class `[^...]` (the CITATION site below) where the bracketed JS_WS_CLASS would
# close the class early. JS_WS_CLASS is redefined FROM it and keeps its exact value -- every other
# consumer is byte-identical. TRDD-REJRD8V5 item 6.
JS_WS_CLASS_BODY = "".join(map(re.escape, JS_TRIM))
JS_WS_CLASS = "[" + JS_WS_CLASS_BODY + "]"

# ECMAScript's `.` (no `/s` flag) excludes exactly the four LineTerminators -- LF, CR, U+2028,
# U+2029 -- while Python's `.` (no re.DOTALL) excludes ONLY `\n`. A pattern that ports JS's `.*`
# as Python's `.*` therefore keeps matching past a bare CR/U+2028/U+2029 where the oracle already
# stopped: on `Created: garbage\rmore text`, CREATED_FIELD's captured "rest" used to be
# `garbage\rmore text` in Python and only `garbage` in Node, so the "is not a real date" message
# named a different (and longer) candidate in each runtime for byte-identical input.
# NEL (U+0085) is deliberately ABSENT from this class: it is not one of JS's four
# LineTerminators, so JS's own dot already crosses it too -- adding it here would be a NEW
# divergence, not a fix. Gated by ledger-tests.mjs's per-terminator "invalid Created: stamp"
# rows (CR, U+2028, U+2029 must shorten; NEL is the control that must NOT).
JS_DOT_CLASS = r"[^\n\r\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]"
CODE_SPAN = re.compile(r"`[^`]+`")
FILENAME_SHAPED = re.compile(r"\b[A-Za-z0-9_./-]+\.[a-z0-9]{2,5}\b", re.I | re.A)
# TWO divergences on one line, and they must be fixed TOGETHER in this order -- MEASURED.
#
# 1. BODY. `\s` -> JS_WS_CLASS, as everywhere else in this file.
# 2. FLAGS. `re.I` -> `re.I | re.A`, because Python's `re.I` is NOT JavaScript's `/i`. JS `/i`
#    WITHOUT the `u` flag -- which is what the oracle uses -- refuses case foldings that map a
#    non-ASCII character onto an ASCII one. Python's performs them, so the evidence line
#    `12 paſſed` is STRONG evidence in the port and NOT in the oracle. The `[a-z]+` CLASS
#    diverges the same way, not just the literal alternation: Python folds U+017F, U+0131 and
#    U+0130 into `[a-z]`, JS does not.
#
# THE ORDER IS LOAD-BEARING, and the file's own `:55-59` comment is why: `re.A` narrows `\s` too.
# Applied to a pattern still spelling `\s` it would trade a fold divergence for a whitespace one
# -- measured at the sibling site, where `re.A`-first takes the divergent set from 6 code points
# to 19 by dropping every shared non-ASCII space (NBSP, U+2000-200A, U+3000...). Once the
# whitespace is an explicit literal class there is no `\s` left for `re.A` to narrow.
#
# `re.A` IS NOT UNCONDITIONALLY SAFE, and the reason it is safe HERE is narrower than "\s was the
# only problem" -- MEASURED: `re.A` also restricts IGNORECASE folding to ASCII, while JS non-`u`
# `/i` DOES fold non-ASCII to non-ASCII (it excludes only foldings onto an ASCII character). So
# `/é/i` matches `É` in the oracle, and `re.compile("é", re.I | re.A)` does NOT -- a divergence
# `re.A` would INTRODUCE. It cannot bite here because every case-bearing element in this pattern
# is ASCII (`[a-z]`, and the literal `passed|passing|pass|ok`), leaving the folding restriction
# nothing to act on. DO NOT copy `re.A` to a site containing a non-ASCII literal or class member
# on the strength of this comment; check that precondition there.
# `NOT_WORD_BEFORE`/`NOT_WORD_AFTER` are spelled as explicit ASCII classes rather than `\b`, so
# `re.A` has nothing to narrow there either.
# `FILENAME_SHAPED` above already ships `re.I | re.A`; this is the house form, not a new device.
MEASURED_RESULT = re.compile(
    NOT_WORD_BEFORE + r"[0-9]+" + JS_WS_CLASS + r"+(?:[a-z]+" + JS_WS_CLASS
    + r"+){0,3}(passed|passing|pass|ok)" + NOT_WORD_AFTER,
    re.I | re.A,
)
# Oracle `ledger-check.mjs:161` is `/exit\s+\d+/i`, and BOTH of its divergence axes bite here.
# MEASURED against the oracle over 8 probes: the pre-fix port disagreed on 5 of them.
#   exit<U+001C>0, exit<U+0085>0    port matched, node did NOT  (Python's `\s` is the wider set)
#   exit<U+FEFF>0                   node matched, port did NOT  (it runs BOTH ways -- "strip
#                                   more" is not the fix, the set must be exactly JS's)
#   ex<U+0131>t 0, EX<U+0130>T 0    port matched, node did NOT  (`re.I` folds non-ASCII onto
#                                   ASCII; JS `/i` without `u` refuses exactly those foldings)
# Controls that had to NOT move, and did not: `exit 0` (both match), `exit<NBSP>0` (NBSP is in
# both whitespace sets, both match), `exit <U+0660>` (both REFUSE -- the oracle's `\d` was
# already spelled `[0-9]` here, so that axis was closed before this change and the probe proves
# the fix did not reopen it).
# Order per :101-127: BODY first, FLAGS second. `re.A` is safe here by the precondition stated
# at :117-124 -- every case-bearing element is ASCII (`exit`), so the ASCII-folding restriction
# `re.A` adds has no non-ASCII literal to act on.
# GATED: the fold half by `tests/fixtures/exit-code-fold.md` and its ledger-tests case (one
# vector, U+0131 -- the probe list above is what bare `re.I` did, not the gated set); the
# whitespace half by whitespace-diff.sh's `exit-code` surface. Before that fixture, dropping
# `re.A` here reddened nothing (measured, 147 + 70 green).
EXIT_CODE = re.compile(r"exit" + JS_WS_CLASS + r"+[0-9]+", re.I | re.A)
# NO WHITESPACE in the span: `node test/run-tests.mjs` is a COMMAND that happens to name a
# path, and demanding that string exist as a file is nonsense. Only a bare path is a citation.
# `\s` -> JS_WS_CLASS_BODY at BOTH negated-class members: it is the oracle's `\s` by construction,
# and the unbracketed BODY is required because `[^` + JS_WS_CLASS + `]` would nest `[...]` inside
# `[^...]` and corrupt the class. TRDD-REJRD8V5 item 6 (the last `\s` site).
CITATION = re.compile(
    r"`([^`" + JS_WS_CLASS_BODY + r"]*/[^`" + JS_WS_CLASS_BODY + r"]*\.[A-Za-z0-9]{1,6})`"
)
# `re.A` is not cosmetic here: bare `re.I` folds U+017F/U+0131/U+0130/U+212A onto ASCII, so
# `**UNIT 1` (dotted-I) matched the literal `unit` in Python and NOT in node -- this finder
# decides evidence ATTRIBUTION, so over-matching reports a row BACKED that the oracle reports
# UNBACKED. JS `/i` without `u` refuses every non-ASCII->ASCII fold; `re.A` is how Python says
# the same thing. Safe on THIS pattern only because no case-bearing element is non-ASCII, and
# NOTHING ENFORCES THAT -- it is an eyeball check, so do NOT copy the flag onto another pattern
# on this comment's authority. `re.A` also narrows `\s`, `\d`, `\w` and `\b`, so "the pattern is
# pure ASCII" is not the test either; a pattern carrying `\d` would pass that reading and still
# be changed underneath you.
#
# NOT_WORD_AFTER stands in for the oracle's `\b` (`ledger-check.mjs:270`), and that rewrite is
# only valid while the quantifier is `+`. `\b` is two-sided; the lookahead is one-sided, and
# they agree solely because `[0-9]+` guarantees a word char to the left. Change it to `*` and
# `**Unit ` with no number matches here and not in node.
# Dotted ids (`1.2`, `1.2.1`) are captured whole, mirroring the oracle: `[0-9]+` alone keyed
# `**Unit 1.2 —**` as unit `1`. The group still ends on a digit, so NOT_WORD_AFTER stays valid.
UNIT_HEADER = re.compile(
    r"^\*\*unit" + JS_WS_CLASS + r"+([0-9]+(?:\.[0-9]+)*)" + NOT_WORD_AFTER, re.I | re.A
)

# The table-header FINDER, mirroring `ledger-check.mjs:47`'s `/^\|\s*#\s*\|/`. JS_WS_CLASS, never
# Python `\s` -- this is the single most consequential of the class's sites, because it does not
# decide how a row parses, it decides whether the file IS A LEDGER AT ALL.
#
# MEASURED before the fix, one byte after the header row's leading `|`, both runtimes, plus three
# controls (U+0020, U+0009, no pad -- all agreeing at exit 0, which is what proves the probe
# reached this line rather than failing earlier):
#   U+001C U+001D U+001E U+001F U+0085 -> node exit 2 `not a DELEGATION.md ledger` but port
#     exit 0 `ledger complete: every unit verified`. The port FAILED OPEN: it certified the work
#     done on a file the oracle refuses to parse.
#   U+FEFF -> the reverse (node 0, port 2), because that code point is the one JS `\s` matches
#     and Python's does not.
# Both directions come from the same disagreement, so the class substitution fixes both at once.
#
# Compiled at module level rather than inline in the `next()` below, deliberately: UNIT_HEADER
# above is the house form, eight more `\s` sites are still to be converted and will copy whatever
# this one does, and an inline four-term concatenation buried in a generator expression is the
# one shape in this file with no precedent.
TABLE_HEADER = re.compile(r"^\|" + JS_WS_CLASS + r"*#" + JS_WS_CLASS + r"*\|")

TRAILING_PIPE = re.compile(r"(^|[^\\])\|$")
SEPARATOR_CELL = re.compile(r"^:?-+:?$")
RECEIPT_RE = re.compile(r"\n?<!-- agents-discipline-check: [^>]*-->\n?")
PRIOR_RECEIPT = re.compile(r"<!-- agents-discipline-check: ([^ ]+) sha256:([0-9a-f]+) -->")
# TWO AXES ON ONE REGEX, both converted: the whitespace class (`\s` -> JS_WS_CLASS) and the LINE
# ANCHOR. The oracle is `/^Created(?::\s+(.*)|\s+(\d{4}-.*))$/m`, and ECMAScript's `^` under `/m`
# fires after ANY LineTerminator -- LF, CR, U+2028, U+2029 -- while Python's `re.M` fires after LF
# alone. So `re.M` is NOT the port of `/m`: on `x<CR>Created: 2099-...` the oracle reads a Created
# date and the port reads none, the staleness rule is silently skipped, and a stale artifact
# passes. The alternative below spells the four terminators and drops `re.M`; `^` without it is
# start-of-string, the fifth position `/m` fires at. The two non-ASCII terminators are `\N{...}`
# escapes, never literal characters, so they survive an editor, a paste and a normalizing diff.
# Gated by whitespace-diff.sh's `created` surface (the `\s` axis) and `created-lt` surface (the
# anchor axis, in BOTH directions: one `same` row per terminator against a narrowed anchor, and
# a NEL row against a widened one -- U+0085 breaks lines to Python and not to ECMAScript).
#
# An explicit colon ("Created:") marks the field regardless of what follows it -- that stays a
# named failure, not a shrug. Without a colon, only a line that continues straight into what
# looks like a date (`\d{4}-`) counts as the field; "Created 3 files" and "Created the parser"
# are prose and simply don't match, so the search (a plain leftmost `.search`, which -- because
# every candidate is anchored at its own line start -- finds exactly the FIRST matching line)
# falls through to a later, genuine line instead of stopping on prose.
#
# The captured "rest" uses JS_DOT_CLASS, never a bare `.*` -- see JS_DOT_CLASS's own comment: a
# bare Python `.` crosses CR/U+2028/U+2029 where the oracle's dot already stopped, so an invalid
# stamp followed by one of those and more prose used to name the WHOLE tail in Python's error
# message and only the short candidate in Node's.
#
# ONE pattern, not two: CREATED_FIELD captures the FULL untrimmed rest of the `Created` line (so
# the "is not a real date" message can name it verbatim), and the stamp candidate is derived from
# THAT captured text at the call site by matching CREATED_STAMP_RE itself against it (no `$`,
# see that regex's own comment) and requiring whatever follows the match to be empty or start
# with whitespace -- so a well-formed stamp can carry trailing prose. NOT a plain "first
# whitespace-delimited token" split: CREATED_STAMP_RE's own `[T ]` separator can itself BE an
# ordinary space (`Created: 2099-09-24 10:00Z`), so splitting rest on the first whitespace
# character would truncate a valid space-separated stamp before its time half. A prior version
# kept a second regex (CREATED_STAMP_PREFIX) that duplicated the whole date shape just to find
# this same boundary; matching CREATED_STAMP_RE itself finds it with no second copy of the
# grammar. The oracle (ledger-check.mjs, createdFieldM) makes the same simplification; keep both
# runtimes' split identical.
CREATED_FIELD = re.compile(
    r"(?:^|(?<=[\n\r\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]))Created"
    r"(?::" + JS_WS_CLASS + r"+(" + JS_DOT_CLASS + r"*)|"
    + JS_WS_CLASS + r"+([0-9]{4}-" + JS_DOT_CLASS + r"*))"
)
# A bare presence check for a `Created:`-shaped line ANYWHERE past the delegation table, used
# only to name the "you put it in the wrong place" hint on the missing-date warning -- never to
# read a date from it. Deliberately looser than CREATED_FIELD (no colon-vs-prose split): a
# coordinator who wrote `Created 2099-...` without a colon below the table gets the same hint as
# one who wrote `Created:`.
CREATED_LATE_HINT = re.compile(
    r"(?:^|(?<=[\n\r\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]))Created:?" + JS_WS_CLASS
    + r"+[0-9]{4}-"
)

# Created-stamp grammar, declared ONCE and ported line-for-line to ledger-check.mjs's
# CREATED_STAMP_RE, because leaving calendar validity to fromisoformat/Date.parse made parity
# an accident of engine leniency: fromisoformat rejects an impossible date outright
# ("day is out of range for month"), Date.parse instead rolls it over (`2026-02-30T10:00Z` ->
# March 2), and Date.parse alone also accepts a non-ES `+0200` offset. Shape: YYYY-MM-DD, `T`
# or a space, HH:mm, optional :ss with optional .fraction, optional Z/+HH:mm/+HHmm. Hour 24
# legal ONLY as exactly 24:00[:00[.0...]] (next-day midnight) -- checked separately below,
# never by the shape alone.
# Year must be 1971-2999 inclusive, else the stamp is skipped -- checked separately below,
# never by the shape alone. Two reasons: (1) the next-day rollover on 24:00 does
# `dt += timedelta(days=1)`, which raises an uncaught OverflowError once `dt` is already
# datetime.max's day (year 9999); (2) a naive (no-offset) datetime's `.timestamp()` goes
# through the platform C `mktime`/`localtime`, which probes local time at t +/- 24h -- on
# Windows, any no-offset stamp within about 38h of the epoch reaches localtime_s with a
# negative value and raises OSError, so the floor is 1971, not 1970, to keep every stamp at
# least 24h clear of that boundary; the 2999 ceiling plus 24h plus a 14h offset stays inside
# Windows' 3000-12-31 limit. Node's `Date` has no such limit, so without a shared cap the two
# runtimes would diverge by engine instead of agreeing the stamp is invalid.
# This range also replaces (not stacks on top of) the old bare `year < 100` guard: `\d{4}`
# alone let `year` through as low as 0, where `datetime(0, ...)` (Python: raises ValueError) and
# `new Date(0, ...)` (JS: silently maps years 0-99 to 1900-1999, a documented `Date` legacy
# footgun) disagree on what a low 4-digit year even means -- 1971-2999 already excludes that
# whole ambiguous range, so a second, narrower guard added nothing.
# The offset sign, hours and minutes are captured directly here (groups 9-11) instead of via a
# second regex re-parsed from group 8's text -- a stamp that matched this grammar's offset shape
# cannot then fail to match a laxer copy of the same shape, so the second parse was always
# either redundant or (if it ever drifted from this one) a silent source of divergence.
# No trailing `$`: this regex is `.match()`-ed against the Created field's whole captured rest
# (which may carry trailing prose after a valid stamp), so "did the match consume everything" is
# checked explicitly by each caller instead of baked into the pattern -- parse_created_stamp below
# requires exactly that for its own "is this string, as a whole, a valid stamp" use; the
# Created-field call site (ledger_check.py's created lookup) instead requires only that whatever
# follows the match is empty or itself whitespace, which is what lets trailing prose ride along.
CREATED_STAMP_RE = re.compile(
    r"^([0-9]{4})-([0-9]{2})-([0-9]{2})[T ]([0-9]{2}):([0-9]{2})"
    r"(?::([0-9]{2})(?:\.([0-9]+))?)?(?:(Z)|([+-])([0-9]{2}):?([0-9]{2}))?"
)


def _is_leap_year(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


_DAYS_IN_MONTH = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _days_in_month(y, m):
    return 29 if m == 2 and _is_leap_year(y) else _DAYS_IN_MONTH[m - 1]


def parse_created_stamp(raw):
    """Validate a `Created:` stamp against the declared grammar above and return the instant
    it denotes, in epoch ms -- or None when the stamp is out of shape or not a real calendar
    date/time. Never falls back to fromisoformat on the raw text: its strictness (rejecting
    `2026-02-30` outright, where Node rolls it over) is exactly the engine quirk this function
    exists to remove."""
    m = CREATED_STAMP_RE.match(raw)
    # CREATED_STAMP_RE carries no trailing `$` (see its own comment) -- here, validating a whole
    # candidate string as a stamp, requiring the match to consume it entirely is this caller's own
    # job, not the pattern's.
    if not m or m.end() != len(raw):
        return None
    y_s, mo_s, d_s, h_s, mi_s, s_s, frac_s, z_flag, off_sign, oh_s, om_s = m.groups()
    year, month, day = int(y_s), int(mo_s), int(d_s)
    hour, minute = int(h_s), int(mi_s)
    second = int(s_s) if s_s is not None else 0
    # See the grammar comment above CREATED_STAMP_RE: outside 1971-2999 either runtime can
    # raise on a stamp that is otherwise well-formed, so the range is part of the grammar
    # rather than a try/except bolted around the arithmetic below.
    if year < 1971 or year > 2999:
        return None
    if not (1 <= month <= 12):
        return None
    if not (1 <= day <= _days_in_month(year, month)):
        return None
    if minute > 59 or second > 59:
        return None
    next_day = False
    if hour == 24:
        # Hour 24 denotes next-day midnight and is legal ONLY as exactly 24:00, 24:00:00, or
        # 24:00:00 with an all-zero fraction -- any non-zero minute/second/fraction is out of shape.
        if minute != 0:
            return None
        if s_s is not None and second != 0:
            return None
        if frac_s is not None and any(c != "0" for c in frac_s):
            return None
        next_day = True
    elif hour > 23:
        return None
    offset_minutes = None
    if z_flag:
        offset_minutes = 0
    elif off_sign:
        oh, omin = int(oh_s), int(om_s)
        if oh > 23 or omin > 59:
            return None
        offset_minutes = (-1 if off_sign == "-" else 1) * (oh * 60 + omin)
    frac_ms = float("0." + frac_s) * 1000 if frac_s else 0.0
    dt = datetime(year, month, day, 0 if next_day else hour, minute, second)
    if next_day:
        dt += timedelta(days=1)
    if offset_minutes is None:
        # No offset: local time, built from validated components -- never fromisoformat on raw
        # text. A naive datetime's .timestamp() already assumes local time (Python docs), so no
        # extra conversion is needed here.
        return dt.timestamp() * 1000 + frac_ms
    # `Z` or an explicit offset: an absolute instant computed from the UTC components.
    dt = dt.replace(tzinfo=timezone(timedelta(minutes=offset_minutes)))
    return dt.timestamp() * 1000 + frac_ms


path = sys.argv[1] if len(sys.argv) > 1 else "DELEGATION.md"


def fail(code, msg):
    print(msg, file=sys.stderr)
    sys.exit(code)


try:
    # Every other reader in this codebase goes through read_stable_regular_file; a plain read
    # has no size cap, no regular-file assertion and no O_NOFOLLOW. A FIFO passed as argv
    # blocked the process forever -- an unbounded wait in the one script a coordinator is told
    # to run on a ledger it may not have written.
    text = read_stable_regular_file(path, label="ledger")
except OSError as err:
    # ledger-check.mjs:41 interpolates `err.message`, which is node's fs shape and NOT Python's
    # str(). MEASURED on a missing ledger, the same divergence 9071a84 fixed in gate-lint:
    #     oracle  ... : ENOENT: no such file or directory, open '<path>'
    #     port    ... : [Errno 2] No such file or directory: '<path>'
    # THE SECOND SITE OF ONE DEFECT, and the reason it survived the commit that fixed the first
    # is that no sweep followed it -- the same way the EXPECT-warning ensure_ascii defect
    # survived the lease-write commit that fixed its twin. Found by argv-diff.sh on its first
    # run, driving a second CLI purely because "every CLI" had been claimed at three of four
    # before. The `errno is not None` guard preserves the helper's OWN raised errors (kind check,
    # size cap), which carry no errno and whose text is already the message the oracle prints.
    fail(2, "agents-discipline: cannot read " + path + ": " +
            (node_fs_message(err, "open") if err.errno is not None else str(err)))

lines = text.split("\n")

# Find the table: a line starting with `| # |` is the header we accept.
header_idx = next((i for i, l in enumerate(lines) if TABLE_HEADER.match(l)), -1)
if header_idx == -1:
    fail(2, f"agents-discipline: {path} is not a DELEGATION.md ledger (no unit table header)")

# The header's width is the contract every row is held to. Without it the only shape check
# was `len(cells) < 6`, which cannot see the failure that actually happens: an UNESCAPED pipe
# inside an Acceptance command adds a column, so a 6-column row becomes 7 cells, passes the
# `< 6` test, and `Status` is then read from the wrong cell. The row parses silently as
# whatever the shifted text happens to say. Widening the table has the mirror problem: a row
# omitting the new trailing columns reads them as missing forever, with no error.
_header = lines[header_idx].strip(JS_TRIM)
column_count = (
    len(_header.replace("\\|", " ").split("|"))
    - 1
    - (1 if TRAILING_PIPE.search(_header) else 0)
)

rows = []
malformed = []
for i in range(header_idx + 1, len(lines)):
    line = lines[i].strip(JS_TRIM)
    if not line:
        continue
    if not line.startswith("|"):
        break  # table ended
    # A trailing pipe only delimits when it is UNESCAPED. Testing the RAW line while splitting
    # the ESCAPED one silently dropped a last cell ending in `\|` -- and since the header used
    # the same wrong test, the two agreed and no malformed error fired. The column vanished.
    parts = line.replace("\\|", "\0").split("|")
    cells = [c.strip(JS_TRIM).replace("\0", "|") for c in parts[1:(-1 if TRAILING_PIPE.search(line) else None)]]
    # Separator row: every cell is dashes and/or colons (`---`, `:--`, `:--:`, `--:`).
    if all(c == "" or SEPARATOR_CELL.match(c) for c in cells):
        continue
    if len(cells) < 6 or len(cells) != column_count:
        # Direction matters, because the two causes need opposite fixes: too MANY cells is
        # almost always an unescaped pipe inside a command, too FEW is a row that never got
        # the columns the header added.
        if len(cells) < 6:
            why = f"only {len(cells)} cells; a unit row needs at least 6"
        elif len(cells) > column_count:
            why = (
                f"{len(cells)} cells but the header declares {column_count}"
                " — escape a literal pipe inside a cell as \\|"
            )
        else:
            why = (
                f"{len(cells)} cells but the header declares {column_count}"
                f" — the row is missing {column_count - len(cells)} trailing cell(s)"
            )
        malformed.append({"line": i + 1, "cells": cells, "why": why})
        continue
    if cells[0] == "..." or cells[1] == "...":
        continue  # template placeholder row
    rows.append({
        "unit": cells[0],
        "name": cells[1],
        "files": cells[2],
        "worker": cells[3],
        "acceptance": cells[4],
        "status": cells[5].lower(),
    })

if not rows:
    # Every diagnostic below this point is printed by the summary, which this bail skips. So a
    # ledger whose rows are ALL malformed used to report "no unit rows" on a file that visibly
    # has rows, with the reason already computed and then thrown away. Say it here instead.
    if malformed:
        detail = "\n".join(f"    - line {m['line']}: {m['why']}" for m in malformed)
        fail(2, f"agents-discipline: {path} has a table header but every row is malformed:\n{detail}")
    fail(2, f"agents-discipline: {path} has a table header but no unit rows")

# `abandoned` is TERMINAL-but-unsuccessful: the unit cannot be finished, its Evidence block
# carries the reason, and the ledger reports a required handoff rather than completion. Kept OUT
# of `unverified` because those two say opposite things -- one is "still coming", the other
# "never coming". Mirrors the gate half (`gate_check` HANDOFF REQUIRED, exit 1).
counts = {"pending": 0, "done": 0, "verified": 0, "abandoned": 0, "other": 0}
unverified = []
abandoned = []
for r in rows:
    # Membership in `counts` itself, matching the oracle's hasOwnProperty test exactly -- a dict
    # inherits no keys, so a status of `constructor`/`toString` lands in `other` here and used to
    # VANISH in node (prototype lookup made its `=== undefined` guard false and stored NaN). The
    # oracle was fixed to agree; this line is the shape both runtimes now share.
    if r["status"] in counts:
        counts[r["status"]] += 1
    else:
        counts["other"] += 1
    if r["status"] == "abandoned":
        abandoned.append(r)
    elif r["status"] != "verified":
        unverified.append(r)


def is_strong_evidence(l):
    """True when a line names something concrete: a command-shaped code span, a file path, or
    a measured result. Single words and generic phrases fail on purpose, so "verified" or
    "`done`" do not pass."""
    for s in CODE_SPAN.findall(l):
        inner = s[1:-1].strip(JS_TRIM)
        # `\s` -> JS_WS_CLASS. The two divergence directions do NOT have the same reach, and the
        # first draft of this comment claimed they did -- MEASURED after a review caught it:
        #   U+FEFF IS in the JS trim set, so the `strip(JS_TRIM)` above removes it at the EDGES.
        #     It reaches this test only from INSIDE the span: `pyt<U+FEFF>est` bears whitespace
        #     to node and is a runner-word miss to the port.
        #   U+001C..U+001F and U+0085 are NOT in that set, so they survive at EVERY position --
        #     leading, trailing, and as the whole span (`pytest<U+0085>`.strip(JS_TRIM) is still
        #     7 characters). Each is whitespace to Python and an ordinary character to node.
        # So "the strip leaves only interior pads" is true of ONE code point and false of five.
        # Both directions reach the VERDICT, not merely the predicate: `evidence: present` vs
        # `MISSING`, hence `-> ledger complete` against `-> ledger INCOMPLETE.` on the same bytes.
        #
        # All five were measured at all three positions, not three measured and two inferred from
        # the trim-set constant -- an earlier draft did the latter under a MEASURED heading.
        #
        # GATED AT THE INTERIOR POSITION ONLY -- that is the one shape where all six code points
        # diverge, so it is the only shape a single writer can cover. The edge positions are fixed
        # by this same expression and are NOT separately gated. PREDICTION, not a result: a writer
        # padding the span EDGE should red for the five and pass for U+FEFF (stripped at the edges,
        # so both runtimes see the bare runner word). Nobody has run it.
        #
        # `[/.]` NEEDS NO CONVERSION -- two literal ASCII characters, no shorthand class.
        #
        # The sibling `\s` in `acceptance_command` (:594) is converted too, gated by
        # whitespace-diff.sh's `acceptance-command` rows (writer + `_control ... stays` + six
        # cases, SKIP_RERUN unset for those rows only) -- the earlier "needs its own harness"
        # claim was withdrawn in TRDD-REJRD8V5.
        if re.search(JS_WS_CLASS, inner) or re.search(r"[/.]", inner):
            return True
        # A runner word counts only when it IS the span -- `pytest`, `make`. The scan this
        # replaced read the whole LINE and split on non-alphanumerics, so "I will go to the
        # shop" was strong evidence: `go` is a runner. One English sentence satisfied the
        # evidence requirement for an entire ledger.
        if inner.lower() in RUNNER_WORDS:
            return True
    # {2,5}, not {1,5}: a one-character extension made "U.S.A." look like a filename. The
    # trade is real -- `main.c`, `foo.h` and `analysis.R` no longer read as filename-shaped in
    # UNBACKTICKED prose. Cite those in backticks, where the span loop above accepts any path
    # character. The citation pattern is untouched.
    if FILENAME_SHAPED.search(l):
        return True
    # `of` dropped ("3 of them" is not a measured result), and intervening words allowed,
    # because the natural way to report a real run is "93 tests passed".
    if MEASURED_RESULT.search(l):
        return True
    if EXIT_CODE.search(l):
        return True
    return False


# Evidence: content after the table. The template's "## Rules of this ledger" section is
# boilerplate and is skipped structurally, by heading, so template wording can change without
# breaking the check.
evidence_lines = []
in_rules_section = False
for i in range(header_idx + 1, len(lines)):
    l = lines[i].strip(JS_TRIM)
    if l == "":
        continue
    # `\s` -> JS_WS_CLASS on BOTH expressions. These are one construct but two decisions, with
    # different blast radii: the first says whether the line is a HEADING at all (a heading is
    # dropped from the evidence scan entirely, so it decides what can corroborate a row), the
    # second whether it is the boilerplate section to skip. Measured in both directions --
    # `##<U+001C>Notes` was a heading to the port alone, `##<U+FEFF>Notes` to node alone.
    # Gated by whitespace-diff.sh's `heading-finder` and `rules-heading` surfaces, one writer
    # per line, so reverting either of the two alone reds exactly one of them.
    #
    # `$` NEEDS NO CONVERSION, and that is measured rather than skipped: `lines` is
    # `text.split("\n")`, so `l` contains no newline and Python's match-before-a-final-newline
    # case has nothing to fire on. Here `$` is end-of-string in both runtimes.
    #
    # `re.I | re.A`, not bare `re.I`: Python's `re.I` folds U+017F (and U+0131/U+0130/U+212A)
    # onto ASCII where JS `/i` without `/u` refuses, so a heading with U+017F in `Rules` was the
    # boilerplate heading to the port alone -- the port skipped a section the oracle scored as
    # evidence (MEASURED: `evidence: MISSING` here, `present` in node, on the fixture below).
    # `re.A` is safe HERE by the `:111-117` precondition: no `\s`/`\w`/`\b`/`\d` remains for it
    # to narrow (the whitespace is `JS_WS_CLASS`, an explicit class), and its ASCII-only folding
    # has nothing to refuse -- every case-bearing element is ASCII, and the class members are
    # whitespace, which has no case. Gated by `tests/fixtures/rules-heading-fold.md` and its
    # ledger-tests case under `AD_RUNTIME=python node tests/ledger-tests.mjs`; only U+017F is
    # exercised there, the other three fold characters are named as examples, not as gated.
    if re.match(r"^##" + JS_WS_CLASS + r"+", l):
        in_rules_section = bool(
            re.match(
                r"^##" + JS_WS_CLASS + r"+Rules of this ledger" + JS_WS_CLASS + r"*$",
                l,
                re.I | re.A,
            )
        )
        continue
    if l.startswith("|"):
        continue  # still in the table
    # STICKY until the next heading, on purpose -- the rules section is several lines. Gated by
    # ledger-tests' "copy the template and flip every status" case under
    # `AD_RUNTIME=python node tests/ledger-tests.mjs`: the template's own rules bullets score
    # strong if leaked, so an early reset reds `evidence: MISSING` there; its arming case checks
    # that those bullets still score strong when the section is not skipped.
    if in_rules_section:
        continue  # template rules boilerplate
    if l.lower().startswith("units:"):
        continue
    # Drop a line that IS a placeholder, not any line that CONTAINS angle brackets. The old
    # test killed real evidence in every language with generics: "changed the signature to
    # Vec<String>, 12 tests passed" was discarded -- and since the drop takes the whole line,
    # a `**Unit N —**` header goes with it, so the unit's entire block disappears and the row
    # reports UNBACKED with nothing explaining why.
    # Require a letter or digit to survive the strip, rather than enumerating punctuation: the
    # enumerating form needed a patch per character (it listed the ASCII hyphen but not the
    # em-dash this skill's own format uses), and an ASCII-only class dropped evidence written
    # in any script without Latin letters -- "тесты пройдены" and "テスト成功" both vanished,
    # taking their unit block with them. `str.isalnum()` is Unicode-aware, which is what the
    # JavaScript oracle's `\p{L}\p{N}` means; Python's `re` has no `\p{...}`, so this is the
    # faithful form rather than a third-party regex dependency.
    if not any(ch.isalnum() for ch in re.sub(r"<[^>]+>", "", l)):
        continue
    evidence_lines.append(l)

evidence_ok = sum(1 for l in evidence_lines if is_strong_evidence(l)) >= 1
evidence_text = "\n".join(evidence_lines)

# ---------------------------------------------------------------------------
# Artifact corroboration.
#
# Everything above reads PROSE the coordinator wrote, so everything above can be invented in
# one keystroke. This section does not read the ledger's claims -- it reads the FILESYSTEM,
# and asks whether the artifacts the ledger names are actually there. To pass, a fabricator
# must now CREATE FILES at the paths it invented, non-empty, dated after the ledger began.
#
# STALE-ARTIFACT RULE: an artifact older than the ledger cannot be evidence FOR THIS RUN.
artifact_paths = [m.strip(JS_TRIM) for m in CITATION.findall(evidence_text)]

# Per-unit Evidence blocks, sliced by LINE-INITIAL `**Unit N` headers. The per-unit regex this
# replaced could not terminate a block -- both its lookaheads needed text the evidence scan
# above had already removed -- so every block ran to end-of-text and one real artifact cited
# under the LAST unit backed every invented row above it.
#
# Line-anchored is load-bearing: a substring test for "Unit 1" also matches prose that merely
# mentions a unit (the template's own Evidence how-to did), reproducing the same over-crediting
# on an unmodified template. Slicing also removes the untrusted-cell regex interpolation:
# a unit cell of `(a+)+$` used to be compiled and matched with no budget.
#
# DELIBERATE BEHAVIOUR CHANGE (inherited from the oracle): only `**Unit N` is recognised, the
# one shape templates/DELEGATION.md documents. Evidence under no header at all backs no row.
evidence_blocks = {}
_current = None
for line in evidence_text.split("\n"):
    # Case-insensitive: `**unit 1 —**` is the same header a human meant to write, and matching
    # it case-sensitively would silently yield an empty block and report the row UNBACKED for
    # a reason no message names.
    m = UNIT_HEADER.match(line)
    if m:
        _current = m.group(1)
    if _current is not None:
        evidence_blocks[_current] = evidence_blocks.get(_current, "") + line + "\n"


def evidence_block_for(unit):
    return evidence_blocks.get(str(unit).strip(JS_TRIM), "")


def existing_artifacts_in(block, bases):
    found = []
    for rel in (m.strip(JS_TRIM) for m in CITATION.findall(block)):
        cands = [rel] if os.path.isabs(rel) else [os.path.join(b, rel) for b in bases]
        if any(os.path.exists(c) for c in cands):
            found.append(rel)
    return found


# Resolution walks UP from the ledger, because a cited path is written relative to the PROJECT,
# not to wherever the ledger happens to sit. Resolving only against the ledger's own directory
# would redden every honest ledger of that shape -- the one failure mode that guarantees a gate
# gets switched off instead of obeyed.
bases = []
_d = os.path.dirname(os.path.abspath(path))
while True:
    bases.append(_d)
    if _d == os.path.dirname(_d):
        break
    _d = os.path.dirname(_d)
bases.append(os.getcwd())

missing_artifacts = []
empty_artifacts = []
stale_artifacts = []
artifacts_ok = True

if any(r["status"] == "verified" for r in rows):
    # The ledger's own start time, so "newer than the ledger" is answerable. Absent it, the
    # staleness rule is skipped rather than guessed -- a check that invents its own baseline
    # would fail honest ledgers, and a gate that cries wolf gets deleted.
    created_ms = None
    # The field is looked up ONLY in the header -- the text before the first delegation-table
    # header line (the same `| # |` line header_idx already found). An example `| # |` table
    # pasted into the header prose would itself end the header under this rule, which is
    # consistent with the row parser above already taking the FIRST such line as the delegation
    # table, not just the real one.
    # why: `CREATED.search(text)` / `CREATED_LINE.search(text)` used to search the WHOLE ledger
    # independently of each other, so an evidence line like "Created the parser in
    # src/parse.py." (prose, not a field) was taken as the field by CREATED_LINE and failed an
    # honest ledger; and worse, when the header held ONLY prose ("Created the parser first.")
    # ahead of a genuine `Created:` stamp written after the table, CREATED_LINE.search and
    # CREATED.search disagreed on WHICH line they matched -- CREATED_LINE stopped at the prose
    # while CREATED kept scanning to the later real stamp -- so this port passed a ledger the
    # oracle (whose single `.match()` call can only ever see the first hit) failed on.
    # `header_idx` can never be -1 here: the `| # |` finder above already called `fail(2, ...)`
    # and exited when no table header exists, so a table is guaranteed found by this point. The
    # old `text if header_idx == -1 else ...` fallback for "no table -> search the whole text"
    # could therefore never execute; deleted rather than kept as inert insurance. Asserted below,
    # not just commented, so a future reordering that breaks the guarantee fails loudly with an
    # internal-error exit instead of silently slicing `lines[:-1]` / `lines[-1:]`.
    if header_idx < 0:
        fail(2, "agents-discipline: internal error: header_idx is negative at Created-field lookup")
    header_text = "\n".join(lines[:header_idx])
    created_field_m = CREATED_FIELD.search(header_text)
    if created_field_m:
        rest = created_field_m.group(1)
        if rest is None:
            rest = created_field_m.group(2)
        # The stamp candidate is CREATED_STAMP_RE's own match against `rest`, from its start, kept
        # only when whatever follows that match is empty or whitespace -- see CREATED_STAMP_RE's
        # and CREATED_FIELD's own comments for why this isn't a plain first-token split. Validated
        # against the ONE declared grammar instead of each engine's own date parser, so parity no
        # longer depends on fromisoformat and Date.parse happening to agree on which stamps are real.
        stamp_m = CREATED_STAMP_RE.match(rest)
        token = rest
        if stamp_m:
            tail = rest[stamp_m.end():]
            if tail == "" or re.match(JS_WS_CLASS, tail):
                token = stamp_m.group(0)
        created_ms = parse_created_stamp(token)
        if created_ms is None:
            # A `Created:` line that is present but not a real, in-grammar stamp used to be
            # silently treated the same as no line at all -- the staleness rule just went quiet.
            # That let a typo'd date defeat the one check that catches stale, re-cited evidence.
            # A line that exists and is wrong is a ledger defect, not a shrug.
            # `.strip(JS_TRIM)`, never a bare `.strip()`: Python's default strip set and JS's
            # `.trim()` set disagree in BOTH directions (see JS_TRIM's own definition, above) --
            # a bare `.strip()` here would silently remove a pad character (e.g. U+001C) that
            # ledger-check.mjs's `.trim()` leaves in place, so the two runtimes would name a
            # DIFFERENT bad stamp for byte-identical input. Naming the WHOLE rest (not just the
            # first token) means a garbage first token still gets a message a coordinator can
            # find in the file verbatim, trailing prose and all.
            bad = rest.strip(JS_TRIM)
            fail(1, f"agents-discipline: Created: {bad} is not a real date -- fix it or remove the line")
    else:
        # A `Created:` line written below the delegation table is invisible to the header-only
        # lookup above -- name that explicitly rather than leaving a coordinator to guess why
        # the staleness check stayed off after they typed a date that looks perfectly fine.
        # `header_idx` was already asserted non-negative above; no repeat check needed here.
        late_text = "\n".join(lines[header_idx:])
        late_hit = bool(CREATED_LATE_HINT.search(late_text))
        # stdout, not stderr: this is a successful run's own report (like the summary below), not
        # a failure -- a warning that only showed up on stderr would be invisible to a caller
        # that pipes just stdout, which is exactly the audience this line exists to reach.
        hint = (
            " (a Created: line after the delegation table is not read -- move it above the table)"
            if late_hit else ""
        )
        print("agents-discipline: no Created: date -- the file-age check was skipped" + hint)

    for p in artifact_paths:
        cands = [p] if os.path.isabs(p) else [os.path.join(b, p) for b in bases]
        hit = next((c for c in cands if os.path.exists(c)), None)
        if hit is None:
            missing_artifacts.append(p)
            continue
        st = os.stat(hit)
        # S_ISREG on the stat already taken, not a second os.path.isfile() call: two syscalls
        # leave a window where the file vanishes between them, and isfile() swallows the error
        # and answers False, so a zero-byte artifact would be judged by the staleness branch
        # using the FIRST stat. The oracle asks its one stat object; so does this.
        if statmod.S_ISREG(st.st_mode) and st.st_size == 0:
            empty_artifacts.append(p)
        # `st_mtime_ns / 1e6`, not `st_mtime * 1000`: `st_mtime` is a float truncated from the
        # same nanosecond count, so multiplying it back up loses precision `mtimeMs` (Node) never
        # did -- a Created stamp landing inside that lost fraction could read either side of it
        # depending on which runtime ran the check.
        elif created_ms is not None and st.st_mtime_ns / 1e6 < created_ms:
            stale_artifacts.append(p)
    artifacts_ok = not (missing_artifacts or empty_artifacts or stale_artifacts)

# ---------------------------------------------------------------------------
# Acceptance RE-RUN — the only check here that does not take the coordinator's word.
#
# When a row's Acceptance cell holds a runnable command, the checker RUNS IT and reads the exit
# code itself. To fake a command-backed row you must make the real command really pass, which
# is indistinguishable from doing the work.
#
# A row whose acceptance CANNOT be a command is reported as unreproducible, not failed. Real
# acceptance criteria legitimately include "the card carries a first-hand argument with
# file:line" — no exit code expresses that, and failing those would redden honest ledgers.


def acceptance_command(cell):
    for s in CODE_SPAN.findall(cell):
        inner = s[1:-1].strip(JS_TRIM)
        # A command, not a bare path or a single word: it must have an argument or a runner.
        if re.search(JS_WS_CLASS, inner) and re.match(r"^[A-Za-z0-9_./-]+", inner):
            return inner
    return None


# Run from the project, not from wherever the checker was invoked: acceptance commands are
# written relative to the repo the work happened in.
run_cwd = os.path.dirname(os.path.abspath(path))
_d = run_cwd
while True:
    if os.path.exists(os.path.join(_d, ".git")):
        run_cwd = _d
        break
    if _d == os.path.dirname(_d):
        break
    _d = os.path.dirname(_d)

# A no-op acceptance is one that exits 0 NO MATTER WHAT, so writing one is an attempt to
# satisfy the re-run without testing anything. The bar is UNCONDITIONAL success, and getting
# that bar wrong broke both previous attempts, in opposite directions:
#
#   FALSE POSITIVES. `test -f x`, `[ -f x ]`, `ls dist/*.js` and `cat f` all EXIT 1 when the
#   thing is missing. They are WEAK checks, not tautologies. Rejecting them reddens honest
#   ledgers, and a check that reddens honest ledgers is a check someone eventually deletes.
#
#   ESCAPES. `pytest -q || true` exits 0 unconditionally. No whole-command regex can see it,
#   because the cheat lives in the OPERATOR, not in any one word.
ALWAYS_TRUE = re.compile(
    # `\Z`, not `$`: Python's `$` also matches just before a trailing newline, JavaScript's
    # does not. Unreachable today (cells come from one stripped table line) and spelled
    # exactly anyway, because the next edit is where an inexact anchor gets noticed.
    #
    # `\s` -> JS_WS_CLASS at ALL THREE occurrences, in ONE edit: they are alternatives of one
    # pattern deciding one verdict, so converting two would leave the third diverging on the
    # same bytes. The divergence runs BOTH WAYS -- Python's `\s` also matches U+001C..U+001F
    # and U+0085, node's also matches U+FEFF -- so this is not "strip more", it is "strip
    # exactly node's set", which is what JS_WS_CLASS is.
    #
    # This comment quotes `\s` literally, so a grep scoped to this whole block counts those
    # occurrences too. Scope any such count to the two pattern lines below, never to the span:
    # a count over the span reads 2, which is the comment, not the pattern.
    #
    # Stated as MECHANISM, not as a verdict pair: `exit<U+001C>0` is a no-op to the unconverted
    # port and an ordinary command to node. Which line each runtime then PRINTS depends on the
    # row's artifacts, so a comment asserting two verdicts would be true of one fixture only.
    # tests/fixtures/noop-pad-divergence.md carries one vector per occurrence.
    #
    # `[^&|;]` needs no conversion -- three literal characters, no shorthand class.
    #
    # Adjacent f-string literals, never `+` across a line break: mixing implicit concatenation
    # with `+` makes the grouping depend on where the line happens to wrap.
    #
    # The `re.I` below is a SEPARATE and still-open divergence at this same site -- Python folds
    # U+017F onto `s`, so `sleep` spelled with a long s matches here and not in the oracle.
    # Measured, NOT fixed here: the `\s` conversion above is complete and mutation-proven, and
    # the fold is what still leaves this site short of oracle-equivalent.
    rf"^(?:(?:/(?:usr/)?bin/)?(?:true|echo|printf|pwd|sleep)(?:{JS_WS_CLASS}+[^&|;]*)?"
    rf"|:|command{JS_WS_CLASS}+true|exit{JS_WS_CLASS}+0)\Z",
    re.I,
)

# The three operators have THREE DIFFERENT status rules, and collapsing any two of them is how
# the previous versions leaked:
#   `;`   only the LAST status survives  -> `false; true` exits 0
#   `||`  ANY always-true link forces 0  -> `true || pytest` AND `pytest || true`
#   `&&`  every link must hold           -> `echo ok && pytest -q` is honest
# `||` and `;` are REFUSED rather than parsed. Both exist to decouple a chain's exit status
# from whether its work succeeded, and an acceptance has no honest need for either. Refusing
# them deletes the entire always-green class by construction, instead of by out-parsing
# whoever writes the next one. `&&` stays legal because it cannot hide a failure.
# USER decision, 2026-09-06.
CHAIN_OPERATORS = re.compile(r"\|\||;")
# A lone `&` backgrounds the command before it and discards its status, so `pytest -q & true`
# is as always-green as `pytest -q || true` -- measured: `false & true` re-ran and PASSED.
# The lookarounds keep the honest `&` forms legal: `&&`, and the redirections `2>&1`, `>&2`,
# `&>f`, `|&`. Port of BACKGROUND_OPERATOR in ledger-check.mjs.
BACKGROUND_OPERATOR = re.compile(r"(?<![&<>|])&(?![&>])")


def mask_quoted(s):
    """Blank out quoted regions, length-preservingly, keeping the delimiters.

    Operators only count OUTSIDE quotes: `python3 -c "import sys; sys.exit(0)"` is an honest
    command whose `;` is an ARGUMENT. A single left-to-right scan, because two independent
    regex passes cannot track quote state -- the two-pass version matched an apostrophe INSIDE
    double quotes against a later single quote and spliced away the `&&` between them, so an
    honest command was flagged a no-op. Masking must never invent or destroy an operator.

    An unterminated quote masks to end-of-string, which errs toward refusal -- readable, and a
    human can rewrite it. KNOWN CEILING: a backslash-escaped quote (`echo "a\\"b; c"`) reads as
    closing the string, so the `;` after it looks like a chain and the row is refused.
    """
    out = []
    quote = None
    for c in s:
        if quote:
            if c == quote:
                quote = None
                out.append(c)
            else:
                out.append("x")
        elif c in ("'", '"'):
            quote = c
            out.append(c)
        else:
            out.append(c)
    return "".join(out)


def wraps_whole(s, open_c, close_c):
    """True when the leading bracket closes only at the very end -- i.e. the pair really does
    enclose the whole string, rather than being the first of several groups."""
    depth = 0
    for i, ch in enumerate(s):
        if ch == open_c:
            depth += 1
        elif ch == close_c:
            depth -= 1
            if depth == 0:
                return i == len(s) - 1
    return False


def peel_wrapping(s):
    """`( true )` and `{ true }` wrap the same command. The balance check is load-bearing:
    an anchored `^\\(...\\)$` mangles `(echo a) && (echo b)` into `echo a) && (echo b`.
    Shared between the whole-string call in is_noop_acceptance and the per-fragment call
    after its `&&` split -- see is_noop_acceptance for why skipping the fragment call was
    a live bug."""
    for _ in range(4):
        before = s
        for open_c, close_c in (("(", ")"), ("{", "}")):
            if s.startswith(open_c) and s.endswith(close_c) and wraps_whole(s, open_c, close_c):
                s = s[1:-1].strip(JS_TRIM)
        if s == before:
            break
    return s


def is_noop_acceptance(raw):
    """With `||` and `;` refused upstream, the only remaining shape is an `&&` chain, and it is
    always-green exactly when EVERY link is."""
    s = peel_wrapping(str(raw).strip(JS_TRIM))
    if not s:
        return False
    # Judged on the MASKED text: a quoted `&&` is an argument, not a link. Each fragment is
    # peeled AGAIN after the split -- `true && (echo ok)` is exactly as always-green as
    # `true && echo ok`, and ALWAYS_TRUE has no alternative that matches a `(...)`-wrapped
    # fragment directly. Without this second peel the parenthesized form made this function
    # return False (not a no-op), fell through to real execution, and really returned 0 --
    # ported unchanged from ledger-check.mjs's isNoopAcceptance, fixed the same turn.
    parts = [peel_wrapping(p.strip(JS_TRIM)) for p in mask_quoted(s).split("&&")]
    return all(ALWAYS_TRUE.match(p) for p in parts if p)


reran = []
repro_failed = []
unreproducible = []
unbacked = []
rerun_skipped = bool(os.environ.get("AGENTS_DISCIPLINE_SKIP_RERUN"))
# One budget for the whole re-run, not one per row: a 40-row ledger could otherwise occupy this
# process for `rows x 600s` with nothing watching the total. An EMPTY string is treated as
# unset, matching the sibling SKIP_RERUN -- two env vars in one file with opposite
# empty-string semantics is a trap. The validation only runs when a re-run will actually
# happen: a structure-only check has no budget to misconfigure.
def _js_number(s):
    """JavaScript `Number(s)`, because the oracle's accept/reject set is the contract.

    Measured divergence against a bare `float()`: `0x10` is 16 to Number and a ValueError to
    float (the oracle RAN with a 16 ms budget, the port refused with exit 2), and `1_000` is
    NaN to Number and 1000.0 to float (the oracle refused, the port RAN). Neither value is
    sane in a milliseconds variable — the point is that the two runtimes must disagree with
    the operator identically, or the same configuration means two different things.
    """
    # `_`: JS numeric separators are a LITERAL feature; Number("1_000") is NaN.
    # `isascii()`: Python's float() accepts non-ASCII decimal digits and Number() does not.
    # Measured — `１２３` (fullwidth) and `١٢٣` (Arabic-Indic) are both 123.0 to float and NaN
    # to Number, so a budget written in them would run in the port and hard-fail in the
    # oracle. Same "one variable, two meanings" class as the `1_000` bug this replaced.
    if "_" in s or not s.isascii():
        return float("nan")
    try:
        for prefix, base in (("0x", 16), ("0o", 8), ("0b", 2)):
            if s[:2].lower() == prefix:
                return float(int(s[2:], base))
        return float(s)
    except ValueError:
        return float("nan")


_budget_raw = (os.environ.get("AGENTS_DISCIPLINE_RERUN_BUDGET_MS") or "").strip(JS_TRIM)
rerun_budget_ms = 600000.0 if _budget_raw == "" else _js_number(_budget_raw)
# `x != x` is the NaN test; `in (inf, -inf)` the infinity one -- together, Number.isFinite.
if not rerun_skipped and not (
    rerun_budget_ms == rerun_budget_ms
    and rerun_budget_ms not in (float("inf"), float("-inf"))
    and rerun_budget_ms >= 1
):
    # json.dumps, not an f-string in quotes: the oracle uses JSON.stringify, so a value
    # containing a quote or a backslash is escaped rather than printed raw into a message that
    # then reads as if the value ended early.
    fail(2, "agents-discipline: AGENTS_DISCIPLINE_RERUN_BUDGET_MS must be a positive number of "
            f"milliseconds, got {json.dumps(_budget_raw)}")

rerun_deadline = time.monotonic() * 1000 + rerun_budget_ms
if not rerun_skipped:
    for r in (x for x in rows if x["status"] == "verified"):
        # The no-op scan runs over EVERY code span, BEFORE extraction, because
        # acceptance_command requires an argument -- so a bare `true` was not recognised as a
        # command at all and fell through to `unreproducible`, which does not fail. That is
        # the cheapest cheat in the file: one word, and the row passes. Scan first, extract second.
        spans = [s[1:-1].strip(JS_TRIM) for s in CODE_SPAN.findall(r["acceptance"])]
        # Truthiness, not `is not None`: the oracle's `find` + `if (chained)` skips an
        # empty-string match. Both predicates reject "" today, so this only matters to whoever
        # edits them next -- which is exactly when a silent semantic difference costs an hour.
        chained = next((s for s in spans if CHAIN_OPERATORS.search(mask_quoted(s))), None)
        if chained:
            repro_failed.append({
                "unit": r["unit"], "cmd": chained,
                "code": "acceptance uses `||` or `;` — those pass whatever the code does; "
                        "chain with `&&` or put the steps in a script",
            })
            continue
        backgrounded = next((s for s in spans if BACKGROUND_OPERATOR.search(mask_quoted(s))), None)
        if backgrounded:
            repro_failed.append({
                "unit": r["unit"], "cmd": backgrounded,
                "code": "acceptance backgrounds a command with `&` — its status is discarded; "
                        "drop the `&` or put the steps in a script",
            })
            continue
        noop = next((s for s in spans if is_noop_acceptance(s)), None)
        if noop:
            repro_failed.append({
                "unit": r["unit"], "cmd": noop,
                "code": "no-op acceptance — exits 0 by construction, tests nothing",
            })
            continue
        cmd = acceptance_command(r["acceptance"])
        if not cmd:
            # No runnable acceptance is an honest limit — but only when the row's own evidence
            # still points at something that EXISTS. Otherwise "unreproducible" becomes the
            # hole every fabricated row escapes through. Disk-backed prose is the floor.
            if not existing_artifacts_in(evidence_block_for(r["unit"]), bases):
                unbacked.append(r)
            else:
                unreproducible.append(r)
            continue
        # A row arriving after the shared budget is gone FAILS -- it is not silently skipped,
        # which would turn an exhausted budget into a free pass for every row after it.
        remaining = rerun_deadline - time.monotonic() * 1000
        if remaining <= 0:
            repro_failed.append({
                "unit": r["unit"], "cmd": cmd,
                "code": "re-run budget exhausted before this row ran — nothing was verified here",
            })
            continue
        code = run_acceptance(cmd, run_cwd, remaining)
        (reran if code == 0 else repro_failed).append({"unit": r["unit"], "cmd": cmd, "code": code})

print(f"agents-discipline: {path}")
print(f"  units:       {len(rows)}")
print(f"  verified:    {counts['verified']}")
print(f"  done:        {counts['done']}")
print(f"  pending:     {counts['pending']}")
if counts["abandoned"]:
    print(f"  abandoned:   {counts['abandoned']}")
if counts["other"]:
    print(f"  other:       {counts['other']}")
if malformed:
    print(f"  malformed:   {len(malformed)}")
print(f"  evidence:    {'present' if evidence_ok else 'MISSING'}")
if artifact_paths:
    print(f"  artifacts:   {len(artifact_paths)} cited, {'all present' if artifacts_ok else 'PROBLEMS'}")
elif any(r["status"] == "verified" for r in rows):
    # NOT a failure. Evidence that is a command plus its output, with no report file, is honest
    # evidence. But say out loud what the gate could NOT do here, and say WHICH shape was
    # missing: "none cited" reads as "you cited nothing" even when the ledger cited plenty --
    # as commands. The ask is the artifact you PRODUCED.
    print("  artifacts:   none cited — no backticked bare path found (a citation must be a path,"
          " not a command); evidence is uncorroborated prose (shape checked, truth not)")
for label, lst in (("missing", missing_artifacts), ("empty", empty_artifacts),
                   ("older than the ledger", stale_artifacts)):
    if not lst:
        continue
    print(f"  {label} artifacts:")
    for p in lst:
        print(f"    - {p}")

if rerun_skipped:
    # Announced, never silent. Any real ledger that sets it is declaring, in its own output,
    # that nothing was reproduced.
    print("  re-ran:      SKIPPED via AGENTS_DISCIPLINE_SKIP_RERUN — no acceptance was executed this run")
if reran:
    print(f"  re-ran:      {len(reran)} acceptance command(s), all passed")
    for x in reran:
        print(f"    - #{x['unit']} $ {x['cmd']} -> exit 0")
if repro_failed:
    print("  ACCEPTANCE DID NOT REPRODUCE:")
    for x in repro_failed:
        detail = f"exit {x['code']}" if isinstance(x["code"], int) else x["code"]
        print(f"    - #{x['unit']} $ {x['cmd']} -> {detail}")
if unbacked:
    print("  UNBACKED verified rows — no runnable acceptance AND no artifact of their own on disk:")
    for r in unbacked:
        print(f"    - #{r['unit']} {r['name']}")
if unreproducible:
    print(f"  unreproducible: {len(unreproducible)} verified row(s) have no runnable acceptance"
          " — those rest on the coordinator's word alone")
    for r in unreproducible:
        print(f"    - #{r['unit']} {r['name']}")
if unverified:
    print("  unverified rows:")
    for r in unverified:
        print(f"    - #{r['unit']} {r['name']} [{r['status']}]")
if abandoned:
    # The reason lives in the row's Evidence block, deliberately NOT copied here: it is free-form
    # text of unbounded length, and the gate half makes the same choice.
    #
    # The row IS now checked for having one, and the wording is the careful part. The predicate is
    # an EMPTY attributed block, which means "no line-initial `**Unit N —**` block was attributed
    # to this row" -- NOT "no reason was written". Those come apart in shapes a careful author
    # actually uses: one pooled paragraph covering three units blocked on the same cause, a
    # `#1`-style header, an indented header inside a list. In every one of those the reason exists
    # and this check cannot see it, so the line says what was MEASURED. Claiming "NO REASON GIVEN"
    # would put an unsupportable accusation about a correct author into the ledger's own output.
    print(f"  HANDOFF REQUIRED: {len(abandoned)} abandoned unit(s) — terminal and unsuccessful, not completion:")
    for r in abandoned:
        # See the oracle's comment: a header-only block is NON-EMPTY (the header line is part of
        # the block it opens), so emptiness alone was defeated by typing `**Unit 1 —**` and
        # nothing else. `[ \t]` rather than `\s` keeps this identical to the JS side, whose `\s`
        # includes U+FEFF while Python's does not.
        _reason = re.sub(
            r"^\*\*unit[ \t]+[0-9]+(?:\.[0-9]+)*[ \t]*[-—–:]*[ \t]*\*\*", "", evidence_block_for(r["unit"]), 1, re.I
        ).strip(JS_TRIM)
        _why = f" — no reason found in a **Unit {r['unit']}** evidence block" if _reason == "" else ""
        print(f"    - #{r['unit']} {r['name']}{_why}")
if malformed:
    print("  malformed rows:")
    for m in malformed:
        # Say WHY. A row printed back verbatim leaves the author counting pipes by eye, which
        # is exactly the mistake that produced the malformed row.
        print(f"    - line {m['line']}: {m['why']}")
        print(f"        {' | '.join(m['cells'])}")

complete = (
    all(r["status"] == "verified" for r in rows)
    and evidence_ok
    and artifacts_ok
    and not repro_failed
    and not unbacked
    and not malformed
)

# ---------------------------------------------------------------------------
# RECEIPT. The checker signs the ledger it just read, in the ledger itself.
#
# This is the answer to the last cheat that needed no skill at all: simply never running the
# checker. The ABSENCE of a receipt is now a visible fact about the artifact, readable by
# anyone, with no access to the agent's transcript.
#
# The hash is over the ledger with any prior receipt stripped, so it binds the receipt to the
# CONTENT that was checked. That closes the check-then-edit move: pass a clean ledger, then
# quietly flip a row to `verified`, and the stored hash no longer matches what is on disk.
#
# The receipt DELIBERATELY CARRIES NO VERDICT. It used to read PASS/FAIL, and that word was the
# last forgery left in the design: tamper the file afterwards and hand it to someone who reads
# the stamp instead of re-running, and they see a true statement about a document that no
# longer exists. No claim can be misread if no claim is made.
# `.rstrip(JS_TRIM)`, NOT a bare `.rstrip()`. This mirrors `ledger-check.mjs:691`'s `.trimEnd()`,
# and the two disagree on exactly the six code points this port has been audited for all along:
# `trimEnd()` removes U+FEFF and keeps U+001C-U+001F/U+0085; bare `.rstrip()` does the reverse.
# (JS defines regex `\s` and `trimEnd()` over the SAME set -- WhiteSpace + LineTerminator -- so the
# `\s`-derived JS_TRIM is the exact argument, not an approximation.)
#
# This was the last bare strip in the file -- verified by parsing out every `.strip(`/`.rstrip(`/
# `.lstrip(` call in this module (comments excluded) and checking each one's argument: ZERO are
# bare. No count is given on purpose. The first version of this line said "all 17", counted by
# grep -- which counts LINES, not calls, and included three comment lines; the real figure is 16.
# The claim that carries weight is "no bare call remains", and it needs no numerator.
# It was also the one that mattered most, because
# `body_for_hash` is NOT only hashed -- `fh.write(body_for_hash + stamp)` below writes it BACK to
# the user's ledger (cited by NAME, not line number: the first version of this comment said
# "line 813", which this very comment block then pushed to 831). So the bare
# form did not merely compute a different digest: the two runtimes REWROTE the document
# differently, python deleting a trailing U+001C that node preserves and preserving a trailing
# U+FEFF that node deletes. A step the user runs to VERIFY a file was quietly editing it, and
# editing it differently depending on which runtime they had.
#
# The visible symptom was the receipt: sign under one runtime, re-check under the other, and the
# next run printed `receipt: STALE -- ledger content changed since it was last checked` on a file
# NO HUMAN had touched. The precise wording matters: the file HAD changed, by this very checker,
# so "a file nobody changed" is false and "tampering" would be an accusation the stamp explicitly
# declines to make. The message is factually accurate and misattributes by OMISSION -- it names no
# agent, and the only agent the reader knows about is themselves.
# Measured in both directions, with an unpadded control that stayed clean.
# That line is only a `print` and never reaches the exit code, so the stale stamp was the mild
# half; the divergent rewrite was the real defect.
body_for_hash = RECEIPT_RE.sub("\n", text).rstrip(JS_TRIM) + "\n"
digest = hashlib.sha256(body_for_hash.encode("utf-8")).hexdigest()[:16]

prior = PRIOR_RECEIPT.search(text)
if prior and prior.group(2) != digest:
    print(f"  receipt:     STALE — ledger content changed since it was last checked ({prior.group(1)})")
elif prior:
    print(f"  receipt:     binds this exact content, last checked {prior.group(1)}")

# The re-run can hold this process for the whole budget, and the receipt write below would
# otherwise replace the file with the bytes read at START -- a lost update erasing any row or
# evidence the coordinator edited in the meantime. Re-read BEFORE the verdict is printed (not
# just before the write): a `complete`/`INCOMPLETE` line computed from `rows` parsed out of the
# START bytes is a claim about content that may no longer be on disk. Skip the check when the
# rerun itself was skipped -- that path already signs and verifies nothing, so there is nothing
# for a mid-run edit to invalidate. Port of the same re-read guard in ledger-check.mjs.
#
# A ledger deleted, replaced with something unreadable, or made unreadable mid-run makes
# read_stable_regular_file RAISE OSError rather than return unequal bytes -- an uncaught raise
# here would crash with a traceback and no verdict line at all. The bytes on disk are unknown,
# not equal, which is exactly the "changed" case: treat the raise the same as a content mismatch
# so the run still prints VOID, signs nothing, and exits 1.
ledger_changed = False
if not rerun_skipped:
    try:
        ledger_changed = read_stable_regular_file(path, label="ledger") != text
    except OSError:
        ledger_changed = True

# Three-way, not two. An abandoned ledger is not "INCOMPLETE" -- that word promises the work is
# still coming. It is terminal, and the exit code is unchanged (1 either way); only the claim
# changes, which was the whole defect. A changed ledger outranks both: neither `complete` nor
# `abandoned` describes bytes that are no longer the ones on disk, so the verdict is VOID.
if ledger_changed:
    print("  -> verdict VOID: the ledger changed while it was being checked; re-run the checker.")
elif complete:
    print("  -> ledger complete: every unit verified.")
# `and not unverified` is load-bearing: TERMINAL is a claim about the WHOLE ledger, and one
# abandoned row among four pending ones does not make the ledger terminal. Without it this branch
# outranks every other incomplete reason and prints TERMINAL over work in flight -- the same
# over-claim as the defect this change fixes, with the sign flipped. Both facts still reach the
# reader on separate lines (the HANDOFF REQUIRED section above is unconditional), which is
# gate_check's shape: it prints HANDOFF REQUIRED and UNMET independently, never one instead of
# the other.
elif abandoned and not unverified:
    print("  -> ledger TERMINAL: HANDOFF REQUIRED — abandoned unit(s) will not be finished.")
else:
    print("  -> ledger INCOMPLETE.")

# A run that SKIPPED the re-run did not verify anything, so it must not sign anything. Signing
# it would mint exactly the artifact this receipt exists to make unforgeable: a PASS stamp on a
# ledger nobody executed. Same for a ledger that changed mid-run: the digest below is over the
# START bytes, and signing it would mint a receipt for content nobody's re-read just confirmed
# is still on disk.
if not rerun_skipped and not ledger_changed:
    # PERMISSIONS. write_atomic (lib/gates.py) creates its temp file 0o600 and renames it over
    # the target -- correct for the coordination state it was built for, but a receipt write
    # going through it would silently reset every ledger's mode to owner-only on every run, and
    # would now succeed on a read-only ledger where the truncating write this replaced used to
    # fail and get swallowed by the same except. lstat + a writability probe BEFORE writing
    # reproduces that old silent-skip for a ledger the user cannot write; a ledger the user CAN
    # write gets its original mode bits restored after the atomic rename, so write_atomic's
    # internal 0o600 never leaks past this one caller. This guard belongs here, not inside
    # write_atomic itself, because dispatch state deliberately WANTS the 0o600 reset.
    target = os.path.abspath(path)
    original_mode = None
    try:
        original_mode = statmod.S_IMODE(os.lstat(target).st_mode)
        if not os.access(target, os.W_OK):
            original_mode = None
    except OSError:
        original_mode = None  # unreadable -- treated as "cannot write" below
    if original_mode is not None:
        try:
            now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            stamp = (
                f"<!-- agents-discipline-check: {now} sha256:{digest} -->\n"
                "<!-- agents-discipline-check: this is a CONTENT BINDING, not a verdict. It records "
                "which bytes were checked, never whether they passed. Re-run ledger-check.mjs on "
                "this file for a verdict. -->"
            )
            # Atomic write (write-to-temp + fsync + rename), not a truncating open(..., "w"): a
            # crash or concurrent reader between truncate and write must never observe a
            # half-written receipt.
            write_atomic(target, body_for_hash + stamp + "\n")
            # win32's chmod only toggles the read-only attribute and cannot express POSIX mode
            # bits (group/other/setuid), so restoring `original_mode` there would be a no-op at
            # best and a misleading one at worst -- skip it rather than pretend to restore
            # something it can't. Mirrors os.chmod's own documented win32 limitation.
            if sys.platform != "win32":
                os.chmod(target, original_mode)
        except OSError:
            # A read-only ledger (already excluded above), or any other write failure past the
            # re-read (disk full, a symlink swapped in), is not a verification failure -- say
            # nothing and keep the verdict already printed.
            pass

sys.exit(0 if (not ledger_changed and complete) else 1)
