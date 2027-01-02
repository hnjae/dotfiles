# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Drive the command line on a repository and a home below tmp_path."""

import os
import subprocess
import sys

import pytest
from dotloom.cli import main

XDG = ("BIN", "CACHE", "CONFIG", "DATA", "STATE")


class World:
    def __init__(self, root):
        self.repo = root / "repo"
        self.home = root / "home"
        self.home.mkdir(parents=True)
        self.put(
            "hosts.toml", 'pc = ["desktop"]\nserver = []\nwsl = ["wsl"]\n'
        )
        self.put("modules/app/link/config/app/conf", "one")
        self.git("init", "--quiet")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True)

    def put(self, name, text="", mode=0o644):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def run(self, command, *args, host="pc"):
        extra = () if command == "check" else ("--host", host, *args)
        return main(self.repo, [command, *extra])


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in XDG:
        monkeypatch.delenv(f"XDG_{name}_HOME", raising=False)
    # Hooks run the tests with GIT_DIR set to the outer repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    world = World(tmp_path)
    monkeypatch.setenv("HOME", str(world.home))
    return world


def test_links_are_live_edits_and_a_second_run_changes_nothing(world):
    assert world.run("status") == 1
    assert not (world.home / ".config").exists()
    assert world.run("install") == 0
    live = world.home / ".config/app/conf"
    live.write_text("two")
    assert (
        world.repo / "modules/app/link/config/app/conf"
    ).read_text() == "two"
    before = live.lstat().st_mtime_ns
    assert world.run("install") == 0
    assert live.lstat().st_mtime_ns == before
    assert world.run("status") == 0


def test_roots_follow_the_xdg_variables(world, tmp_path, monkeypatch):
    world.put("modules/app/link/data/app/d")
    world.put("modules/app/link/bin/tool")
    world.put("modules/app/link/home/.app/h")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    monkeypatch.setenv("XDG_DATA_HOME", "relative/is/invalid")
    monkeypatch.setenv("XDG_BIN_HOME", "")
    assert world.run("install") == 0
    assert (tmp_path / "conf/app/conf").is_symlink()
    assert (world.home / ".local/share/app/d").is_symlink()
    assert (world.home / ".local/bin/tool").is_symlink()
    assert (world.home / ".app/h").is_symlink()


def test_moving_an_xdg_root_moves_its_links(world, tmp_path, monkeypatch):
    world.run("install")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    assert world.run("install") == 0
    assert not (world.home / ".config/app").exists()
    assert (tmp_path / "conf/app/conf").is_symlink()


def test_a_guard_that_names_default_paths_is_installed_anyway(
    world, tmp_path, monkeypatch
):
    world.put("modules/guard/link/home/.guard/policy", "~/.config/secrets")
    world.put(
        "modules/guard/module.toml",
        'default_paths = ["home/.guard/policy"]\n',
    )
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    assert world.run("install") == 0
    assert (world.home / ".guard/policy").is_symlink()
    assert (tmp_path / "conf/app/conf").is_symlink()


def test_tags_select_what_a_host_gets(world):
    world.put("modules/ssh/link@desktop/home/.ssh/config", "desktop")
    world.put("modules/ssh/link@wsl/home/.ssh/config", "wsl")
    world.put("modules/ssh/seed@wsl/home/.ssh/seed")
    assert world.run("install", host="server") == 0
    assert not (world.home / ".ssh").exists()
    assert world.run("install", host="wsl") == 0
    assert (world.home / ".ssh/config").read_text() == "wsl"
    assert (world.home / ".ssh/seed").exists()
    assert world.run("install", host="pc") == 0
    assert (world.home / ".ssh/config").read_text() == "desktop"


def test_an_unknown_host_gets_the_untagged_files(world):
    world.put("modules/app/link@desktop/config/app/extra")
    assert world.run("install", host="stranger") == 0
    assert (world.home / ".config/app/conf").exists()
    assert not (world.home / ".config/app/extra").exists()


def test_a_seed_is_copied_once(world):
    world.put("modules/app/seed/config/app/state", "initial")
    assert world.run("install") == 0
    live = world.home / ".config/app/state"
    assert not live.is_symlink()
    live.write_text("changed by the application")
    assert world.run("install") == 0
    assert live.read_text() == "changed by the application"


