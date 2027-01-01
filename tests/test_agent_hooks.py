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


SETTINGS = {
    "model": "x",
    "hooks": {
        "PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo \u00e9", "timeout": 10}]}
        ]
    },
}


def manage(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, TOOL, *args],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin:/bin", "HOME": str(home)},
    )


def claude_home(tmp_path: Path, settings: object | None = SETTINGS) -> Path:
    """A home with ~/.claude, and the tool linked where install expects it."""
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".local" / "bin").mkdir(parents=True)
    (tmp_path / ".local" / "bin" / "agent-hooks").symlink_to(TOOL)
    if settings is not None:
        (tmp_path / ".claude" / "settings.json").write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    return tmp_path


def settings_of(home: Path) -> dict:
    return json.loads((home / ".claude" / "settings.json").read_text())


def test_install_adds_a_session_start_entry(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    assert manage(home, "install").returncode == 0
    entry = settings_of(home)["hooks"]["SessionStart"][0]
    assert entry["matcher"] == "startup|clear|compact"
    assert entry["hooks"][0]["command"].startswith(f"{home}/.local/bin/agent-hooks run session-start")
    assert entry["hooks"][0]["timeout"] == 15


def test_install_keeps_the_other_settings_and_hooks(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    after = settings_of(home)
    assert after["model"] == "x"
    assert after["hooks"]["PreToolUse"] == SETTINGS["hooks"]["PreToolUse"]


def test_install_keeps_non_ascii_text_as_written(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    assert "\u00e9" in (home / ".claude" / "settings.json").read_text()


def test_install_twice_leaves_one_entry_and_says_so(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    again = manage(home, "install")
    assert len(settings_of(home)["hooks"]["SessionStart"]) == 1
    assert "already installed" in again.stdout


def test_a_second_install_does_not_rewrite_the_file(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    path = home / ".claude" / "settings.json"
    before = path.stat().st_mtime_ns
    manage(home, "install")
    assert path.stat().st_mtime_ns == before


def test_uninstall_removes_the_entry_and_keeps_the_rest(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    manage(home, "uninstall")
    assert settings_of(home) == SETTINGS


def test_uninstall_keeps_a_session_start_entry_it_did_not_write(tmp_path: Path) -> None:
    other = {"matcher": "startup", "hooks": [{"type": "command", "command": "echo mine"}]}
    home = claude_home(tmp_path, {"hooks": {"SessionStart": [other]}})
    manage(home, "install")
    manage(home, "uninstall")
    assert settings_of(home) == {"hooks": {"SessionStart": [other]}}


def test_install_replaces_its_own_entry_when_the_command_differs(tmp_path: Path) -> None:
    command = "/old/agent-hooks run session-start --harness claude --deadline 3"
    old = {"matcher": "startup", "hooks": [{"type": "command", "command": command}]}
    home = claude_home(tmp_path, {"hooks": {"SessionStart": [old]}})
    assert "differs" in manage(home, "status", "claude").stdout
    manage(home, "install")
    groups = settings_of(home)["hooks"]["SessionStart"]
    assert len(groups) == 1
    assert groups[0]["matcher"] == "startup|clear|compact"
    assert manage(home, "status", "claude").stdout == "claude: installed\n"


def test_invalid_json_is_refused_and_left_byte_identical(tmp_path: Path) -> None:
    home = claude_home(tmp_path, None)
    path = home / ".claude" / "settings.json"
    path.write_bytes(b'{"hooks": oops')
    result = manage(home, "install")
    assert result.returncode == 1
    assert path.read_bytes() == b'{"hooks": oops'


@pytest.mark.parametrize("shape", [[], {"hooks": []}, {"hooks": {"SessionStart": {}}}])
def test_an_unexpected_shape_is_refused_and_left_alone(tmp_path: Path, shape: object) -> None:
    home = claude_home(tmp_path, shape)
    path = home / ".claude" / "settings.json"
    before = path.read_bytes()
    assert manage(home, "install").returncode == 1
    assert path.read_bytes() == before


def test_a_missing_claude_directory_creates_nothing(tmp_path: Path) -> None:
    result = manage(tmp_path, "install")
    assert result.returncode == 0
    assert list(tmp_path.iterdir()) == []


def test_install_without_a_settings_file_creates_it(tmp_path: Path) -> None:
    home = claude_home(tmp_path, None)
    manage(home, "install")
    assert "SessionStart" in settings_of(home)["hooks"]


def test_a_symlinked_settings_file_stays_a_symlink(tmp_path: Path) -> None:
    home = claude_home(tmp_path, None)
    target = tmp_path / "dotfiles" / "settings.json"
    target.parent.mkdir()
    target.write_text(json.dumps(SETTINGS))
    (home / ".claude" / "settings.json").symlink_to(target)
    manage(home, "install")
    assert (home / ".claude" / "settings.json").is_symlink()
    assert "SessionStart" in json.loads(target.read_text())["hooks"]


def test_install_keeps_the_file_mode(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    path = home / ".claude" / "settings.json"
    path.chmod(0o640)
    manage(home, "install")
    assert path.stat().st_mode & 0o777 == 0o640


def test_install_leaves_no_temporary_file(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    manage(home, "install")
    assert sorted(p.name for p in (home / ".claude").iterdir()) == ["settings.json"]


def test_status_reports_each_state(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    assert manage(home, "status", "claude").stdout.startswith("claude: absent")
    manage(home, "install")
    assert manage(home, "status", "claude").stdout == "claude: installed\n"


def test_install_with_no_name_skips_a_harness_that_is_not_present(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    result = manage(home, "install")
    assert result.stdout.startswith("claude: installed")
    assert "cline" not in result.stdout
    assert not (home / ".cline").exists()


def test_an_unknown_harness_is_a_usage_error(tmp_path: Path) -> None:
    assert manage(tmp_path, "install", "codex").returncode == 2


def test_install_is_refused_when_the_tool_is_not_linked(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    result = manage(tmp_path, "install")
    assert result.returncode == 1
    assert not (tmp_path / ".claude" / "settings.json").exists()


def test_a_command_that_only_mentions_the_text_is_not_ours(tmp_path: Path) -> None:
    foreign = {"matcher": "startup", "hooks": [
        {"type": "command", "command": "echo agent-hooks run session-start --harness claude"},
        {"type": "command", "command": "/x/wrapper agent-hooks run session-start"},
    ]}
    home = claude_home(tmp_path, {"hooks": {"SessionStart": [foreign]}})
    manage(home, "install")
    manage(home, "uninstall")
    assert settings_of(home) == {"hooks": {"SessionStart": [foreign]}}


def test_our_entry_in_a_group_with_other_hooks_is_removed_alone(tmp_path: Path) -> None:
    home = claude_home(tmp_path, {})
    manage(home, "install")
    data = settings_of(home)
    mine = data["hooks"]["SessionStart"][0]
    mine["hooks"].append({"type": "command", "command": "echo keep"})
    (home / ".claude" / "settings.json").write_text(json.dumps(data))
    manage(home, "uninstall")
    kept = settings_of(home)["hooks"]["SessionStart"][0]["hooks"]
    assert kept == [{"type": "command", "command": "echo keep"}]


@pytest.mark.parametrize("groups", [["text"], [1], [{"hooks": None}], [{"hooks": "x"}], [None]])
def test_odd_session_start_items_are_refused_not_crashed(tmp_path: Path, groups: list) -> None:
    home = claude_home(tmp_path, {"hooks": {"SessionStart": groups}})
    path = home / ".claude" / "settings.json"
    before = path.read_bytes()
    for command in ("install", "uninstall"):
        result = manage(home, command)
        assert result.returncode == 1
        assert "Traceback" not in result.stderr
    assert path.read_bytes() == before


def test_a_group_without_a_hooks_key_is_kept(tmp_path: Path) -> None:
    bare = {"matcher": "startup"}
    home = claude_home(tmp_path, {"hooks": {"SessionStart": [bare]}})
    manage(home, "install")
    manage(home, "uninstall")
    assert settings_of(home) == {"hooks": {"SessionStart": [bare]}}


def test_a_home_with_a_space_gets_a_working_command(tmp_path: Path) -> None:
    spaced = tmp_path / "my home"
    spaced.mkdir()
    home = claude_home(spaced)
    manage(home, "install")
    command = settings_of(home)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    assert command.startswith(f"'{home}/.local/bin/agent-hooks' run")
    assert manage(home, "status", "claude").stdout == "claude: installed\n"


def test_status_names_an_invalid_file_instead_of_printing_nothing(tmp_path: Path) -> None:
    home = claude_home(tmp_path, None)
    (home / ".claude" / "settings.json").write_text("{oops")
    assert manage(home, "status").stdout.startswith("claude: refused (")


def test_a_write_that_fails_is_refused_and_leaves_no_temporary_file(tmp_path: Path) -> None:
    home = claude_home(tmp_path)
    (home / ".claude").chmod(0o500)
    try:
        result = manage(home, "install")
    finally:
        (home / ".claude").chmod(0o700)
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert sorted(p.name for p in (home / ".claude").iterdir()) == ["settings.json"]


def test_a_hand_edited_timeout_reads_as_differs(tmp_path: Path) -> None:
    home = claude_home(tmp_path, {})
    manage(home, "install")
    data = settings_of(home)
    data["hooks"]["SessionStart"][0]["hooks"][0]["timeout"] = 99
    (home / ".claude" / "settings.json").write_text(json.dumps(data))
    assert manage(home, "status", "claude").stdout == "claude: differs\n"


def test_status_of_a_named_harness_reports_only_that_one(tmp_path: Path) -> None:
    assert manage(tmp_path, "status", "claude").stdout.startswith("claude: absent")


PLUGIN = Path(__file__).resolve().parents[1] / "hooks" / "cline" / "agent-hooks.ts"


def cline_home(tmp_path: Path) -> Path:
    (tmp_path / ".cline").mkdir()
    return tmp_path


def installed_plugin(home: Path) -> Path:
    return home / ".cline" / "plugins" / "agent-hooks.ts"


def test_cline_install_copies_the_plugin(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    assert manage(home, "install", "cline").returncode == 0
    assert installed_plugin(home).read_text() == PLUGIN.read_text()
    assert not installed_plugin(home).is_symlink()


def test_cline_install_twice_reports_installed_and_keeps_the_file(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    manage(home, "install", "cline")
    before = installed_plugin(home).stat().st_mtime_ns
    again = manage(home, "install", "cline")
    assert "already installed" in again.stdout
    assert installed_plugin(home).stat().st_mtime_ns == before
    assert manage(home, "status", "cline").stdout == "cline: installed\n"


def test_cline_install_updates_an_older_copy_of_its_own(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    manage(home, "install", "cline")
    installed_plugin(home).write_text(PLUGIN.read_text() + "// old\n")
    assert manage(home, "status", "cline").stdout == "cline: differs\n"
    manage(home, "install", "cline")
    assert installed_plugin(home).read_text() == PLUGIN.read_text()


def test_cline_install_refuses_a_file_it_did_not_write(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    installed_plugin(home).parent.mkdir()
    installed_plugin(home).write_text("// mine\n")
    result = manage(home, "install", "cline")
    assert result.returncode == 1
    assert installed_plugin(home).read_text() == "// mine\n"


def test_cline_install_refuses_a_symlink_at_the_path(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    installed_plugin(home).parent.mkdir()
    installed_plugin(home).symlink_to(PLUGIN)
    assert manage(home, "install", "cline").returncode == 1
    assert installed_plugin(home).is_symlink()


def test_cline_uninstall_removes_only_its_own_file(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    manage(home, "install", "cline")
    other = installed_plugin(home).parent / "other.ts"
    other.write_text("x")
    manage(home, "uninstall", "cline")
    assert not installed_plugin(home).exists()
    assert other.read_text() == "x"


def test_cline_uninstall_leaves_a_file_it_did_not_write(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    installed_plugin(home).parent.mkdir()
    installed_plugin(home).write_text("// mine\n")
    assert manage(home, "uninstall", "cline").returncode == 1
    assert installed_plugin(home).read_text() == "// mine\n"


def test_cline_absent_creates_nothing(tmp_path: Path) -> None:
    assert manage(tmp_path, "install", "cline").returncode == 0
    assert list(tmp_path.iterdir()) == []


def test_install_with_no_name_installs_every_present_harness(tmp_path: Path) -> None:
    home = claude_home(cline_home(tmp_path))
    result = manage(home, "install")
    assert result.returncode == 0
    assert installed_plugin(home).exists()
    assert "SessionStart" in settings_of(home)["hooks"]


def test_the_plugin_source_starts_with_the_marker() -> None:
    assert PLUGIN.read_text().startswith("// agent-hooks plugin for the Cline CLI")


def test_cline_install_refuses_when_plugins_is_a_file(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    (home / ".cline" / "plugins").write_text("x")
    result = manage(home, "install", "cline")
    assert result.returncode == 1
    assert "Traceback" not in result.stderr


def test_cline_status_names_a_file_that_is_not_ours(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    installed_plugin(home).parent.mkdir()
    installed_plugin(home).write_text("// mine\n")
    assert manage(home, "status", "cline").stdout.startswith("cline: refused (")


def test_cline_uninstall_without_a_plugins_directory_is_a_no_op(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    result = manage(home, "uninstall", "cline")
    assert (result.returncode, result.stdout) == (0, "cline: nothing to remove\n")


def test_cline_dangling_symlink_is_refused(tmp_path: Path) -> None:
    home = cline_home(tmp_path)
    installed_plugin(home).parent.mkdir()
    installed_plugin(home).symlink_to(tmp_path / "gone.ts")
    assert manage(home, "install", "cline").returncode == 1
    assert installed_plugin(home).is_symlink()


def test_unnamed_status_lists_every_harness(tmp_path: Path) -> None:
    home = claude_home(cline_home(tmp_path))
    manage(home, "install")
    assert manage(home, "status").stdout == "claude: installed\ncline: installed\n"
