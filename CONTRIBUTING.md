# Contribuir para o Reset Monitor

O [README](README.md) explica como usar o monitor e preparar o ambiente. O [guia de arquitetura](docs/arquitetura.md) ajuda a localizar o código. O [AGENTS.md](AGENTS.md) registra as regras de domínio que valem para qualquer contribuição.

## Antes de alterar

1. Descreva o resultado esperado em uma frase e identifique uma situação que deve continuar funcionando.
2. Confira a branch e as alterações locais com `git status --short --branch`. Leia o teste mais próximo, o trecho que ele executa e quem chama esse trecho. O [roteiro por área](docs/arquitetura.md#onde-investigar-uma-mudança) indica por onde começar.
3. Para corrigir um erro, reproduza-o com dados fictícios. Registre no teste a consequência observável, como a quantidade de avisos enviados ou o conteúdo preservado após uma falha.

## Escrever código

- Use UTF-8, quatro espaços em Python e dois em JavaScript, HTML, CSS e YAML. O [EditorConfig](.editorconfig) registra as convenções de edição. Siga o estilo do trecho alterado e deixe reformatações amplas em commits próprios.
- Em Python, use `snake_case` para módulos, funções e variáveis, `PascalCase` para classes e `UPPER_CASE` para constantes. Agrupe imports da biblioteca padrão, de terceiros e do projeto. Use tipos nas interfaces novas e comentários para explicar decisões que o código sozinho não mostra. [PEP 8](https://peps.python.org/pep-0008/)
- Em JavaScript, use módulos ES onde o código já está modularizado, `const` por padrão e `let` quando houver reatribuição. Use `camelCase` para variáveis e funções. Mantenha cálculos, armazenamento e acesso ao DOM em funções distintas quando cada um precisar evoluir ou ser testado separadamente.
- Use inglês em identificadores e português do Brasil em documentação, ajuda e textos visíveis. Preserve o texto em inglês nas amostras de anúncios e o vocabulário público definido em `src/notifications.py`.
- Mantenha chamadas de rede nas integrações e regras testáveis sem rede. Reutilize funções de data, classificação e apresentação. Prefira adicionar um módulo quando houver uma responsabilidade concreta ou uma dependência que precise ser isolada.
- Indique unidades no nome quando houver risco de confusão, como `timeout_seconds` e `nowMs`. Preserve os nomes de campos já publicados. Diferencie valores ausentes, zero real e leitura vencida.
- Trate uma falha onde for possível decidir entre repetir, descartar uma entrada inválida ou interromper a operação. Registre somente contexto seguro, como nome da fonte e categoria do erro. Teste o efeito na próxima execução.

Para verificar código Python com o Ruff instalado, rode o lint local a partir da raiz. O [ruff.toml](ruff.toml) define as regras adotadas. [Instalação do Ruff](https://docs.astral.sh/ruff/installation/)

```sh
ruff check src tests scripts
```

## Atualizar GitHub Actions

Use o SHA completo do commit e anote a versão em comentário na mesma linha. Confira o repositório oficial da Action, o destino da tag, a assinatura do commit e as notas da versão. Atualize todas as referências da mesma Action no mesmo PR. O [teste de referências](tests/test_action_pins.py) verifica o formato usado nos workflows do projeto. A revisão confirma a procedência do commit. [Guia de segurança do GitHub](https://docs.github.com/en/actions/reference/security/secure-use)

Mantenha `persist-credentials: false` nas tarefas que apenas leem o repositório. O monitor e o heartbeat usam as credenciais do checkout para publicar o estado. Após o merge, confira o próximo ciclo de cada workflow alterado.

## Documentar o código

Escreva novas explicações em português do Brasil. Use uma docstring em Python ou um comentário JSDoc em JavaScript quando a assinatura deixar dúvidas sobre o resultado, as unidades, a alteração dos argumentos ou o comportamento em caso de erro. Comece com uma frase curta. Explique uma decisão delicada junto ao trecho que depende dela. Evite repetir a assinatura ou traduzir código linha por linha. [Convenções de docstrings](https://peps.python.org/pep-0257/)

| Situação | O que precisa ficar explícito | Exemplo no projeto |
| --- | --- | --- |
| Retorno com vários indicadores | Significado, ordem e um caso que diferencia os indicadores | [`merge_signal_into_event`](src/events.py) |
| Gravação e falha | Qual objeto muda e qual informação sobrevive ao erro | [`save_state`](src/state_store.py) e [teste de interrupção](tests/test_state_store.py) |
| Agregação de métricas | Período, fuso, unidade e limites da amostra | [`local_usage`](src/personal/usage.py) |
| Entrega assíncrona | Resultado sem ação e efeito de uma tentativa frustrada | [`maybeSendRecovery`](cloudflare/watchdog.js) |

## Organizar o projeto

- Use o módulo indicado pelo [mapa](docs/arquitetura.md). Coloque os testes da mudança ao lado dos testes da mesma responsabilidade em `tests/`, ou em `cloudflare/` para o Worker. Use casos simulados que possam ser compartilhados.
- Atualize o README ao mudar um comando, uma opção ou um fluxo de uso. Use `docs/plans/` para planos de execução e `docs/decisoes/` para escolhas duráveis. Registre a motivação, as alternativas, a evidência e o gatilho de revisão.
- Trate `state/` como saída pública da automação. Históricos pessoais e arquivos locais de execução ficam fora do Git. Coloque novas regras de domínio no AGENTS.md para que Codex e Claude Code usem o mesmo contexto.

## Testar e medir

- Use `tests/test_*.py` para Python, `tests/*.test.mjs` para cálculos do painel e `cloudflare/*.test.js` para o Worker. A [verificação comum](scripts/check.py) inclui subpastas. Dê ao teste um nome que identifique o cenário e o resultado esperado.
- Fixe a hora no módulo que faz a comparação, use `tmp_path` para arquivos e simule HTTP e Discord. Ao mudar uma regra de anúncio, inclua um exemplo válido e um caso parecido que deve ser ignorado. Ao mudar a persistência, teste também a reabertura do arquivo.
- Durante a edição, rode a suíte da área. Antes da revisão, rode `python scripts/check.py` na raiz. O comando cobre os testes Python e Node, a sintaxe da entrada do Worker e espaços indevidos nas alterações locais, inclusive as preparadas para commit. Use as [verificações manuais](AGENTS.md#validação) se houver interface ou mudança operacional.

Para investigar testes lentos, rode `python -m pytest -q --durations=5`. Para um PR de desempenho, compare a versão anterior e a nova na mesma máquina, com as mesmas versões, entradas fictícias e relógio. Repita a medição e informe o número de execuções e a mediana. Confira também se os resultados continuam iguais.

| Área | Medida útil | Resultado a preservar |
| --- | --- | --- |
| Coleta | Requisições por fonte e duração da rodada com HTTP simulado | Mesmos eventos e avisos, inclusive quando uma fonte falha |
| Painel | Tempo de leitura para um volume informado de arquivos e registros | Totais por dia, deduplicação e privacidade |
| Histórico e agenda | Tempo de geração e tamanho em bytes para o mesmo conjunto de eventos | Mesmos horários, UIDs e alarmes |

## Fazer commits parciais

Crie uma branch a partir de `main` atualizada. Use `feat/` para funcionalidades, `fix/` para correções e `chore/` para manutenção ou documentação. Se o trabalho depender de outro PR, indique essa dependência e qual branch serviu de base.

Faça um commit quando concluir uma unidade que pode ser revisada e, se necessário, revertida por si só. Um plano pode ser um commit. Uma mudança de comportamento deve levar junto a cobertura que demonstra esse comportamento. Antes de cada commit, confira o diff preparado com `git diff --cached` e rode a verificação pertinente. Use `python scripts/check.py` antes de considerar o PR pronto.

Prepare somente os arquivos ou trechos desse objetivo com `git add -- caminho` ou `git add -p`. Separe mudanças de formatação, atualização de dependências e alteração de regras de negócio quando tiverem motivos de reversão diferentes. Se a documentação explica o novo comportamento, mantenha-a no mesmo commit da mudança.

Depois do `git add`, execute `python -I scripts/check_secrets.py`. O CI usa a [mesma verificação](scripts/check_secrets.py) para bloquear arquivos locais e padrões conhecidos de credenciais. Ela examina a versão preparada no índice, inclusive nos modelos `.env.example` e `.dev.vars.sample`. O código 1 indica um bloqueio e o 2 indica uma falha na verificação. Revise os arquivos localmente com `git diff --cached --name-only`. Se uma credencial tiver sido exposta, revogue-a e substitua-a. Uma verificação limpa ainda exige revisar o diff.

Use Conventional Commits nos commits novos e no título do PR. O formato é `tipo(escopo): descrição`. O escopo é opcional e identifica a área, como `agenda`, `estado` ou `cloudflare`. Escreva a descrição em português, com um verbo de ação. Use o corpo para explicar o motivo ou a migração. Marque incompatibilidades com `!` no cabeçalho ou um rodapé `BREAKING CHANGE:` com instruções para quem depende do comportamento anterior. [Conventional Commits 1.0.0](https://www.conventionalcommits.org/pt-br/v1.0.0/)

| Tipo | Quando usar | Exemplo |
| --- | --- | --- |
| `feat` | Nova capacidade | `feat(agenda): exporta prazos de resgate` |
| `fix` | Correção de comportamento | `fix(estado): preserva alertas após falha de escrita` |
| `docs` | Guia, plano ou decisão | `docs(contrib): define o fluxo de revisão` |
| `refactor` | Mudança de estrutura com o mesmo contrato | `refactor(fontes): isola a extração de anúncios` |
| `perf` | Ganho de desempenho medido | `perf(painel): elimina uma segunda leitura das sessões` |
| `style` | Formatação sem alteração de comportamento | `style(fontes): uniformiza a indentação` |
| `test` | Cobertura, fixtures ou infraestrutura de teste | `test(agenda): cobre vencimento na virada do ano` |
| `ci` | Fluxo de integração contínua | `ci(testes): verifica a versão candidata do Python` |
| `build` | Dependências ou ferramentas de compilação | `build(deps): atualiza o analisador de HTML` |
| `chore` | Outra manutenção | `chore(repo): atualiza arquivos ignorados` |
| `revert` | Reversão de mudança anterior | `revert(agenda): restaura o formato de exportação` |

O [CI](.github/workflows/tests.yml) verifica o título de PRs para `main` ao abrir, editar, reabrir ou enviar commits. Para conferir um título ou a primeira linha de um commit antes de enviar, rode o mesmo [validador](scripts/check_title.py).

```sh
python scripts/check_title.py "fix(agenda): evita lembrete duplicado"
```

A validação cobre os tipos da tabela em minúsculas, escopo opcional sem espaços, `!` opcional e descrição em uma linha após `: `. A revisão confere se o texto descreve a mudança e se há instruções de migração. Os commits individuais ficam sob revisão local. Os commits automáticos de estado e heartbeat continuam no fluxo de `push`.

## Abrir e concluir um PR

1. Abra um **rascunho** quando houver commits para compartilhar e a implementação, a validação ou uma decisão ainda estiver aberta. Abra um PR **pronto para revisão** se o objetivo estiver atendido, o diff puder ser revisado e as verificações tiverem passado.
2. Use o [modelo de PR](.github/pull_request_template.md). Explique o motivo, a mudança perceptível e como verificá-la. Registre limitações, migração, alterações operacionais ou reversão quando se aplicarem.
3. Use um PR por objetivo. Mantenha commits intermediários compreensíveis e agrupe trabalhos com ciclos de revisão diferentes em PRs separados. Conclua a revisão com o CI verde e dúvidas relevantes resolvidas. Ao usar squash, use o título convencional do PR no commit final. [GitHub Docs sobre squash](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/configuring-commit-squashing-for-pull-requests)
4. Após o merge, remova a branch se o último commit dela estiver incorporado e não houver outro trabalho usando a referência.

Os fluxos de coleta e heartbeat gravam saídas públicas diretamente em `main`. Mudanças em proteção de branch, permissões de automação ou regras de merge precisam considerar esses dois fluxos.

## Revisar uma mudança

Comece pelo comportamento esperado e leia o teste junto com o código. Verifique o caminho de falha e o que acontece na rodada seguinte. Para mudanças em dados, confira a leitura de registros antigos e as saídas públicas. Para mudanças de desempenho, confira a medição e a equivalência do resultado.

Ao apontar um problema, indique arquivo e função, cenário reproduzível, resultado observado e consequência. Marque como bloqueio uma regressão demonstrável, exposição de dados ou risco de perda de estado. Separe sugestões de legibilidade e dúvidas que ainda precisam de evidência. Registre riscos fora do escopo no plano correspondente.

## Exemplo de uma correção

Para impedir um alarme duplicado, crie `fix/alarme-duplicado`, acompanhe o fluxo de agenda a partir de `tests/test_agenda.py` e cubra o caso com relógio fixo. Use `fix(agenda): evita lembrete duplicado no mesmo intervalo` para o commit e para o título do PR. Informe no PR o cenário reproduzido, a verificação executada e o comportamento de registros anteriores.
