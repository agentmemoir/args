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

_SHAPES = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|A[KS]IA[0-9A-Z]{16}"
    r"|(?<![A-Za-z0-9])sk-(?:[A-Za-z0-9]{20,}|[a-z]{2,10}-[A-Za-z0-9_-]{20,})"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|(?:xox[a-z]|xapp)-[A-Za-z0-9-]{10,}"
    r"|AIza[A-Za-z0-9_-]{35}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|(?<![A-Za-z0-9])(?:hf_[A-Za-z0-9]{30,}|[rs]k_live_[A-Za-z0-9]{10,})"
    r"|dckr_pat_[A-Za-z0-9_-]{20,}"
    # A JSON web token, with any number of its parts.
    r"|(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{10,}(?:\.[A-Za-z0-9_-]+)*"
    r"|(?i:\bauthorization[\"']?\s{0,8}[:=]\s{0,8}[\"']?"
    r"(?:basic|bearer|digest|token)\s{1,8}[^\s\"']{8,})"
    r"|(?i:\bbearer\s{1,8}[A-Za-z0-9._~+/-]{20,}={0,2})"
    # The whole key block when its end marker is there, else the header alone.
    r"|-----BEGIN [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----"
    r"(?:(?:(?!-----)[\s\S])*-----END [A-Z ]{0,40}PRIVATE KEY(?: BLOCK)?-----)?"
)

# A long run of token characters is judged by how it is built. Random text changes
# between upper case, lower case and digits at most places and holds few lower-case
# words; a path or a code name does the opposite. A hexadecimal id is left out of the
# judgement, because a git object id or a UUID is public text of the same shape.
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


def _without_userinfo(match: re.Match[str]) -> str:
    rest = match[0]
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    at = authority.rfind("@")
    if at < 0 and not _HOST.fullmatch(authority):
        # A password can hold one of the characters that end the authority.
        at = rest.rfind("@")
        if _HOST_AND_PORT.fullmatch(authority) and rest[at - 1] == "/":
            return rest  # http://registry:4873/@scope/name
    if at < 1 or rest[:at] == "git":
        return rest
    return REDACTION + rest[at:]


def redact_userinfo(text: str) -> str:
    """Replace the user name, password or token that a URL in the text carries."""
    return _URL_REST.sub(_without_userinfo, text)


def _without_mixed_run(match: re.Match[str]) -> str:
    run = _HEX_ID.sub("", match[0].rstrip("="))
    if len(run) < _MIN_RUN or not all(
        re.search(k, run) for k in ("[A-Z]", "[a-z]", "[0-9]")
    ):
        return match[0]
    signs = _SEPARATORS.sub("", run)
    changes = len(_ONE_KIND.findall(signs)) - 1
    in_words = sum(map(len, _WORD.findall(run)))
    if changes < _MIN_CHANGES * len(signs) or in_words > _MAX_IN_WORDS * len(signs):
        return match[0]
    return REDACTION


def redact_secrets(text: str) -> str:
    """Replace URL userinfo, each known token shape, and each long random-looking run.

    It never refuses text and cannot fail, so a caller can always send the result. The
    result does not change when it is redacted again.
    """
    return _RUN.sub(_without_mixed_run, _SHAPES.sub(REDACTION, redact_userinfo(text)))


if __name__ == "__main__":
    # A byte that is not UTF-8 is replaced, so it never costs the whole notice.
    notice = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    sys.stdout.buffer.write(redact_secrets(notice).encode())
