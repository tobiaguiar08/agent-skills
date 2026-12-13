import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from chat_history import ERROR, FOUND, NOT_FOUND, main

Record = dict[str, Any]
Write = Callable[..., Path]


def user(text: str, uuid: str = "u1", **extra: Any) -> Record:
    return {
        "type": "user",
        "uuid": uuid,
        "timestamp": "2026-03-02T10:00:00.000Z",
        "cwd": "/work/alpha",
        "message": {"content": text},
        **extra,
    }


def assistant(*blocks: Record, uuid: str = "a1") -> Record:
    return user("", uuid, type="assistant", message={"content": list(blocks)})


@pytest.fixture(autouse=True)
def config_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    return tmp_path


@pytest.fixture
def write(config_dir: Path) -> Write:
    def _write(session: str, *records: Record, tail: str = "") -> Path:
        path = config_dir / "projects" / "-work" / f"{session}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = "".join(json.dumps(r) + "\n" for r in records)
        path.write_text(lines + tail)
        return path

    return _write


@pytest.mark.parametrize(
    "record",
    [
        user("needle"),
        user("needle", origin={"kind": "human"}),
        assistant({"type": "text", "text": "needle"}),
        user("<command-name>/x</command-name><command-args>needle</command-args>"),
        user("<bash-input>needle</bash-input>"),
    ],
    ids=["no-origin", "human", "assistant", "slash-command", "bash"],
)
def test_conversation_text_is_found(write: Write, record: Record) -> None:
    write("s1", record)
    assert main(["search", "NEEDLE"]) == FOUND


@pytest.mark.parametrize(
    "record",
    [
        user("needle", origin={"kind": "peer"}),
        user("needle", isMeta=True),
        user("needle", isSidechain=True),
        user("needle", isCompactSummary=True),
        user("<system-reminder>needle</system-reminder>"),
        user("<local-command-stdout>needle</local-command-stdout>"),
        user("", message={"content": [{"type": "tool_result", "content": "needle"}]}),
        assistant({"type": "thinking", "thinking": "needle"}),
        assistant({"type": "tool_use", "input": {"command": "needle"}}),
    ],
    ids=[
        "peer",
        "meta",
        "sidechain",
        "summary",
        "reminder",
        "command-output",
        "tool-result",
        "thinking",
        "tool-use",
    ],
)
def test_harness_and_tool_text_is_ignored(write: Write, record: Record) -> None:
    write("s1", user("something typed", "u0"), record)
    assert main(["search", "needle"]) == NOT_FOUND


@pytest.mark.parametrize(
    "options",
    [
        ["--role", "assistant"],
        ["--project", "beta"],
        ["--since", "2026-04-01"],
        ["--exclude", "s1"],
        ["absent-second-term"],
    ],
)
def test_filter_that_leaves_nothing_is_not_an_error(
    write: Write, options: list[str]
) -> None:
    write("s1", user("needle"))
    assert main(["search", "needle", *options]) == NOT_FOUND


def test_regex_terms(write: Write) -> None:
    write("s1", user("needle42"))
    assert main(["search", "--regex", r"needle\d+"]) == FOUND


def test_bad_regex_is_an_error(write: Write) -> None:
    write("s1", user("needle"))
    assert main(["search", "--regex", "("]) == ERROR


def test_current_session_is_excluded(
    write: Write, monkeypatch: pytest.MonkeyPatch
) -> None:
    write("s1", user("needle"))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "s1")
    assert main(["search", "needle"]) == NOT_FOUND


@pytest.fixture
def resumed(write: Write) -> None:
    # The copy sorts first by id, so only the timestamps can pick the source.
    later = user("later", "u2", timestamp="2026-03-05T10:00:00.000Z")
    write("aaa-resumed", user("needle"), later)
    write("zzz-source", user("needle"))


@pytest.mark.usefixtures("resumed")
def test_copied_message_is_found_in_its_source_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main(["search", "needle"])
    out = capsys.readouterr().out
    assert ("zzz-source" in out, "aaa-resumed" in out) == (True, False)


@pytest.mark.usefixtures("resumed")
def test_show_prints_copied_messages(capsys: pytest.CaptureFixture[str]) -> None:
    main(["show", "aaa-resumed"])
    assert "user:\nneedle\n" in capsys.readouterr().out


