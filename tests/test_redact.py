# Copyright 2026 Agent Memoir (https://agentmemoir.com/)
# SPDX-License-Identifier: Apache-2.0
"""One redaction rule: token shapes go, ids, paths and plain URLs stay.

Every sample is put together at run time, so no token shape is in the file.
"""

import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from argus import conventions
from argus.board.core import _safe_detail
from argus.gitsync.group_body import _group_task_labels  # pyright: ignore[reportPrivateUsage]
from argus.redact import REDACTION, redact_secrets, redact_userinfo

ROOT = Path(__file__).resolve().parents[1]
TOKENS = {
    "github": "gh" + "p_" + "A1b2" * 9,
    "model provider short": "sk-" + "abcd" * 6,
    "model provider": "sk-" + "ant-api03-" + "Ab1_-" * 18 + "AA",
    "model provider project": "sk-" + "proj-" + "Ab1_-" * 20,
    "chat bot": "xoxb" + "-" + "1" * 12 + "-" + "2" * 12 + "-" + "a" * 24,
    "chat app": "xapp" + "-" + "1-A0-" + "2" * 12 + "-" + "a" * 24,
    "json web token": "eyJ" + "hbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0." + "s" * 43,
    "authorization header": "Authorization: " + "Bearer " + "z" * 40,
    "basic header": "authorization: " + "basic " + "dXNlcjpwYXNz",
    "bearer value": "bearer " + "q" * 24,
    "maps key": "AIza" + "B" * 35,
    "package registry": "npm" + "_" + "C" * 36,
    "git host": "glpat" + "-" + "d_-1" * 5,
    "model hub": "hf" + "_" + "abcDEF" * 6,
    "payment key": "sk" + "_live_" + "abcd" * 6,
    "restricted payment key": "rk" + "_live_" + "abcd" * 6,
    "image registry": "dckr" + "_pat_" + "abc-_" * 5,
    "cloud key id": "AKIA" + "Z" * 16,
    "cloud secret key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "EXAMPLEKEY",
    "mixed value": "Zx8Qp2Lm7Rt4Vn9Ks3Wd6Yh1" + "Bf5Gj0Tc8Xa2",
    "lower-case value": "q7w2n9x4" * 4,
    "upper-case value": "Q7W2N9X4" * 5,
    "key block": "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIE\nabc=\n"
    "-----END RSA " + "PRIVATE KEY-----",
    "key header": "-----BEGIN " + "PRIVATE KEY-----",
    "chat webhook": "hooks" + ".slack.com/services/T01234567/B01234567/" + "a" * 24,
    "chat workflow": "hooks" + ".slack.com/triggers/T01234567/123/" + "a" * 24,
    "voice chat webhook": "discord" + ".com/api/webhooks/" + "1" * 18 + "/" + "a" * 68,
    "voice chat webhook with a version": "discord"
    + ".com/api/v10/webhooks/"
    + "1" * 18
    + "/"
    + "a" * 68,
}
MIXED = "Zx8Qp2Lm7Rt4Vn9Ks3Wd6Yh1Bf5Gj0Tc8Xa2"
HEXADECIMAL = "2c3046a94b5c95c1693b3d68a42b44db"
# Each of these has a value that reads as random, so it is replaced inside a word too.
INSIDE = {
    "short": "sk-" + MIXED[:20],
    "longer": "sk-" + MIXED[:31],
    "hexadecimal": "sk-" + HEXADECIMAL,
    "provider": "sk-" + "ant-api03-" + MIXED[:12] + "_" + MIXED[12:] + "-" + MIXED,
    "provider project": "sk-" + "proj-" + MIXED + "_" + MIXED,
    "provider hexadecimal": "sk-" + "or-v1-" + HEXADECIMAL * 2,
    "model hub": "hf" + "_" + MIXED,
    "payment key": "sk" + "_live_" + MIXED[:24],
    "json web token": TOKENS["json web token"],
    "basic header": TOKENS["basic header"],
    "bearer value": "bearer " + MIXED[:24],
}
PLAIN = (
    "2c3046a94b5c95c1693b3d68a42b44db66644978",
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "123e4567-e89b-12d3-a456-426614174000",
    "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2",
    "src/argus/driver/lib-driver-halt-record.sh:246",
    "/srv/builds/Work2/Project/Project/tests/test_issue_no_change_notice.py",
    "tests/test_redact.py::test_each_token_shape_is_replaced",
    "test_the_recorded_count_is_read_as_digits_only",
    "IssueReservationStoreFactoryBuilderV2",
    "HTTP2ServerConnectionPoolManagerV2",
    "123E4567-E89B-12D3-A456-426614174000",
    "v1.4.0-12-g2c3046a94b5c95c1693b3d68a42b44db66644978",
    "release-notes-for-2026-12-23-and-the-next-one-after-it",
    "tests/fixtures/phase-100490-20261223/run2/output-of-step-14.txt",
    "a%20task-abcdefghijklmnopqrstuv",
    "ARGUS_MERGE_CHECK_MAX_ATTEMPTS_PER_TICK_V2",
    "https://github.com/Owner/Repo/commit/2c3046a94b5c95c1693b3d68a42b44db66644978",
    "https://github.com/Owner/Repo/blob/main/docs/A1-guide.md#the-2nd-step",
    "https://example.com/a?email=person@example.com&page=2",
    "https://example.com:8443/@scope/name",
    "https://example.com:8443/a@b",
    "http://registry:4873/@scope/name",
    "http://localhost:3000/users/bob@example.com",
    "http://192.0.2.5:8080/x?u=person@example.com",
    "issue/123-task-abcdefghijklmnopqrstuv",
    "http://[::1]:8080/@scope/name",
    "ssh://git@example.com/owner/repo.git",
    "file:///srv/a@b/c",
    "the bearer of this note, and authorization: none",
    "disk-usage-report-for-2026-12-23-and-the-week-after",
    "task-controller-v1beta1-deployment-config",
    "task-IssueReservationStoreFactoryBuilder",
    "risk-ConfigurationManagerFactoryV2",
    "desk-20261223T101500Z-backup-of-the-board",
    "sshf_configurationserializerfactorybuilder",
    "sshf_ConfigurationSerializerFactoryBuilder",
    "keyJsonSerializerFactoryBuilder",
    "monkeyJumpsOverTheLazyDogAgain",
    "task_live_migrations",
    "risk_live_DashboardController",
    "a standardbearer international-organisation-names",
    "apiKeyJSONSerializerFactory",
    "keyJSONSchemaValidatorFactory",
)


