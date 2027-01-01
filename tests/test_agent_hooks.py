"""agent-hooks: the dispatcher, with stub commands and a JSON hook table."""

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "bin" / "agent-hooks"


def stub(tmp_path: Path, name: str, body: str) -> str:
    script = tmp_path / name
    script.write_text(f"#!/bin/sh\n{body}\n")
    script.chmod(0o755)
    return str(script)


def table(tmp_path: Path, **hooks: str) -> str:
    """A hook table with one event, `session-start`, running the named stubs in order."""
    items = [{"name": name, "argv": [stub(tmp_path, name, body)]} for name, body in hooks.items()]
    path = tmp_path / "table.json"
    path.write_text(json.dumps({"session-start": items}))
    return str(path)


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, TOOL, "run", *args], capture_output=True, text=True)


def test_a_hooks_stdout_is_printed(tmp_path: Path) -> None:
    result = run("session-start", "--table", table(tmp_path, one="echo hello"))
    assert (result.returncode, result.stdout) == (0, "hello\n")


def test_two_hooks_print_in_table_order(tmp_path: Path) -> None:
    result = run("session-start", "--table", table(tmp_path, one="echo first", two="echo second"))
    assert result.stdout == "first\nsecond\n"


def test_a_failing_hook_becomes_one_line_and_exit_0(tmp_path: Path) -> None:
    result = run("session-start", "--table", table(tmp_path, bad="echo oops >&2; exit 1"))
    assert result.returncode == 0
    assert result.stdout == "agent-hooks: bad failed: exit 1 oops\n"


def test_a_failing_hook_does_not_stop_the_next(tmp_path: Path) -> None:
    result = run("session-start", "--table", table(tmp_path, bad="exit 1", good="echo fine"))
    assert result.stdout.splitlines()[-1] == "fine"


def test_a_hook_that_cannot_start_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "table.json"
    path.write_text(json.dumps({"session-start": [{"name": "gone", "argv": ["/no/such/tool"]}]}))
    result = run("session-start", "--table", str(path))
    assert result.returncode == 0
    assert result.stdout.startswith("agent-hooks: gone failed:")


def test_a_slow_hook_is_cut_at_the_deadline(tmp_path: Path) -> None:
    started = time.monotonic()
    result = run("session-start", "--deadline", "1", "--table", table(tmp_path, slow="sleep 20"))
    assert time.monotonic() - started < 3
    assert result.stdout == "agent-hooks: slow failed: timed out\n"


def test_a_timed_out_hook_leaves_no_child_running(tmp_path: Path) -> None:
    marker = tmp_path / "pid"
    body = f"sleep 30 & echo $! > {marker}; wait"
    run("session-start", "--deadline", "1", "--table", table(tmp_path, slow=body))
    time.sleep(0.3)
    pid = int(marker.read_text())
    alive = subprocess.run(["kill", "-0", str(pid)], capture_output=True).returncode == 0
    assert not alive


def test_output_above_max_chars_is_cut_at_a_line_end(tmp_path: Path) -> None:
    body = "for i in 1 2 3 4 5 6 7 8; do echo line-$i; done"
    result = run("session-start", "--max-chars", "50", "--table", table(tmp_path, many=body))
    lines = result.stdout.splitlines()
    assert len(result.stdout) <= 50
    assert lines[-1] == "agent-hooks: output cut at 50 characters"
    assert lines[0] == "line-1"
    assert all(line.startswith("line-") for line in lines[:-1])


def test_stdin_is_ignored(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, TOOL, "run", "session-start", "--table", table(tmp_path, one="cat")],
        input="payload",
        capture_output=True,
        text=True,
    )
    assert result.stdout == ""


def test_unknown_event_is_a_usage_error(tmp_path: Path) -> None:
    assert run("no-such-event", "--table", table(tmp_path, one="echo x")).returncode == 2


@pytest.mark.parametrize("value", ["0", "-1", "nan"])
def test_deadline_must_be_positive(tmp_path: Path, value: str) -> None:
    assert run("session-start", "--deadline", value, "--table", table(tmp_path, one="true")).returncode == 2


def test_the_built_in_table_runs_brief_next_to_the_dispatcher(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, TOOL, "run", "session-start"],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "AGENT_MEMORY_DIR": str(tmp_path / "none")},
    )
    assert result.returncode == 0
    assert "agent-memory brief: " in result.stdout