def test_runtime_files_stay_out_of_the_repository(world):
    world.run("install")
    (world.home / ".config/app/token").write_text("secret")
    assert not (world.repo / "modules/app/link/config/app/token").exists()
    assert world.run("install") == 0
    assert (world.home / ".config/app/token").read_text() == "secret"


def test_a_removed_file_loses_its_link_and_empty_directories(world):
    world.put("modules/app/link/config/app/deep/er/file")
    world.run("install")
    (world.repo / "modules/app/link/config/app/deep/er/file").unlink()
    assert world.run("status") == 1
    assert world.run("install") == 0
    assert not (world.home / ".config/app/deep").exists()
    assert (world.home / ".config/app/conf").exists()


def test_dead_links_without_a_record_are_removed(world):
    bin_dir = world.home / ".local/bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "gone").symlink_to(world.repo / "old/gone")
    (bin_dir / "foreign").symlink_to("/nonexistent/elsewhere")
    (world.home / ".config").mkdir()
    (world.home / ".config/gone").symlink_to(world.repo / "old/gone")
    assert world.run("install") == 0
    assert not (bin_dir / "gone").is_symlink()
    assert not (world.home / ".config/gone").is_symlink()
    assert (bin_dir / "foreign").is_symlink()


@pytest.mark.parametrize("kind", ["file", "directory", "symlink"])
def test_a_path_that_is_not_ours_is_kept_and_reported(world, tmp_path, kind):
    live = world.home / ".config/app/conf"
    live.parent.mkdir(parents=True)
    if kind == "file":
        live.write_text("precious")
    elif kind == "directory":
        live.mkdir()
    else:
        live.symlink_to(tmp_path / "other")
    world.put("modules/app/link/config/app/second")
    assert world.run("install") == 1
    assert world.run("status") == 1
    assert os.path.lexists(live)
    assert not (kind == "file" and live.read_text() != "precious")
    assert (live.parent / "second").is_symlink()


def test_link_dirs_link_a_whole_directory(world):
    world.put("modules/app/link/data/app/store/a/f")
    world.put("modules/app/link/data/app/store/b/f")
    world.put("modules/app/module.toml", 'link_dirs = ["data/app/store/*"]\n')
    assert world.run("check") == 0
    assert world.run("install") == 0
    store = world.home / ".local/share/app/store"
    assert not store.is_symlink()
    assert (store / "a").is_symlink()
    world.put("modules/app/link/data/app/store/a/new")
    assert (store / "a/new").exists()
    assert world.run("status") == 0


def test_switching_between_file_and_directory_links(world):
    toml = world.repo / "modules/app/module.toml"
    world.run("install")
    toml.write_text('link_dirs = ["config/app"]\n')
    assert world.run("install") == 0
    assert (world.home / ".config/app").is_symlink()
    toml.unlink()
    assert world.run("install") == 0
    assert not (world.home / ".config/app").is_symlink()
    assert (world.home / ".config/app/conf").is_symlink()
    assert (
        world.repo / "modules/app/link/config/app/conf"
    ).read_text() == "one"


def test_a_linked_directory_with_runtime_files_is_not_abandoned(world):
    old = world.put(".gitignore", "auth\n").parent / "old/app"
    old.mkdir(parents=True)
    (old / "auth").write_text("token")
    (world.home / ".config").mkdir()
    live = world.home / ".config/app"
    live.symlink_to(old)
    assert world.run("status") == 1
    assert world.run("install") == 1
    assert (live / "auth").read_text() == "token"
    assert sorted(entry.name for entry in old.iterdir()) == ["auth"]
    (old / "auth").unlink()
    assert world.run("install") == 0
    assert not live.is_symlink()
    assert (live / "conf").is_symlink()