@pytest.mark.parametrize("token", TOKENS.values(), ids=TOKENS.keys())
def test_each_token_shape_is_replaced(token: str) -> None:
    assert redact_secrets(f"before {token} after") == f"before {REDACTION} after"


@pytest.mark.parametrize(
    "before", ["\\n", "\\t", "\\u" + "003d", "\\U" + "0041", "%3D", "%0a", "=", "_"]
)
@pytest.mark.parametrize(
    "name",
    ["model provider short", "model provider", "model hub", "payment key"]
    + ["restricted payment key", "json web token", "bearer value", "basic header"],
)
def test_a_token_after_an_escape_is_replaced(before: str, name: str) -> None:
    assert redact_secrets(f"a{before}{TOKENS[name]}") == f"a{before}{REDACTION}"


@pytest.mark.parametrize(
    "before",
    ["\\x3d", "\\075", "%3D", "%253D", "%25253D", "&#x3D;", "\x1b[31m"]
    + ["a", "Z", "7", "word"],
)
@pytest.mark.parametrize("token", INSIDE.values(), ids=INSIDE.keys())
def test_a_token_inside_a_word_is_replaced(before: str, token: str) -> None:
    # The name before the token can go with it, when both make one long run.
    # A web token can also go in two pieces, one for each rule that reads it.
    redacted = redact_secrets(f"key{before}{token} end")
    redacted = redacted.replace(REDACTION * 2, REDACTION)
    assert redacted.endswith(f"{REDACTION} end")
    assert f"key{before}".startswith(redacted.removesuffix(f"{REDACTION} end"))