@pytest.mark.parametrize(
    "options",
    [
        ["--role", "user"],
        ["--project", "ALPHA"],
        ["--since", "2026-03-02"],
        ["--exclude", "drop"],
    ],
)
def test_filter_keeps_only_what_it_selects(
    write: Write, capsys: pytest.CaptureFixture[str], options: list[str]
) -> None:
    write("keep", user("needle", "u1"))
    write(
        "drop",
        user(
            "",
            "a1",
            type="assistant",
            cwd="/work/beta",
            timestamp="2026-03-01T10:00:00.000Z",
            message={"content": [{"type": "text", "text": "needle"}]},
        ),
    )
    main(["search", "needle", *options])
    out = capsys.readouterr().out
    assert ("keep" in out, "drop" in out) == (True, False)


def test_limit_keeps_the_newest_session(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("older", user("needle", "u1"))
    write("newer", user("needle", "u2", timestamp="2026-03-05T10:00:00.000Z"))
    main(["search", "needle", "--limit", "1"])
    out = capsys.readouterr().out
    assert ("newer" in out, "older" in out) == (True, False)


def test_limit_below_one_is_rejected() -> None:
    with pytest.raises(SystemExit):
        main(["search", "needle", "--limit", "0"])


def test_extra_hits_are_counted(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", *(user("needle", f"u{n}") for n in range(5)))
    main(["search", "needle"])
    assert "  (+2 more)\n" in capsys.readouterr().out


def test_snippet_is_cut_around_the_match(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", user("x" * 500 + " needle " + "y" * 500))
    main(["search", "needle"])
    snippet = f"  user: {'x' * 59} needle {'y' * 99}\n"
    assert snippet in capsys.readouterr().out


def test_pasted_text_is_kept_without_its_wrapper(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", user('<pasted_content id="1">needle</pasted_content id="1">'))
    main(["show", "s1"])
    assert "user:\nneedle\n" in capsys.readouterr().out


def test_header_has_directory_and_custom_title(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write(
        "s1",
        user("needle"),
        {"type": "ai-title", "aiTitle": "generated"},
        {"type": "custom-title", "customTitle": "chosen"},
    )
    main(["search", "needle"])
    assert "claude-code  s1  /work/alpha  chosen\n" in capsys.readouterr().out


def test_escape_sequences_are_not_printed(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", user("needle \x1b]0;owned\x07"))
    main(["show", "s1"])
    assert "\x1b" not in capsys.readouterr().out


def test_show_prints_a_session_by_prefix(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("abc123", user("needle"))
    main(["show", "abc"])
    assert "user:\nneedle\n" in capsys.readouterr().out


def test_show_ambiguous_prefix_is_an_error(write: Write) -> None:
    write("abc1", user("one", "u1"))
    write("abc2", user("two", "u2"))
    assert main(["show", "abc"]) == ERROR


def test_show_unknown_id(write: Write) -> None:
    write("s1", user("needle"))
    assert main(["show", "nope"]) == NOT_FOUND


def test_partial_last_line_is_silent(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", user("needle"), tail='{"type": "us')
    main(["search", "needle"])
    assert capsys.readouterr().err == ""


def test_broken_line_is_reported(
    write: Write, capsys: pytest.CaptureFixture[str]
) -> None:
    write("s1", user("needle"), tail="garbage\n")
    main(["search", "needle"])
    assert "skipped 1 unreadable" in capsys.readouterr().err


def test_unrecognised_format_is_an_error(write: Write) -> None:
    write("s1", {"type": "something-new"})
    assert main(["search", "needle"]) == ERROR


def test_missing_history_is_an_error() -> None:
    assert main(["search", "needle"]) == ERROR


def test_runs_as_a_script(write: Write) -> None:
    write("s1", user("needle"))
    script = Path(__file__).with_name("chat_history.py")
    result = subprocess.run([sys.executable, script, "search", "needle"], check=False)
    assert result.returncode == FOUND


def test_reader_closing_early_is_silent(write: Write) -> None:
    write("s1", user("needle " * 100_000))
    script = Path(__file__).with_name("chat_history.py")
    process = subprocess.Popen(
        [sys.executable, script, "show", "s1"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdout and process.stderr
    process.stdout.readline()
    process.stdout.close()
    assert (process.stderr.read(), process.wait()) == (b"", FOUND)