@pytest.fixture
def pin(world, tmp_path):
    """Write a manifest whose item comes from a local upstream repository."""
    upstream = tmp_path / "up.git"
    upstream.mkdir()
    (upstream / "file").write_text("upstream")
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.test")

    def git(*args):
        return subprocess.run(
            ["git", *identity, *args],
            cwd=upstream,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git("init", "--quiet")
    git("config", "uploadpack.allowFilter", "true")
    git("add", ".")
    git("commit", "--quiet", "--message=x")
    (world.home / ".gitconfig").write_text(
        f'[url "file://{tmp_path}/"]\n\tinsteadOf = https://example.test/\n'
    )

    def write(live, name="external.toml", path="file", commit=""):
        return world.put(
            f"modules/app/{name}",
            '[item]\nurl = "https://example.test/up.git"\n'
            f'commit = "{commit or git("rev-parse", "HEAD")}"\n'
            f'links = {{ "{path}" = "{live}" }}\n',
        )

    return write


def test_an_external_is_fetched_and_linked_for_its_tag(world, pin):
    manifest = pin("config/app/third", "external@desktop.toml")
    live = world.home / ".config/app/third"
    assert world.run("check") == 0
    assert world.run("install", host="server") == 0
    assert not live.is_symlink()
    assert world.run("status") == 1
    assert not live.is_symlink()
    assert world.run("install") == 0
    assert live.read_text() == "upstream"
    assert world.run("status") == 0
    manifest.unlink()
    assert world.run("install") == 0
    assert not live.is_symlink()


def test_a_whole_external_tree_is_linked_as_one_directory(world, pin):
    pin("config/app/third", path=".")
    assert world.run("install") == 0
    live = world.home / ".config/app/third"
    assert live.is_symlink()
    assert (live / "file").read_text() == "upstream"
    # A program may write into the tree; that must not block a removal.
    (live / "cache").touch()
    pin("config/app/moved", path=".")
    assert world.run("install") == 0
    assert not live.is_symlink()


def test_a_failed_fetch_leaves_no_dead_link_and_links_the_rest(world, pin):
    pin("config/app/third", commit="0" * 40)
    assert world.run("install") == 1
    assert not (world.home / ".config/app/third").is_symlink()
    assert (world.home / ".config/app/conf").is_symlink()


def test_a_failed_fetch_keeps_the_link_to_the_old_version(world, pin):
    pin("config/app/third")
    assert world.run("install") == 0
    for live in ("third", "moved"):
        pin(f"config/app/{live}", commit="0" * 40)
        assert world.run("install") == 1
        assert (world.home / ".config/app/third").read_text() == "upstream"
    pin("config/app/moved")
    assert world.run("install") == 0
    assert not (world.home / ".config/app/third").is_symlink()


def test_installs_that_run_at_once_all_succeed(world, pin):
    pin("config/app/third")
    for number in range(50):
        world.put(f"modules/app/link/config/app/{number}/file")
    code = (
        "import sys; from pathlib import Path; from dotloom.cli import main; "
        "sys.exit(main(Path(sys.argv[1]), ['install', '--host', 'pc']))"
    )
    command = [sys.executable, "-c", code, str(world.repo)]
    runs = [subprocess.Popen(command) for _ in range(4)]
    assert [run.wait() for run in runs] == [0] * 4
    assert world.run("status") == 0


def test_moving_the_data_root_moves_the_externals(
    world, pin, tmp_path, monkeypatch
):
    pin("config/app/third")
    assert world.run("install") == 0
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert world.run("install") == 0
    live = world.home / ".config/app/third"
    assert live.resolve().is_relative_to(tmp_path / "data")


@pytest.mark.parametrize(
    ("live", "name"),
    [
        ("config/app/conf", "external.toml"),
        ("config/app/conf/below", "external.toml"),
        ("etc/app", "external.toml"),
        ("config", "external.toml"),
        ("config/../app", "external.toml"),
        ("data/dotfiles-externals/app/item/x", "external.toml"),
        ("config/app/third", "external@unknown.toml"),
    ],
)
def test_check_rejects_an_external_without_a_valid_place(
    world, pin, live, name
):
    pin(live, name)
    assert world.run("check") == 1


@pytest.mark.parametrize("name", ["app/link/config/app/vendor", "whole"])
def test_check_rejects_a_nested_repository(world, name):
    nested = world.put(f"modules/{name}/file").parent
    assert world.run("check") == 0
    subprocess.run(["git", "init", "--quiet"], cwd=nested, check=True)
    assert world.run("check") == 1


def test_setup_runs_for_the_tag_in_order_and_goes_on_after_a_failure(world):
    log = world.home / "log"
    script = "#!/bin/sh\necho ${0##*/} >>" + str(log) + "\n"
    world.put("modules/app/setup/a", script + "exit 3\n", 0o755)
    world.put("modules/app/setup/b", script, 0o755)
    world.put("modules/app/setup@desktop/c", script, 0o755)
    world.put("modules/app/setup@wsl/d", script, 0o755)
    assert world.run("install", "--skip-setup") == 0
    assert not log.exists()
    assert world.run("install") == 1
    assert log.read_text().split() == ["a", "b", "c"]


def test_sidecars_and_files_beside_link_are_not_live(world):
    world.put("modules/app/link/config/app/conf.license")
    world.put("modules/app/link/config/app/.gitignore")
    world.put("modules/app/README.md")
    world.put("modules/app/tests/test_x.py")
    assert world.run("check") == 0
    assert world.run("install") == 0
    live = world.home / ".config/app"
    assert [entry.name for entry in live.iterdir()] == ["conf"]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("modules/other/link/config/app/conf", ""),
        ("modules/app/seed/config/app/conf", ""),
        ("modules/app/link/etc/file", ""),
        ("modules/app/link/file", ""),
        ("modules/app/link@unknown/config/x", ""),
        ("modules/app/lnik@desktop/config/x", ""),
        ("modules/app/setup/not-executable", ""),
        ("modules/app/setup", ""),
        ("modules/app/seed/config/app", ""),
        ("modules/app/module.toml", 'link_dirs = ["config/none"]\n'),
        ("modules/app/module.toml", 'default_paths = ["config/app/conf"]\n'),
        ("modules/app/link/config/app/x", "key = ~/.config/app/y\n"),
    ],
)
def test_check_rejects_an_invalid_layout(world, name, text):
    assert world.run("check") == 0
    world.put(name, text)
    assert world.run("check") == 1