@pytest.mark.parametrize("text", PLAIN)
def test_an_id_a_path_a_name_and_a_plain_url_stay(text: str) -> None:
    assert redact_secrets(f"see {text} here") == f"see {text} here"


def test_the_documentation_passes_unchanged() -> None:
    for page in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = page.read_text(encoding="utf-8")
        assert redact_secrets(text) == text, page.name


@pytest.mark.parametrize("redact", [redact_userinfo, redact_secrets, _safe_detail])
@pytest.mark.parametrize(
    "userinfo",
    ["user:pass", "user:pa/ss", "user:p@ss", "user:12/s@s", "user:p?s#s", "token"]
    + ["user:ab@cd/ef", "user:p/w@rd", "user:a@b?c@d#e"],
)
def test_the_whole_userinfo_of_a_url_is_replaced(
    redact: Callable[[str], str], userinfo: str
) -> None:
    text = f"fatal: 'https://{userinfo}@example.com/x.git' and https://example.com/y"
    assert redact(text) == (
        f"fatal: 'https://{REDACTION}@example.com/x.git' and https://example.com/y"
    )


def test_two_urls_in_one_word_are_both_read() -> None:
    word = "a=https://u:p@one.example/x,b=ssh://v:q@two.example/y"
    assert redact_userinfo(word) == (
        f"a=https://{REDACTION}@one.example/x,b=ssh://{REDACTION}@two.example/y"
    )


@pytest.mark.parametrize(
    "unit",
    ["b", "b.+-", "a://", "://u:", "@", "Ab1/", "0a", "eyJ", "sk-ant-", "bearer ", "A "]
    + ["ask-ab-", "ask-ab-abcdefghijkl-", "eyJ0abcdefghijk", "task-a1", "abearer A1 "]
    + ["eyJ0a1"]
    + ["authorization: ", "-----BEGIN " + "PRIVATE KEY-----"],
)
def test_a_megabyte_of_one_repeated_unit_is_read_in_time(unit: str) -> None:
    text = "x://" + unit * (1_000_000 // len(unit))
    started = time.process_time()
    once = redact_secrets(text)
    assert time.process_time() - started < 5
    assert redact_secrets(once) == once


def test_the_module_filters_standard_input_for_the_driver() -> None:
    program = ROOT / "src/argus/redact.py"
    done = subprocess.run(
        [sys.executable, "-P", str(program)],
        input=f"first\n{TOKENS['bearer value']}\n",
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout == f"first\n{REDACTION}\n"


def test_a_byte_that_is_not_utf_8_does_not_lose_the_text() -> None:
    program = ROOT / "src/argus/redact.py"
    done = subprocess.run(
        [sys.executable, "-P", str(program)],
        input=b"issue 7 failed: caf\xc3 " + TOKENS["github"].encode(),
        capture_output=True,
        check=True,
        env={"LC_ALL": "C"},
    )
    text = f"issue 7 failed: caf{chr(0xFFFD)} {REDACTION}"
    assert done.stdout.decode("utf-8") == text


def test_a_group_label_is_scanned_before_its_separators_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    slug = TOKENS["github"]
    (tmp_path / f"phase-100001-{slug}.md").write_text("", encoding="utf-8")

    def folder(_root: object) -> Path:
        return tmp_path

    monkeypatch.setattr("argus.gitsync.paths.phases_folder", folder)
    monkeypatch.setattr(
        conventions,
        "_settings",
        {"driver.include": ["phase-*.md"], "driver.exclude": []},
    )

    assert _group_task_labels(tmp_path, [100001]) == [("100001", "[redacted]")]