def show_argv(tmp_path: Path, *words: str) -> Path:
    path = tmp_path / "table.json"
    argv = [stub(tmp_path, "show", 'echo "$@"'), *words]
    path.write_text(json.dumps({"session-start": [{"name": "show", "argv": argv}]}))
    return path


def test_the_child_gets_a_deadline_below_the_dispatchers(tmp_path: Path) -> None:
    path = show_argv(tmp_path, "{deadline}")
    shown = float(run("session-start", "--deadline", "10", "--table", str(path)).stdout)
    assert 7 < shown < 8.1


def test_a_short_dispatcher_deadline_still_leaves_the_child_less(tmp_path: Path) -> None:
    path = show_argv(tmp_path, "{deadline}")
    shown = float(run("session-start", "--deadline", "1", "--table", str(path)).stdout)
    assert 0 < shown < 1


def test_a_later_hook_gets_only_the_time_that_is_left(tmp_path: Path) -> None:
    path = tmp_path / "table.json"
    slow = stub(tmp_path, "slow", "sleep 3")
    show = stub(tmp_path, "show", 'echo "$1"')
    hooks = [{"name": "slow", "argv": [slow]}, {"name": "show", "argv": [show, "{deadline}"]}]
    path.write_text(json.dumps({"session-start": hooks}))
    shown = float(run("session-start", "--deadline", "8", "--table", str(path)).stdout)
    assert shown < 3.1


def test_hooks_after_the_budget_is_spent_are_skipped(tmp_path: Path) -> None:
    result = run("session-start", "--deadline", "1", "--table",
                 table(tmp_path, slow="sleep 20", after="echo late"))
    assert result.stdout == (
        "agent-hooks: slow failed: timed out\n"
        "agent-hooks: after failed: skipped, out of time\n"
    )


@pytest.mark.parametrize("content", ["not json", "[]", '{"session-start": [{"name": "x"}]}',
                                     '{"session-start": [{"name": "x", "argv": []}]}'])
def test_a_broken_table_is_a_usage_error(tmp_path: Path, content: str) -> None:
    path = tmp_path / "table.json"
    path.write_text(content)
    result = run("session-start", "--table", str(path))
    assert (result.returncode, result.stdout) == (2, "")


def test_a_missing_table_is_a_usage_error(tmp_path: Path) -> None:
    result = run("session-start", "--table", str(tmp_path / "none.json"))
    assert (result.returncode, result.stdout) == (2, "")


@pytest.mark.parametrize("word", ["{nope}", "{", "{0}"])
def test_a_bad_placeholder_becomes_a_line_and_exit_0(tmp_path: Path, word: str) -> None:
    result = run("session-start", "--table", str(show_argv(tmp_path, word)))
    assert result.returncode == 0
    assert result.stdout.startswith("agent-hooks: show failed: bad argument template")


def test_a_bare_command_name_is_found_next_to_the_dispatcher(tmp_path: Path) -> None:
    path = tmp_path / "table.json"
    path.write_text(json.dumps({"session-start": [{"name": "x", "argv": ["no-such-neighbour"]}]}))
    result = run("session-start", "--table", str(path))
    assert result.returncode == 0
    assert result.stdout == "agent-hooks: x failed: No such file or directory\n"


def test_a_daemon_that_leaves_the_group_cannot_hang_the_dispatcher(tmp_path: Path) -> None:
    body = "setsid sleep 30 & wait"
    started = time.monotonic()
    result = run("session-start", "--deadline", "1", "--table", table(tmp_path, daemon=body))
    assert time.monotonic() - started < 4
    assert result.returncode == 0


def test_a_limit_smaller_than_the_notice_cuts_the_text(tmp_path: Path) -> None:
    result = run("session-start", "--max-chars", "10", "--table", table(tmp_path, one="seq 1 50"))
    assert result.stdout == "1\n2\n3\n4\n5\n"


@pytest.mark.parametrize("value", ["0", "-5"])
def test_max_chars_must_be_positive(tmp_path: Path, value: str) -> None:
    assert run("session-start", "--max-chars", value, "--table", table(tmp_path, one="true")).returncode == 2
