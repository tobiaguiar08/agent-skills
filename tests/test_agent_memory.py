"""agent-memory against real git: a bare origin and one or two clones."""

import importlib.machinery
import importlib.util
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "bin" / "agent-memory"
GIT = shutil.which("git")

Run = Callable[..., subprocess.CompletedProcess[str]]


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", tmp_path / "origin"], check=True)
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }


@pytest.fixture
def run(env: dict[str, str], tmp_path: Path) -> Run:
    def run(*args: str, clone: str = "a", stdin: str = "body", **extra: str):
        return subprocess.run(
            [TOOL, *args],
            input=stdin,
            capture_output=True,
            text=True,
            env={**env, "AGENT_MEMORY_DIR": str(tmp_path / clone), **extra},
        )

    run("install", str(tmp_path / "origin"))
    run("install", str(tmp_path / "origin"), clone="b")
    return run


def save(path: str, *more: str) -> list[str]:
    return ["save", path, "--type", "user", "--title", path, "--summary", "s", *more]


def origin(tmp_path: Path, *args: str) -> str:
    command = ["git", "-C", tmp_path / "origin", *args]
    return subprocess.run(command, capture_output=True, text=True).stdout


def version(run: Run, path: str) -> str:
    return run("read", path).stderr.split()[-1]


def shim(tmp_path: Path, env: dict[str, str], on_push: str, command: str = "push") -> str:
    """A git that runs `on_push` for one subcommand and is the real git otherwise."""
    directory = tmp_path / "shim"
    directory.mkdir(exist_ok=True)
    script = directory / "git"
    script.write_text(f'#!/bin/sh\ncase "$3" in {command}) {on_push} ;; esac\nexec {GIT} "$@"\n')
    script.chmod(0o755)
    return f"{directory}:{env['PATH']}"


