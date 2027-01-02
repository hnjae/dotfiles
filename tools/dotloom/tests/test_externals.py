# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2027 KIM Hyunjae

"""Fetch from an upstream repository that Git reaches through insteadOf."""

import os
import subprocess

import pytest
from dotloom.cli import main
from dotloom.externals.manifest import read_externals
from dotloom.externals.store import Store

URL = "https://example.test/up.git"


class World:
    def __init__(self, root):
        self.repo = root / "repo"
        self.repo.mkdir(parents=True)
        (self.repo / "hosts.toml").write_text('pc = ["desktop"]\n')
        subprocess.run(["git", "init", "--quiet"], cwd=self.repo, check=True)
        self.upstream = root / "up.git"
        self.store = Store(root / "store")
        self.upstream.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        self.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.git("config", "uploadpack.allowFilter", "true")
        self.first = self.commit({"a.txt": "one", "dir/b.txt": "b"})

    def git(self, *args):
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.test")
        command = ["git", *identity, *args]
        return subprocess.run(
            command,
            cwd=self.upstream,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, files, *tags):
        for name, text in files.items():
            path = self.upstream / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.git("add", ".")
        self.git("commit", "--quiet", "--message=x")
        for tag in tags:
            self.git("tag", "--annotate", "--message=x", tag)
        return self.git("rev-parse", "HEAD")

    def manifest(self, text, name="modules/app/external.toml"):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def pin(self, commit, links='{ "a.txt" = "config/a" }', extra=""):
        return self.manifest(
            f'[item]\nurl = "{URL}"\ncommit = "{commit}"\n'
            f"links = {links}\n{extra}"
        )

    def install(self):
        externals, problems = read_externals(self.repo)
        assert not problems
        with self.store.lock():
            fetched, failed = self.store.install(externals)
        return [str(x) for x in fetched], [str(x) for x in failed]


@pytest.fixture
def world(tmp_path, monkeypatch):
    # Hooks run the tests with GIT_DIR set to the outer repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".gitconfig").write_text(
        f'[url "file://{tmp_path}/"]\n\tinsteadOf = https://example.test/\n'
    )
    return World(tmp_path)


def files(directory):
    return sorted(
        str(path.relative_to(directory))
        for path in directory.rglob("*")
        if path.is_file()
    )


def test_only_the_listed_files_are_fetched_and_only_once(world):
    world.pin(world.first)
    assert world.install() == (["app/item"], [])
    item = world.store.root / "app/item"
    assert files(item.resolve()) == ["a.txt"]
    world.upstream.rename(world.upstream.with_name("offline"))
    assert world.install() == ([], [])


def test_a_dot_fetches_the_whole_tree_without_git_data(world):
    world.pin(world.first, links='{ "." = "config/app" }')
    assert world.install() == (["app/item"], [])
    tree = (world.store.root / "app/item").resolve()
    assert files(tree) == ["a.txt", "dir/b.txt"]
    assert not (tree / ".git").exists()


def test_user_settings_do_not_change_the_content(world, tmp_path):
    with (tmp_path / ".gitconfig").open("a") as config:
        config.write("[core]\n\tautocrlf = true\n")
    world.pin(world.commit({"a.txt": "one\ntwo\n"}))
    assert world.install() == (["app/item"], [])
    content = (world.store.root / "app/item/a.txt").read_bytes()
    assert content == b"one\ntwo\n"


def test_a_new_pin_replaces_the_tree_and_an_old_commit_stays_reachable(world):
    world.pin(world.first)
    world.install()
    second = world.commit({"a.txt": "two"})
    item = world.store.root / "app/item/a.txt"
    for commit, text in ((second, "two"), (world.first, "one")):
        world.pin(commit)
        assert world.install() == (["app/item"], [])
        assert item.read_text() == text
        assert len(list(world.store.trees.iterdir())) == 1


