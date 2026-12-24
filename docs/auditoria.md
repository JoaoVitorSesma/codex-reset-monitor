# Auditoria de dependências Python

O [workflow](../.github/workflows/dependency-audit.yml) consulta o PyPI às quartas-feiras às 04h34 UTC, em PRs e envios à `main` que alteram a lista de pacotes ou o próprio workflow. Para uma consulta avulsa, selecione **Actions → Auditoria de dependências → Run workflow**. A consulta depende da rede e fica fora dos [testes offline](../scripts/check.py).

Python 3.12 resolve [requirements.txt](../requirements.txt) em Linux e Windows. As plataformas podem escolher dependências transitivas diferentes. Por exemplo, `tzdata` só é solicitado no Windows. O auditor aceita apenas distribuições binárias e usa um token de leitura sem acesso aos segredos do monitor.

## Reproduzir uma consulta

Na raiz, ative um ambiente virtual separado do monitor e execute os comandos abaixo. Defina a variável de ambiente `PIP_ONLY_BINARY` como `:all:` para usar a mesma restrição do CI.

```sh
python -m pip install pip-audit==2.10.1
python -m pip_audit --strict -r requirements.txt
```

## Investigar uma falha

1. Confira a etapa e a plataforma afetadas. Uma falha de rede ou de resolução deixa a auditoria inconclusiva. Corrija a causa e repita a consulta.
2. Para um aviso, registre no PR o pacote, a versão resolvida, o identificador, as condições necessárias e a correção disponível. Confira também quem depende do pacote.
3. Teste a atualização em ambiente isolado. Rode `python scripts/check.py`, repita a auditoria nas duas plataformas e confira a execução seguinte do monitor. Sem versão corrigida, documente o risco e a mitigação antes de aprovar a mudança.

O [pip-audit](https://github.com/pypa/pip-audit) consulta avisos conhecidos para as versões resolvidas naquele momento. A tarefa não aplica correções automáticas e não altera o estado do monitor.
