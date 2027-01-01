"""agent-memory against real git: a bare origin and one or two clones."""

import os
import shutil
import subprocess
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


def shim(tmp_path: Path, env: dict[str, str], on_push: str) -> str:
    """A git that runs `on_push` for push and is the real git otherwise."""
    directory = tmp_path / "shim"
    directory.mkdir()
    script = directory / "git"
    script.write_text(f'#!/bin/sh\ncase "$3" in push) {on_push} ;; esac\nexec {GIT} "$@"\n')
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