@pytest.mark.parametrize(
    ("commit", "links"),
    [("0" * 40, '{ "a.txt" = "x" }'), ("", '{ "missing" = "x" }')],
)
def test_a_failed_fetch_keeps_the_old_version(world, commit, links):
    world.pin(world.first)
    world.install()
    world.pin(commit or world.commit({"a.txt": "two"}), links=links)
    assert world.install() == ([], ["app/item"])
    assert (world.store.root / "app/item/a.txt").read_text() == "one"
    assert len(list(world.store.trees.iterdir())) == 1


def test_one_failure_does_not_stop_the_others(world):
    world.pin("0" * 40)
    world.manifest(
        f'[good]\nurl = "{URL}"\ncommit = "{world.first}"\n'
        'links = { "a.txt" = "config/a" }\n',
        "modules/other/external@desktop.toml",
    )
    assert world.install() == (["other/good"], ["app/item"])


def test_a_dropped_item_is_removed(world):
    manifest = world.pin(world.first)
    world.install()
    manifest.unlink()
    assert world.install() == ([], [])
    assert not (world.store.root / "app").exists()
    assert not list(world.store.trees.iterdir())


def test_a_link_that_leaves_the_fetched_tree_is_refused(world):
    (world.upstream / "out").symlink_to("/etc/passwd")
    world.pin(world.commit({}), links='{ "out" = "config/a" }')
    assert world.install() == ([], ["app/item"])


def test_update_pins_the_newest_version_tag(world):
    second = world.commit({"a.txt": "two"}, "v1.9.0", "nightly")
    newest = world.commit({"a.txt": "three"}, "v1.10.0")
    world.commit({"a.txt": "four"}, "v2.0.0-rc1")
    manifest = world.pin(second, extra="# kept\n")
    before = manifest.read_text()
    assert main(world.repo, ["update"]) == 0
    assert manifest.read_text() == before.replace(second, newest)


def test_update_follows_a_branch_and_changes_only_the_named_item(world):
    def table(name):
        return (
            f'[{name}]\nurl = "{URL}"\ncommit = "{world.first}"\n'
            f'branch = "main"\nlinks = {{ "a.txt" = "config/{name}" }}\n'
        )

    manifest = world.manifest(table("one") + table("two"))
    head = world.commit({"a.txt": "two"})
    assert main(world.repo, ["update", "app/two"]) == 0
    commits = {
        item.name: item.commit for item in read_externals(world.repo)[0]
    }
    assert commits == {"one": world.first, "two": head}
    assert manifest.read_text().startswith(table("one"))


def test_update_reports_what_it_cannot_find(world):
    manifest = world.pin(world.first)
    before = manifest.read_text()
    assert main(world.repo, ["update"]) == 1
    assert main(world.repo, ["update", "app/none"]) == 2
    assert manifest.read_text() == before


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("https://", "http://"),
        ("commit", "hash"),
        ('"a.txt"', '"../a.txt"'),
        ('"a.txt"', '"/a.txt"'),
        ('{ "a.txt" = "config/a" }', "{}"),
        ('{ "a.txt" = "config/a" }', '["a.txt"]'),
        ("[item]", '["item.x"]'),
        ("[item]", "[item"),
        ('commit = "', 'branch = ""\ncommit = "'),
        ('commit = "', 'commit = "abc'),
    ],
)
def test_check_rejects_an_invalid_manifest(world, old, new):
    manifest = world.pin(world.first)
    assert main(world.repo, ["check"]) == 0
    manifest.write_text(manifest.read_text().replace(old, new, 1))
    assert main(world.repo, ["check"]) == 1


def test_check_rejects_a_misnamed_manifest_and_a_second_definition(world):
    text = world.pin(world.first).read_text()
    for name in ("externals.toml", "external@desktop.toml"):
        other = world.manifest(text, f"modules/app/{name}")
        assert main(world.repo, ["check"]) == 1
        other.unlink()
    assert main(world.repo, ["check"]) == 0
