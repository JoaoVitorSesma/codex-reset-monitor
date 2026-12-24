import pytest

from scripts.check_title import valid_title


@pytest.mark.parametrize(
    "title",
    [
        "chore: update monitor state",
        "docs(contrib): explica a revisão",
        "feat!: muda a exportação",
        "fix(agenda)!: corrige a renovação",
        "perf(painel): reduz leituras repetidas",
    ],
)
def test_accepts_project_titles(title):
    assert valid_title(title)


@pytest.mark.parametrize(
    "title",
    [
        "Corrige a agenda",
        "wip: falta terminar",
        "fix(): corrige a renovação",
        "fix(agenda):sem espaço",
        "docs:  ",
        "docs: resumo\noutra linha",
    ],
)
def test_rejects_malformed_titles(title):
    assert not valid_title(title)
