# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""The one read of an issue's comments: REST rows, page by page, within two limits.

Only the REST rows say whether an author is a bot, so no other read may feed the
trust check. A long thread is not read whole: the first page and the newest pages
are, and the count of the rest is told.
"""

from collections.abc import Callable
from typing import Any, NamedTuple

from argus.issues.parse import mapping, objects
from argus.issues.transport import IssuesUnavailable

PAGE_ROWS = 100
MAX_PAGES = 10
# One page can pass this alone, so the read stops after the page that reaches it.
MAX_BYTES = 8 * 1024 * 1024
# The most pages that the search for the newest one asks for.
MAX_LOOKS = 30


class CommentRead(NamedTuple):
    """The comments that were read, oldest first, and how many were not."""

    rows: list[dict[str, Any]]
    unread: int

    def holds(self, matches: Callable[[str], bool]) -> bool:
        """Whether a comment that was read matches.

        A comment that was not read never stops a post, so a long thread cannot hold
        the queue. The newest page is always read, so a comment that was just posted
        is found here.
        """
        return any(matches(comment["body"]) for comment in self.rows)


def _slim(comment: dict[str, Any]) -> dict[str, Any]:
    user = comment.get("user")
    user = mapping({} if user is None else user, "comment author")
    if not isinstance(comment.get("id"), int) or not isinstance(
        comment.get("body"), str
    ):
        raise IssuesUnavailable("invalid_response", "comment id or body")
    return {
        "id": comment["id"],
        "body": comment["body"],
        "author": {"login": user.get("login"), "type": user.get("type")},
        "authorAssociation": comment.get("author_association"),
        "createdAt": comment.get("created_at"),
    }


def read_comments(call: Callable[[list[str]], Any], issue: str) -> CommentRead:
    """Read the comments of ``issue``, a REST path. A failed page raises."""
    pages: dict[int, list[dict[str, Any]]] = {}

    def page(number: int) -> list[dict[str, Any]]:
        if number not in pages:
            path = f"{issue}/comments?per_page={PAGE_ROWS}&page={number}"
            rows = objects(call(["api", path]), "comment page")
            pages[number] = [_slim(row) for row in rows]
        return pages[number]

    if len(page(1)) < PAGE_ROWS:
        return CommentRead(page(1), 0)
    count = mapping(call(["api", issue]), "issue").get("comments")
    if not isinstance(count, int) or isinstance(count, bool):
        raise IssuesUnavailable("invalid_response", "comments count")
    newest = _newest_page(lambda number: len(page(number)), count)
    kept = [page(1)]
    number = newest
    while number > 1 and len(kept) < MAX_PAGES:
        if number < newest and sum(map(_size, kept)) >= MAX_BYTES:
            break
        kept.insert(1, page(number))
        number -= 1
    rows = {row["id"]: row for part in kept for row in part}
    total = (newest - 1) * PAGE_ROWS + len(page(newest))
    unread = max(1, total - len(rows)) if number > 1 else 0
    return CommentRead(list(rows.values()), unread)


def _newest_page(length: Callable[[int], int], count: int) -> int:
    """The last page that holds a comment, where page 1 is full.

    The count that GitHub gives can be higher or lower than the rows it lists, so it
    is only the first guess. A full page moves the search forward, in steps that
    double, and an empty page moves it back between the two.
    """
    full, empty, step = 1, 0, 1
    number = max(2, -(-count // PAGE_ROWS))
    for _ in range(MAX_LOOKS):
        rows = length(number)
        if 0 < rows < PAGE_ROWS:
            return number
        if rows:
            full = number
        else:
            empty = number
        if not empty:
            number, step = full + step, step * 2
        elif empty - full == 1:
            return full
        else:
            number = (full + empty) // 2
    raise IssuesUnavailable("invalid_response", "comment pages")


def _size(rows: list[dict[str, Any]]) -> int:
    return sum(len(row["body"].encode("utf-8", "replace")) for row in rows)
