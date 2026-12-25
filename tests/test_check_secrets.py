import subprocess
from pathlib import Path

import pytest

from scripts import check_secrets


@pytest.fixture
def repo(tmp_path_factory):
    # O Git para Windows também precisa de espaço no caminho para .git/objects.
    root = tmp_path_factory.mktemp("git")
    subprocess.run(["git", "init", "-q", "--template="], cwd=root, check=True)
    return root


def stage(root: Path, name: str, contents: bytes = b"example\n") -> Path:
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(contents)
    subprocess.run(["git", "add", "-f", "--", name], cwd=root, check=True)
    return path


def test_templates_are_allowed_but_only_staged_content_is_checked(repo):
    for name in (".env.example", "exemplo/.dev.vars.sample", "manual.txt"):
        stage(repo, name)
    (repo / "manual.txt").write_bytes(b"ghp_" + b"x" * 30)
    assert check_secrets.main(repo) == 0


@pytest.mark.parametrize("name", [
    "build/privado/.env.example", ".wrangler/local", ".venv/pyvenv.cfg",
    "local/.dev.vars.prod", ".env.local", ".claude/settings.local.json",
    "docs/reset-monitor-anotacoes-2026-12-25 (1).json",
    "arquivos/reset-monitor-uso-2026-12-25.json",
])
def test_private_paths_are_blocked_even_when_the_filename_is_a_template(name):
    assert check_secrets.is_private(name.encode())


def test_rejects_private_files_without_logging_names(repo, capsys):
    name = "pasta com espaço/ação.KEY"
    stage(repo, name)
    assert check_secrets.main(repo) == 1
    log = capsys.readouterr()
    assert "Arquivo" in log.err
    assert name not in log.err + log.out


@pytest.mark.parametrize("kind", [b"manual", b"usage"])
def test_renamed_private_backup_is_blocked_without_logging_contents(repo, capsys, kind):
    stage(repo, "example.json", b'{"format": "reset-monitor:' + kind + b'", "entries":["PRIVATE"]}')
    assert check_secrets.main(repo) == 1
    log = capsys.readouterr()
    assert "PRIVATE" not in log.err + log.out


@pytest.mark.parametrize("prefix", [
    b"ghp_", b"\x00github_pat_", b"https://discord.com/api/webhooks/123/",
    b"https://discord.com/api/v10/webhooks/123/",
])
def test_checks_index_even_after_worktree_is_cleaned(repo, prefix, capsys):
    value = prefix + b"x" * 32
    staged = stage(repo, ".env.example", value)
    staged.write_bytes(b"clean")
    assert check_secrets.main(repo) == 1
    log = capsys.readouterr()
    assert "credencial" in log.err
    assert "x" * 32 not in log.err + log.out


@pytest.mark.parametrize(("failed_command", "code"), [("ls-files", 128), ("grep", 2), ("grep", 1)])
def test_git_errors_are_not_a_clean_result(monkeypatch, tmp_path, capsys, failed_command, code):
    def run(args, **kwargs):
        if args[1] == failed_command:
            diagnostic = b"private diagnostic" if code == 1 else b""
            return subprocess.CompletedProcess(args, code, b"", diagnostic)
        assert args[1] == "ls-files"
        return subprocess.CompletedProcess(args, 0, b"clean.txt\x00", b"")

    monkeypatch.setattr(subprocess, "run", run)
    assert check_secrets.main(tmp_path) == 2
    log = capsys.readouterr()
    assert "private diagnostic" not in log.err + log.out
