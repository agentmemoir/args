# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The one redaction rule for text that leaves this machine or reaches a log.

Each pattern runs in time that grows with the length of the text, because the text
can be one very long line that another program printed. Run as a program, the module
filters standard input to standard output for the shell driver.
"""

import re
import sys

REDACTION = "[redacted]"

# The part of a URL that follows ``://``, up to the next space or the next URL.
_URL_REST = re.compile(r"(?<=://)(?:(?!://)\S)+")
_HOST = re.compile(
    r"[\w.-]*|\[[0-9A-Fa-f:.]*\](?::\d+)?"
    # A dotted name, an IP address or localhost before digits is a host and its port.
    r"|(?:localhost|[\w-]+(?:\.[\w-]+)+):\d{1,5}"
)
_HOST_AND_PORT = re.compile(r"[\w.-]+:\d+")

# A token starts here: no letter or digit stands before it, except as the end of an
# escape: a backslash and one character, a JSON code point, or ``%`` and two digits.
_START = (
    r"(?:(?<![A-Za-z0-9])|(?<=\\[A-Za-z0-9])|(?<=\\[uU][0-9A-Fa-f]{4})"
    r"|(?<=%[0-9A-Fa-f]{2}))"
)
# What follows reads as random: among its first letters and digits, a digit stands
# between letters, letters stand between digits, or two upper-case letters stand at
# most one place apart. A word, a number and a camel-case name have none of these.
_MIXED = (
    r"(?=[A-Za-z0-9]{0,17}(?:[A-Za-z][0-9]{1,9}[A-Za-z]"
    r"|[0-9][A-Za-z]{1,9}[0-9]|[A-Z][a-z]?[A-Z]))"
)
# The same for a value in several parts: one of its first parts, ten or more long.
_MIXED_PART = (
    r"(?=[A-Za-z0-9_-]{0,80}?(?<![A-Za-z0-9])(?=[A-Za-z0-9]{10})" + _MIXED + ")"
)
# The shapes whose marker can also be the end of a name, as in ``task-``: the marker,
# the value, and how a value that reads as random is told.
# A JSON web token, with any number of its parts.
_WEB_TOKEN = (r"eyJ", r"[A-Za-z0-9_-]{10,}(?:\.[A-Za-z0-9_-]+)*", _MIXED)
_AFTER_A_NAME = (
    (r"sk-", r"[A-Za-z0-9]{20,}", _MIXED),
    (r"sk-[a-z]{2,10}-", r"[A-Za-z0-9_-]{20,}", _MIXED_PART),
    (r"hf_", r"[A-Za-z0-9]{30,}", _MIXED),
    (r"[rs]k_live_", r"[A-Za-z0-9]{10,}", _MIXED),
    _WEB_TOKEN,
    (
        r"(?i:authorization[\"']?\s{0,8}[:=]\s{0,8}[\"']?"
        r"(?:basic|bearer|digest|token)\s{1,8})",
        r"[^\s\"']{8,}",
        _MIXED,
    ),
    (r"(?i:bearer\s{1,8})", r"[A-Za-z0-9._~+/-]{20,}={0,2}", _MIXED),
)

_SHAPES = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|A[KS]IA[0-9A-Z]{16}"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|(?:xox[a-z]|xapp)-[A-Za-z0-9-]{10,}"
    r"|AIza[A-Za-z0-9_-]{35}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|dckr_pat_[A-Za-z0-9_-]{20,}"
    rf"|{_START}(?:" + "|".join(m + value for m, value, _ in _AFTER_A_NAME) + ")"
    # The whole key block when its end marker is there, else the header alone.
    r"|-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----"
    r"(?:(?:(?!-----)[\s\S])*-----END [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----)?"
)
# Read after every other rule, so it only adds to what they replace. A value that
# reads as random is a token whatever stands before its marker. The path of a chat
# webhook address is its secret.
_MORE_SHAPES = re.compile(
    "|".join(
        m + mixed + value for m, value, mixed in _AFTER_A_NAME if m != _WEB_TOKEN[0]
    )
    + r"|hooks\.slack\.com/(?:services|triggers|workflows)/[A-Za-z0-9/_-]{8,}"
    r"|discord(?:app)?\.com/api/(?:v[0-9]+/)?webhooks/[0-9]+/[A-Za-z0-9_-]{8,}"
)
# Inside a word a web token has a second part, and a name such as ``apiKeyJSONSchema``
# has none. The dot can also stand before a part that an earlier rule replaced.
_INNER_WEB_TOKEN = re.compile(
    _WEB_TOKEN[0] + _WEB_TOKEN[2] + _WEB_TOKEN[1] + r"(?:\.(?=\[))?"
)

# A long run of token characters is judged by how it is built. Random text changes
# between upper case, lower case and digits at most places and holds few lower-case
# words; a path or a code name does the opposite. An unbroken run with a digit and a
# letter past ``f`` is random too, unless it is a camel-case name, which is mostly
# words. A hexadecimal id is left out of the judgement, because a git object id or a
# UUID is public text of the same shape.
_RUN = re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}")
_HEX_ID = re.compile(
    r"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}|[0-9A-Fa-f]{12,}"
)
_SEPARATORS = re.compile(r"[+/_-]+")
_ONE_KIND = re.compile(r"[A-Z]+|[a-z]+|[0-9]+")
_WORD = re.compile(r"[a-z]{4,}")
_MIN_RUN = 32
_MIN_CHANGES = 0.34
_MAX_IN_WORDS = 0.3
_MIN_IN_NAME = 0.5


def _without_userinfo(match: re.Match[str]) -> str:
    rest = match[0]
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    at = authority.rfind("@")
    if at < 0 and not _HOST.fullmatch(authority):
        # A password can hold one of the characters that end the authority.
        at = rest.rfind("@")
        if _HOST_AND_PORT.fullmatch(authority) and rest[at - 1] == "/":
            return rest  # http://registry:4873/@scope/name
    elif at > 0 and rest[:at] != "git":
        # It can also hold "@" before one of them, so a later "@" ends it.
        at = rest.rfind("@")
    if at < 1 or rest[:at] == "git":
        return rest
    return REDACTION + rest[at:]


def redact_userinfo(text: str) -> str:
    """Replace the user name, password or token that a URL in the text carries.

    A password can hold ``@``, so when the part before the first ``/``, ``?`` or ``#``
    holds one, everything up to the last ``@`` of the URL goes with it.
    """
    return _URL_REST.sub(_without_userinfo, text)


def _in_words(run: str) -> int:
    return sum(map(len, _WORD.findall(run)))


def _is_random(unbroken: str) -> bool:
    if len(unbroken) < _MIN_RUN or not re.search("[0-9]", unbroken):
        return False
    if re.search("[A-Z]", unbroken) and re.search("[a-z]", unbroken):
        return _in_words(unbroken) < _MIN_IN_NAME * len(unbroken)
    return re.search("[G-Zg-z]", unbroken) is not None


def _without_random_run(match: re.Match[str]) -> str:
    run = _HEX_ID.sub("", match[0].rstrip("="))
    if any(map(_is_random, _SEPARATORS.split(run))):
        return REDACTION
    if len(run) < _MIN_RUN or not all(
        re.search(k, run) for k in ("[A-Z]", "[a-z]", "[0-9]")
    ):
        return match[0]
    signs = _SEPARATORS.sub("", run)
    changes = len(_ONE_KIND.findall(signs)) - 1
    in_words = _in_words(run)
    if changes < _MIN_CHANGES * len(signs) or in_words > _MAX_IN_WORDS * len(signs):
        return match[0]
    return REDACTION


def redact_secrets(text: str) -> str:
    """Replace URL userinfo, each known token shape, and each long random-looking run.

    It never refuses text and cannot fail, so a caller can always send the result. The
    result does not change when it is redacted again.
    """
    text = _RUN.sub(_without_random_run, _SHAPES.sub(REDACTION, redact_userinfo(text)))
    text = _INNER_WEB_TOKEN.sub(
        lambda found: REDACTION if "." in found[0] else found[0], text
    )
    # What stands beside a token that the last rule takes away is judged again.
    return _RUN.sub(_without_random_run, _MORE_SHAPES.sub(REDACTION, text))


if __name__ == "__main__":
    # A byte that is not UTF-8 is replaced, so it never costs the whole notice.
    notice = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    sys.stdout.buffer.write(redact_secrets(notice).encode())