def test_save_reaches_origin_and_index(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    assert "(global/one.md): s" in origin(tmp_path, "show", "main:MEMORY.md")


def test_other_clone_sees_fact_after_sync(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    run("sync", clone="b")
    assert (tmp_path / "b" / "global" / "one.md").is_file()


def test_update_with_current_version(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    run(*save("global/one.md", "--base", version(run, "global/one.md")), stdin="new")
    assert "new" in origin(tmp_path, "show", "main:global/one.md")


def test_update_with_stale_version_is_refused(run: Run) -> None:
    run(*save("global/one.md"))
    stale = version(run, "global/one.md")
    run(*save("global/one.md", "--base", stale), clone="b", stdin="theirs")
    assert run(*save("global/one.md", "--base", stale), stdin="mine").returncode == 3


def test_overwrite_without_version_is_refused(run: Run) -> None:
    run(*save("global/one.md"))
    assert run(*save("global/one.md"), stdin="other").returncode == 3


def test_repeated_save_is_unchanged(run: Run) -> None:
    run(*save("global/one.md"))
    assert run(*save("global/one.md")).stdout.startswith("unchanged")


def test_removed_fact_leaves_index(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    run("remove", "global/one.md", "--base", version(run, "global/one.md"))
    assert "one.md" not in origin(tmp_path, "show", "main:MEMORY.md")


@pytest.mark.parametrize("clones", [["a"] * 8, ["a", "b"] * 4], ids=["one-clone", "two-clones"])
def test_parallel_saves_all_land(
    run: Run, env: dict[str, str], tmp_path: Path, clones: list[str]
) -> None:
    writers = [
        subprocess.Popen(
            [TOOL, *save(f"global/f{number}.md")],
            stdin=subprocess.PIPE,
            text=True,
            env={**env, "AGENT_MEMORY_DIR": str(tmp_path / clone)},
        )
        for number, clone in enumerate(clones)
    ]
    [writer.communicate("body") for writer in writers]
    assert origin(tmp_path, "show", "main:MEMORY.md").count("](global/") == 8


def test_push_that_lands_but_reports_failure(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    path = shim(tmp_path, env, f'{GIT} "$@"; exit 1')
    assert run(*save("global/one.md"), PATH=path).returncode == 0


def test_rejected_push_leaves_clone_untouched(run: Run, tmp_path: Path) -> None:
    hook = tmp_path / "origin" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert run(*save("global/one.md")).returncode == 4
    assert not (tmp_path / "a" / "global").exists()


def test_hung_push_times_out(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    path = shim(tmp_path, env, "exec sleep 5")
    result = run(*save("global/one.md"), PATH=path, AGENT_MEMORY_TIMEOUT="1")
    assert result.returncode == 4


def test_unreachable_origin(run: Run, tmp_path: Path) -> None:
    (tmp_path / "origin").rename(tmp_path / "gone")
    assert run(*save("global/one.md")).returncode == 4


def test_hand_edit_is_kept(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    (tmp_path / "a" / "MEMORY.md").write_text("mine")
    run(*save("global/two.md"))
    assert (tmp_path / "a" / "MEMORY.md").read_text() == "mine"


@pytest.mark.parametrize("path", ["../x.md", "global/../../x.md", "projects/../x.md", "MEMORY.md"])
def test_path_outside_layout_is_refused(run: Run, path: str) -> None:
    assert run(*save(path)).returncode == 2


def test_credential_is_refused(run: Run) -> None:
    assert run(*save("global/one.md"), stdin="ghp_" + "a" * 36).returncode == 1


def test_missing_memory_is_not_created(run: Run, tmp_path: Path) -> None:
    run("sync", clone="c")
    assert not (tmp_path / "c").exists()


def test_failed_lookup_never_overwrites(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    run(*save("global/one.md"))
    directory = tmp_path / "broken"
    directory.mkdir()
    script = directory / "git"
    script.write_text(f'#!/bin/sh\ncase "$3" in ls-tree) exit 128 ;; esac\nexec {GIT} "$@"\n')
    script.chmod(0o755)
    run(*save("global/one.md"), stdin="other", PATH=f"{directory}:{env['PATH']}")
    assert "body" in origin(tmp_path, "show", "main:global/one.md")


def test_heading_in_body_is_kept(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), stdin="# Caveat\nrest")
    assert "# Caveat" in origin(tmp_path, "show", "main:global/one.md")


def test_briefly_refused_push_is_retried(run: Run, tmp_path: Path) -> None:
    hook = tmp_path / "origin" / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\n[ -e seen ] && exit 0\n: >seen\nexit 1\n")
    hook.chmod(0o755)
    assert run(*save("global/one.md")).returncode == 0


def test_timed_out_push_is_reported_unknown(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    path = shim(tmp_path, env, "exec sleep 5")
    result = run(*save("global/one.md"), PATH=path, AGENT_MEMORY_TIMEOUT="1")
    assert "outcome unknown" in result.stderr


def test_reinstall_with_relative_url(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    result = subprocess.run(
        [TOOL, "install", "./origin"],
        cwd=tmp_path,
        env={**env, "AGENT_MEMORY_DIR": str(tmp_path / "a")},
    )
    assert result.returncode == 0


def test_index_keeps_whole_summary(run: Run, tmp_path: Path) -> None:
    run("save", "global/one.md", "--type", "user", "--title", "t", "--summary", "a\u2028b: c")
    assert "(global/one.md): a\u2028b: c\n" in origin(tmp_path, "show", "main:MEMORY.md")


def stored(tmp_path: Path, path: str = "global/one.md") -> str:
    return origin(tmp_path, "show", f"main:{path}")


def push_fact(tmp_path: Path, path: str, text: str) -> None:
    push_facts(tmp_path, {path: text})


def push_facts(tmp_path: Path, files: dict[str, str]) -> None:
    """Commit hand-written files straight to origin, as another tool would."""
    work = tmp_path / "hand"
    subprocess.run(["git", "clone", "-q", tmp_path / "origin", work], check=True)
    for path, text in files.items():
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_text(text)
    git = ["git", "-C", work, "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "hand"], check=True)
    subprocess.run([*git, "push", "-q", "origin", "HEAD:main"], check=True)
    shutil.rmtree(work)


FORMAT_1 = "---\ntype: {type}\ndate: 2026-12-01\nsummary: old\n---\n\n# Old\n\nbody\n"


def test_new_fact_has_format_and_dates(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_TODAY="2027-01-05")
    text = stored(tmp_path)
    assert "format: 2\n" in text
    assert "created: 2027-01-05\nupdated: 2027-01-05\n" in text


def test_second_save_keeps_created_and_moves_updated(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_TODAY="2027-01-05")
    base = version(run, "global/one.md")
    run(*save("global/one.md", "--base", base), stdin="new", AGENT_MEMORY_TODAY="2027-01-09")
    assert "created: 2027-01-05\nupdated: 2027-01-09\n" in stored(tmp_path)


def test_same_text_on_a_later_day_is_unchanged(run: Run) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_TODAY="2027-01-05")
    later = run(*save("global/one.md"), AGENT_MEMORY_TODAY="2027-01-09")
    assert later.stdout.startswith("unchanged")


@pytest.mark.parametrize(("kind", "expected"), [("project", "state"), ("feedback", "rule")])
def test_kind_follows_type_of_a_format_1_fact(
    run: Run, tmp_path: Path, kind: str, expected: str
) -> None:
    push_fact(tmp_path, "global/old.md", FORMAT_1.format(type=kind))
    run("sync")
    base = version(run, "global/old.md")
    run("save", "global/old.md", "--type", kind, "--title", "Old", "--summary", "old",
        "--base", base, stdin="changed")
    text = stored(tmp_path, "global/old.md")
    assert f"kind: {expected}\n" in text
    assert "created: 2026-12-01\n" in text


def test_format_1_fact_saved_again_is_unchanged(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/old.md", FORMAT_1.format(type="user"))
    result = run("save", "global/old.md", "--type", "user", "--title", "Old", "--summary", "old",
                 stdin="body")
    assert result.stdout.startswith("unchanged")


def test_kind_flag_overrides_type(run: Run, tmp_path: Path) -> None:
    run("save", "global/one.md", "--type", "project", "--title", "t", "--summary", "s",
        "--kind", "rule")
    assert "kind: rule\n" in stored(tmp_path)


def test_expires_is_kept_and_cleared(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md", "--expires", "2027-02-01"))
    base = version(run, "global/one.md")
    run(*save("global/one.md", "--base", base), stdin="second")
    assert "expires: 2027-02-01\n" in stored(tmp_path)
    base = version(run, "global/one.md")
    run(*save("global/one.md", "--base", base, "--expires", "none"), stdin="second")
    assert "expires" not in stored(tmp_path)


def test_bad_expires_is_refused(run: Run) -> None:
    assert run(*save("global/one.md", "--expires", "soon")).returncode == 1


def test_newer_format_is_refused(run: Run, tmp_path: Path) -> None:
    future = FORMAT_1.format(type="user").replace("type:", "format: 3\ntype:")
    push_fact(tmp_path, "global/new.md", future)
    run("sync")
    base = version(run, "global/new.md")
    args = ("save", "global/new.md", "--type", "user", "--title", "Old", "--summary", "x")
    assert run(*args, "--base", base).returncode == 1
    assert run("remove", "global/new.md", "--base", base).returncode == 1


def test_malformed_fact_can_still_be_removed(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/bad.md", "no frontmatter\n")
    run("sync")
    result = run("remove", "global/bad.md", "--base", version(run, "global/bad.md"))
    assert result.returncode == 0


@pytest.mark.parametrize("number", ["x", "0", "\u00b2"])
def test_unknown_format_value_is_refused(run: Run, tmp_path: Path, number: str) -> None:
    text = FORMAT_1.format(type="user").replace("type:", f"format: {number}\ntype:")
    push_fact(tmp_path, "global/odd.md", text)
    run("sync")
    base = version(run, "global/odd.md")
    args = ("save", "global/odd.md", "--type", "user", "--title", "Old", "--summary", "x")
    assert run(*args, "--base", base).returncode == 1


def test_impossible_date_is_refused(run: Run) -> None:
    assert run(*save("global/one.md", "--expires", "2027-13-45")).returncode == 1


def test_index_lists_rules_before_state(run: Run, tmp_path: Path) -> None:
    run("save", "global/a.md", "--type", "project", "--title", "Trial", "--summary", "s")
    run("save", "global/b.md", "--type", "user", "--title", "Habit", "--summary", "s")
    index = stored(tmp_path, "MEMORY.md")
    assert index.index("## Rules") < index.index("[Habit]") < index.index("## State")
    assert index.index("## State") < index.index("[Trial]")


def test_state_line_carries_dates_not_today(run: Run, tmp_path: Path) -> None:
    run(*save("global/a.md", "--kind", "state", "--expires", "2027-02-01"),
        AGENT_MEMORY_TODAY="2027-01-05")
    assert "(updated 2027-01-05, expires 2027-02-01)" in stored(tmp_path, "MEMORY.md")


def test_rule_line_has_no_dates(run: Run, tmp_path: Path) -> None:
    run(*save("global/a.md"))
    assert "): s\n" in stored(tmp_path, "MEMORY.md")


def test_format_1_facts_are_indexed_by_their_type(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/old.md", FORMAT_1.format(type="project"))
    run(*save("global/new.md"))
    index = stored(tmp_path, "MEMORY.md")
    assert "[Old](global/old.md): old (updated 2026-12-01)" in index
    assert index.index("## Rules") < index.index("[global/new.md]") < index.index("[Old]")


def test_kind_flag_moves_a_project_fact_to_rules(run: Run, tmp_path: Path) -> None:
    run("save", "global/a.md", "--type", "project", "--title", "Fixed", "--summary", "s",
        "--kind", "rule")
    index = stored(tmp_path, "MEMORY.md")
    assert "## Rules" in index
    assert "## State" not in index


def test_fact_without_kind_is_indexed_by_its_type(run: Run, tmp_path: Path) -> None:
    text = FORMAT_1.format(type="project").replace("type:", "format: 2\ntype:")
    push_fact(tmp_path, "global/odd.md", text)
    run(*save("global/new.md"))
    assert "## State" in stored(tmp_path, "MEMORY.md")


def test_save_records_host_and_agent(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    assert f"host: {socket.gethostname()}\nagent: unknown\n" in stored(tmp_path)


def test_agent_comes_from_the_override(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_AGENT="x")
    assert "agent: x\n" in stored(tmp_path)


def test_agent_comes_from_the_harness_variables(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), CLINE_FOO="1")
    assert "agent: cline\n" in stored(tmp_path)


def test_same_text_from_another_agent_is_unchanged(run: Run) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_AGENT="x")
    again = run(*save("global/one.md"), AGENT_MEMORY_AGENT="y")
    assert again.stdout.startswith("unchanged")


def test_agent_with_a_newline_is_not_written(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), AGENT_MEMORY_AGENT="x\nsummary: evil")
    text = stored(tmp_path)
    assert "evil" not in text
    assert "agent: unknown\n" in text


def test_format_1_fact_saved_by_another_agent_is_unchanged(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/old.md", FORMAT_1.format(type="user"))
    args = ("save", "global/old.md", "--type", "user", "--title", "Old", "--summary", "old")
    result = run(*args, AGENT_MEMORY_AGENT="other")
    assert result.stdout.startswith("unchanged")


def test_brief_prints_a_fact_the_other_clone_saved(run: Run) -> None:
    run(*save("global/one.md"), clone="b")
    result = run("brief")
    assert result.returncode == 0
    assert result.stdout.startswith("agent-memory brief: facts are files under")
    assert "(global/one.md)" in result.stdout
    assert "WARNING" not in result.stdout


def test_brief_with_origin_gone_warns_and_keeps_the_local_index(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    (tmp_path / "origin").rename(tmp_path / "gone")
    result = run("brief")
    assert result.returncode == 0
    assert "WARNING: not synchronised" in result.stdout
    assert "(global/one.md)" in result.stdout


def test_brief_cut_says_what_it_left_out(run: Run) -> None:
    for name in "abcdef":
        run(*save(f"global/{name}.md"))
    limit = len(run("brief").stdout) - 60
    result = run("brief", "--max-chars", str(limit))
    assert len(result.stdout) <= limit
    assert "more facts not shown" in result.stdout.splitlines()[-1]


def test_brief_cut_drops_state_before_rules(run: Run) -> None:
    run(*save("global/rule.md", "--kind", "rule"))
    for name in "xyz":
        run(*save(f"global/{name}.md", "--kind", "state"))
    full = run("brief").stdout
    result = run("brief", "--max-chars", str(len(full) - 100))
    assert len(result.stdout) <= len(full) - 100
    assert "(global/rule.md)" in result.stdout
    assert "(global/z.md)" not in result.stdout


def test_brief_does_not_create_a_missing_clone(run: Run, tmp_path: Path) -> None:
    result = run("brief", clone="c")
    assert result.returncode == 0
    assert "is missing" in result.stdout
    assert not (tmp_path / "c").exists()


def test_brief_with_a_hung_fetch_returns_at_the_deadline(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    run(*save("global/one.md"))
    path = shim(tmp_path, env, "exec sleep 20", command="fetch")
    started = time.monotonic()
    result = run("brief", "--deadline", "1", PATH=path)
    assert time.monotonic() - started < 3
    assert "origin did not answer in 1 s" in result.stdout
    assert "(global/one.md)" in result.stdout


def test_brief_with_a_dirty_clone_warns_with_the_reason(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    (tmp_path / "a" / "stray.txt").write_text("x")
    result = run("brief")
    assert result.returncode == 0
    assert "uncommitted changes" in result.stdout


def test_brief_of_an_empty_memory_is_not_an_error(run: Run) -> None:
    result = run("brief")
    assert result.returncode == 0
    assert "no index yet" in result.stdout


def test_brief_waits_no_longer_than_the_deadline_for_the_lock(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    run(*save("global/one.md"))
    path = shim(tmp_path, env, "exec sleep 4", command="fetch")
    holder = subprocess.Popen(
        [TOOL, "sync"], env={**env, "AGENT_MEMORY_DIR": str(tmp_path / "a"), "PATH": path}
    )
    time.sleep(0.5)
    started = time.monotonic()
    result = run("brief", "--deadline", "1")
    assert time.monotonic() - started < 3
    assert "another agent-memory command" in result.stdout
    holder.wait()


def load_tool():
    sys.dont_write_bytecode = True  # a __pycache__ in bin/ would be linked by install.sh
    loader = importlib.machinery.SourceFileLoader("agent_memory", str(TOOL))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_memory", loader))
    loader.exec_module(module)
    return module


INDEX = "# Memory index\n\n## Rules\n- [A](global/a.md): one\n- [B](global/b.md): two\n\n## State (x)\n- [C](global/c.md): three\n"


def test_cut_returns_a_short_index_whole() -> None:
    assert load_tool().cut(INDEX, 1000, "T") == INDEX.rstrip("\n")


@pytest.mark.parametrize("limit", [0, 5, 30, 60, 90, 120])
def test_cut_never_exceeds_the_limit(limit: int) -> None:
    assert len(load_tool().cut(INDEX, limit, "T")) <= limit


def test_cut_drops_the_heading_of_an_emptied_section() -> None:
    text = load_tool().cut(INDEX, 100, "T")
    assert "## State" not in text
    assert text.endswith("T")


def test_cut_of_one_fact_is_singular() -> None:
    assert "1 more fact not shown" in load_tool().cut(INDEX, 110, "T")


def test_cut_of_an_index_without_facts_is_bounded() -> None:
    assert len(load_tool().cut("# Memory index\n" + "x" * 500, 50, "T")) <= 50


def test_brief_without_git_still_prints_line_one(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    run(*save("global/one.md"))
    result = subprocess.run(
        [sys.executable, TOOL, "brief"],
        capture_output=True,
        text=True,
        env={**env, "PATH": "/nonexistent", "AGENT_MEMORY_DIR": str(tmp_path / "a")},
    )
    assert result.returncode == 0
    assert result.stdout.startswith("agent-memory brief: facts are files under")
    assert "WARNING" in result.stdout


def test_brief_ssh_timeout_text_is_not_taken_for_a_hung_fetch(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    run(*save("global/one.md"))
    path = shim(tmp_path, env, "echo 'ssh: Connection timed out' >&2; exit 128", command="fetch")
    result = run("brief", PATH=path)
    assert "origin did not answer" not in result.stdout
    assert "Connection timed out" in result.stdout


def test_fetch_that_started_a_child_is_killed_with_it(
    run: Run, env: dict[str, str], tmp_path: Path
) -> None:
    run(*save("global/one.md"))
    path = shim(tmp_path, env, "sleep 20 & wait", command="fetch")
    started = time.monotonic()
    result = run("brief", "--deadline", "1", PATH=path)
    assert time.monotonic() - started < 4
    assert "origin did not answer" in result.stdout


def failure_log(tmp_path: Path, clone: str = "a") -> str:
    log = tmp_path / clone / ".git" / "agent-memory.log"
    return log.read_text() if log.exists() else ""


def test_unreachable_origin_is_logged_with_the_fact_path(run: Run, tmp_path: Path) -> None:
    (tmp_path / "origin").rename(tmp_path / "gone")
    run(*save("global/one.md"))
    lines = failure_log(tmp_path).splitlines()
    assert len(lines) == 1
    assert " save global/one.md " in lines[0]
    assert re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ save ", lines[0])


def test_failed_sync_is_logged_without_a_path(run: Run, tmp_path: Path) -> None:
    (tmp_path / "origin").rename(tmp_path / "gone")
    run("sync")
    assert " sync - " in failure_log(tmp_path)


def test_refusal_that_is_not_exit_4_is_not_logged(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    run(*save("global/one.md"), stdin="other")  # exit 3
    assert failure_log(tmp_path) == ""


def test_log_does_not_dirty_the_clone(run: Run, tmp_path: Path) -> None:
    (tmp_path / "origin").rename(tmp_path / "gone")
    run(*save("global/one.md"))
    status = subprocess.run(["git", "-C", tmp_path / "a", "status", "--porcelain"],
                            capture_output=True, text=True)
    assert status.stdout == ""


def test_missing_clone_writes_no_log(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"), clone="c")
    assert not (tmp_path / "c").exists()


def test_credentials_in_a_url_are_not_logged() -> None:
    tool = load_tool()
    assert "secret" not in tool.mask_credentials("fatal: https://user:secret@host/x.git")


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("https://user:p@ss@host/x.git", "ss@"),
        ("https://x-access-token:abc123@github.com/o/r.git", "abc123"),
    ],
)
def test_mask_drops_every_password_shape(text: str, secret: str) -> None:
    assert secret not in load_tool().mask_credentials(text)


def test_log_that_cannot_be_written_keeps_exit_4(run: Run, tmp_path: Path) -> None:
    (tmp_path / "a" / ".git" / "agent-memory.log").mkdir()
    (tmp_path / "origin").rename(tmp_path / "gone")
    assert run(*save("global/one.md")).returncode == 4


def test_log_line_cannot_be_split_by_the_message(run: Run, tmp_path: Path) -> None:
    (tmp_path / "origin").rename(tmp_path / "gone")
    run("sync")
    run(*save("global/one.md"))
    assert len(failure_log(tmp_path).splitlines()) == 2


def test_lock_held_is_logged(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    path = shim(tmp_path, env, "exec sleep 4", command="fetch")
    holder = subprocess.Popen(
        [TOOL, "sync"], env={**env, "AGENT_MEMORY_DIR": str(tmp_path / "a"), "PATH": path}
    )
    time.sleep(0.5)
    result = run("sync", AGENT_MEMORY_TIMEOUT="0.1")
    holder.wait()
    assert result.returncode == 4
    assert "holds the lock" in failure_log(tmp_path)


def lint_lines(run: Run) -> list[str]:
    run("sync")
    return run("lint").stdout.splitlines()


def fact_text(summary: str = "s", link: str = "") -> str:
    return f"---\nformat: 2\ntype: user\nkind: rule\nsummary: {summary}\n---\n\n# T\n\n{link}\n"


def test_lint_of_a_clean_repo_finds_nothing(run: Run) -> None:
    run(*save("global/one.md"))
    assert lint_lines(run) == ["0 findings in 1 facts"]


def test_lint_reports_a_link_to_a_removed_fact(run: Run) -> None:
    run(*save("global/one.md"))
    run(*save("global/two.md"), stdin="see [one](one.md)")
    run("remove", "global/one.md", "--base", version(run, "global/one.md"))
    assert "global/two.md: dangling link one.md" in lint_lines(run)


def test_lint_resolves_links_from_the_facts_directory(run: Run) -> None:
    run(*save("global/one.md"))
    run(*save("projects/p/two.md"), stdin="see [one](../../global/one.md)")
    assert lint_lines(run) == ["0 findings in 2 facts"]


@pytest.mark.parametrize("link", ["https://example.com/x.md", "/abs/x.md", "~/x.md"])
def test_lint_skips_links_that_are_not_relative(run: Run, link: str) -> None:
    run(*save("global/one.md"), stdin=f"see [x]({link})")
    assert lint_lines(run) == ["0 findings in 1 facts"]


def test_lint_reports_a_fact_without_summary(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/bad.md", "---\ntype: user\n---\n\n# T\n\nbody\n")
    assert any(line.startswith("global/bad.md: needs a 'summary:'") for line in lint_lines(run))


def test_lint_reports_a_file_outside_the_layout(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/Bad_Name.md", fact_text())
    assert "global/Bad_Name.md: outside the fact layout, not indexed" in lint_lines(run)


def test_lint_reports_a_hand_edited_index(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    push_fact(tmp_path, "MEMORY.md", "# Memory index\n\nmine\n")
    assert "MEMORY.md: differs from the index rebuilt from the facts" in lint_lines(run)


def test_lint_findings_do_not_change_the_exit_code(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/Bad_Name.md", fact_text())
    run("sync")
    assert run("lint").returncode == 0


def test_lint_of_an_empty_repo_is_clean(run: Run) -> None:
    assert run("lint").stdout == "0 findings in 0 facts\n"


def test_lint_works_with_origin_gone_and_writes_nothing(run: Run, tmp_path: Path) -> None:
    run(*save("global/one.md"))
    (tmp_path / "origin").rename(tmp_path / "gone")
    files = lambda: sorted(p for p in (tmp_path / "a").rglob("*") if ".git/objects" not in str(p))
    before = [(p, p.stat().st_mtime_ns) for p in files()]
    result = run("lint")
    assert result.stdout == "0 findings in 1 facts\n"
    assert [(p, p.stat().st_mtime_ns) for p in files()] == before


def test_lint_skips_a_link_to_a_file_that_is_not_markdown(run: Run) -> None:
    run(*save("global/one.md"), stdin="see [x](pic.png)")
    assert lint_lines(run) == ["0 findings in 1 facts"]


def test_lint_accepts_a_link_with_an_anchor(run: Run) -> None:
    run(*save("global/one.md"))
    run(*save("global/two.md"), stdin="see [one](one.md#part)")
    assert lint_lines(run) == ["0 findings in 2 facts"]


def test_lint_reports_a_link_that_leaves_the_repo(run: Run) -> None:
    run(*save("global/one.md"), stdin="see [x](../../../x.md)")
    assert "global/one.md: dangling link ../../../x.md" in lint_lines(run)


def test_lint_reports_a_repeated_dangling_link_once(run: Run) -> None:
    run(*save("global/one.md"), stdin="[a](gone.md) and [b](gone.md)")
    found = [line for line in lint_lines(run) if "dangling" in line]
    assert len(found) == 1


def test_lint_in_a_missing_clone_says_so(run: Run) -> None:
    result = run("lint", clone="c")
    assert result.returncode == 1
    assert "not a memory clone" in result.stderr


def test_lint_reports_an_index_that_would_reach_the_limit(run: Run, tmp_path: Path) -> None:
    push_facts(tmp_path, {f"global/f{number}.md": fact_text() for number in range(199)})
    lines = lint_lines(run)
    assert any("would reach 200 lines" in line for line in lines)


def test_lint_reports_a_git_failure_as_exit_4(run: Run, env: dict[str, str], tmp_path: Path) -> None:
    run(*save("global/one.md"))
    path = shim(tmp_path, env, "exit 128", command="ls-tree")
    result = run("lint", PATH=path)
    assert result.returncode == 4


def test_lint_reports_a_fact_that_is_not_utf8(run: Run, tmp_path: Path) -> None:
    work = tmp_path / "hand"
    subprocess.run(["git", "clone", "-q", tmp_path / "origin", work], check=True)
    (work / "global").mkdir()
    (work / "global" / "a.md").write_bytes(b"\xff\xfe")
    git = ["git", "-C", work, "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "raw"], check=True)
    subprocess.run([*git, "push", "-q", "origin", "HEAD:main"], check=True)
    lines = lint_lines(run)
    assert any(line.startswith("global/a.md: ") for line in lines)
    assert "Traceback" not in run("lint").stderr


def test_lint_reports_a_fact_from_a_newer_format(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/new.md", fact_text().replace("format: 2", "format: 3"))
    assert any("newer agent-memory" in line for line in lint_lines(run))


def save_on(run: Run, day: str, path: str, *more: str) -> None:
    run(*save(path, *more), AGENT_MEMORY_TODAY=day)


def test_lint_reports_an_expired_fact(run: Run) -> None:
    save_on(run, "2027-01-01", "global/one.md", "--expires", "2027-01-31")
    run("sync")
    lines = run("lint", AGENT_MEMORY_TODAY="2027-02-01").stdout.splitlines()
    assert "global/one.md: expired 2027-01-31" in lines


def test_lint_does_not_report_a_fact_that_expires_today(run: Run) -> None:
    save_on(run, "2027-01-01", "global/one.md", "--expires", "2027-02-01")
    assert run("lint", AGENT_MEMORY_TODAY="2027-02-01").stdout == "0 findings in 1 facts\n"


def test_lint_reports_a_state_fact_past_the_stale_limit(run: Run) -> None:
    save_on(run, "2026-11-01", "global/one.md", "--kind", "state")
    out = run("lint", "--stale-days", "60", AGENT_MEMORY_TODAY="2027-01-01").stdout
    assert "global/one.md: state not updated for 61 days" in out


def test_lint_stale_limit_is_a_flag(run: Run) -> None:
    save_on(run, "2026-11-01", "global/one.md", "--kind", "state")
    out = run("lint", "--stale-days", "90", AGENT_MEMORY_TODAY="2027-01-01").stdout
    assert out == "0 findings in 1 facts\n"


def test_lint_does_not_call_a_rule_stale(run: Run) -> None:
    save_on(run, "2025-11-27", "global/one.md", "--kind", "rule")
    assert run("lint", AGENT_MEMORY_TODAY="2027-01-01").stdout == "0 findings in 1 facts\n"


def test_lint_does_not_call_a_state_fact_with_an_end_date_stale(run: Run) -> None:
    save_on(run, "2026-01-01", "global/one.md", "--kind", "state", "--expires", "2028-01-01")
    assert run("lint", AGENT_MEMORY_TODAY="2027-01-01").stdout == "0 findings in 1 facts\n"


def test_lint_reads_the_date_of_a_format_1_project_fact(run: Run, tmp_path: Path) -> None:
    push_fact(tmp_path, "global/old.md", FORMAT_1.format(type="project"))
    run("sync")
    out = run("lint", AGENT_MEMORY_TODAY="2027-02-01").stdout
    assert "global/old.md: state not updated for 62 days" in out


def test_brief_says_nothing_about_lint_when_clean(run: Run) -> None:
    run(*save("global/one.md"))
    assert "memory lint" not in run("brief").stdout


def test_brief_counts_lint_findings(run: Run) -> None:
    run(*save("global/one.md"), stdin="see [x](gone.md)")
    lines = run("brief").stdout.splitlines()
    assert lines[-1] == "memory lint: 1 finding, run agent-memory lint"


def test_brief_lint_line_counts_toward_max_chars(run: Run) -> None:
    run(*save("global/one.md"), stdin="see [x](gone.md)")
    limit = len(run("brief").stdout) - 20
    assert len(run("brief", "--max-chars", str(limit)).stdout) <= limit


def test_brief_keeps_the_index_when_lint_fails(run: Run) -> None:
    run(*save("global/one.md"), stdin="see [x](gone.md)")
    result = run("brief", AGENT_MEMORY_TODAY="garbage")
    assert result.returncode == 0
    assert "(global/one.md)" in result.stdout
    assert "memory lint" not in result.stdout
    assert "brief failed" not in result.stdout


def test_lint_notice_is_skipped_when_no_time_is_left() -> None:
    assert load_tool().lint_notice(0.5) == []