def test_check_rejects_a_broken_symlink(world):
    (world.repo / "modules/app/link/config/app/l").symlink_to("missing")
    assert world.run("check") == 1


def test_check_accepts_declared_and_variable_default_paths(world):
    world.put("modules/app/link/config/app/a", "p = ~/.config/app/y\n")
    world.put(
        "modules/app/link/config/app/b",
        'd="${XDG_CONFIG_HOME:-$HOME/.config}"\n# see ~/.config/app\n',
    )
    world.put("modules/app/module.toml", 'default_paths = ["config/app/a"]\n')
    assert world.run("check") == 0


def test_check_rejects_a_symlink_out_of_the_repository(world, tmp_path):
    (tmp_path / "outside").write_text("x")
    link = world.repo / "modules/app/link/config/app/l"
    link.symlink_to("../../../../../../outside")
    assert link.exists()
    assert world.run("check") == 1


@pytest.mark.parametrize("module_stays", [True, False])
def test_runtime_files_behind_a_dropped_directory_link_block_it(
    world, module_stays
):
    toml = world.put("modules/app/module.toml", 'link_dirs = ["config/app"]\n')
    world.put(".gitignore", "auth\n")
    assert world.run("install") == 0
    live = world.home / ".config/app"
    (live / "auth").write_text("token")
    toml.unlink()
    if not module_stays:
        (world.repo / "modules/app/link/config/app/conf").unlink()
    for _ in range(2):
        assert world.run("status") == 1
        assert world.run("install") == 1
        assert (live / "auth").read_text() == "token"
    (live / "auth").unlink()
    assert world.run("install") == 0
    assert not live.is_symlink()
    assert live.exists() == module_stays


def test_a_symlinked_directory_of_the_user_is_followed_and_kept(
    world, tmp_path
):
    outside = tmp_path / "outside"
    outside.mkdir()
    (world.home / ".config").mkdir()
    (world.home / ".config/app").symlink_to(outside)
    assert world.run("install") == 0
    assert (outside / "conf").is_symlink()
    (world.repo / "modules/app/link/config/app/conf").unlink()
    assert world.run("install") == 0
    assert list(outside.iterdir()) == []
    assert (world.home / ".config/app").is_symlink()


def test_a_damaged_record_is_replaced(world):
    world.run("install")
    record = world.home / ".local/state/dotfiles/links.json"
    record.write_text("{")
    assert world.run("status") == 1
    assert world.run("install") == 0
    assert world.run("status") == 0


def test_setup_goes_on_when_a_program_cannot_start(world):
    log = world.home / "log"
    world.put("modules/app/setup/a", "#!/nonexistent/interpreter\n", 0o755)
    world.put("modules/app/setup/b", f"#!/bin/sh\necho b >{log}\n", 0o755)
    assert world.run("install") == 1
    assert log.read_text() == "b\n"
