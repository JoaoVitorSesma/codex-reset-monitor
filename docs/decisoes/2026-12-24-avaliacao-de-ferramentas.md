# Avaliação das ferramentas do Reset Monitor

**Revisão** 24/12/2026 · **Código de referência** PR nº 21

O monitor precisa coletar poucas fontes públicas a cada 15 minutos, avisar no Discord, preservar o histórico e gerar saídas que funcionem offline. O caminho de manutenção precisa funcionar no Windows e no Linux, sem exigir credenciais de produção para desenvolver ou testar.

## O que instalar para cada finalidade

| Finalidade | Necessário hoje | Opcional ou adiado |
| --- | --- | --- |
| Consultar um HTML já gerado ou importar a agenda | Navegador ou aplicativo compatível com iCalendar, respectivamente. | A pessoa que apenas consulta os arquivos dispensa o ambiente de desenvolvimento. |
| Gerar histórico e painel no computador | Python 3.12 e [dependências do projeto](../../requirements.txt). Requests faz HTTP, Beautiful Soup extrai HTML, python-dateutil interpreta datas e tzdata fornece os fusos no Windows. O navegador executa o JavaScript incluído no HTML. | A linha de status do Claude Code é opcional. Os modos locais dispensam Discord, serviços de nuvem, API paga e modelo de IA. |
| Desenvolver e testar | O mesmo ambiente, pytest e Node 24 com `node:test`. Hoje o pytest vem no arquivo de dependências e serve aos testes. | Codex Cloud, Claude Code e Ruff são opcionais. Bash é usado pelo script de preparo no Cloud e no CI. O Windows tem um atalho próprio. |
| Operar alertas automáticos como neste repositório | GitHub Actions executa o monitor e atualiza o estado público. O webhook entrega alertas ao Discord. | Cloudflare Worker é o relógio externo e KV guarda marcadores de deduplicação. O GitHub tem agendamento de reserva. Wrangler serve para administrar e publicar o Worker. [Guia de operação](../../cloudflare/README.md) |
| Criar site e app instalável | Proposta de reutilizar HTML, CSS e JavaScript com hospedagem HTTPS. IndexedDB para registros locais, manifesto para instalação e service worker para uso offline. | Adiar framework, servidor de contas e banco remoto. O site pode começar com importação local. [Instalação de PWA](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable) |
| Criar widget na tela inicial | Proposta de um app pequeno na plataforma escolhida, com Android App Widget ou extensão WidgetKit no iOS. | Um resumo local permite testar o widget antes da sincronização. Avaliar Flutter e a linguagem Dart apenas se manter um app próprio para os dois sistemas trouxer vantagem mensurável. [Dart](https://dart.dev/overview) · [Android](https://developer.android.com/develop/ui/views/appwidgets/overview) · [Apple](https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date) |

**Dot** é o agente da OpenAI citado no plano. Não há dependência de Dart nem de Flutter no repositório. A [avaliação dos agentes e das métricas](2026-12-24-integracoes-e-metricas.md) separa o que é possível consultar hoje das integrações propostas.

## Decisões desta rodada

| Área | Decisão e motivo | Quando rever |
| --- | --- | --- |
| Python | Manter o coletor em Python. A 3.12 segue como referência durante a transição e a 3.14 é a candidata inicial. A 3.12 recebe somente correções de segurança, com fim de suporte previsto para outubro de 2028. A 3.14 recebe correções gerais, com fim de suporte previsto para outubro de 2030. [Python Developer's Guide](https://devguide.python.org/versions/) | Promover a candidata quando Windows, Linux e Codex Cloud estiverem verificados. Comparar com a 3.15 se ela estiver disponível nesses mesmos ambientes. |
| Node e JavaScript | Manter Node 24 LTS para as verificações. O Worker usa o runtime do Cloudflare em produção e o painel roda no navegador. O Node 26 também é LTS e tem suporte previsto por mais um ano. A troca pode ser feita separadamente quando houver necessidade de suporte ou dependência. [Calendário oficial do Node.js](https://github.com/nodejs/Release/blob/main/schedule.json) | Testar Node 26 se a base do CI ou as ferramentas web passarem a exigir a troca. |
| HTTP, HTML e datas | Manter Requests, Beautiful Soup e python-dateutil. Os coletores já usam HTTP síncrono com limites de espera, extração de HTML e datas em formatos variados. Atualizar versões em PRs pequenos tem custo menor que reescrever as integrações para HTTPX ou trocar o parser. [Requests](https://pypi.org/project/requests/) · [Beautiful Soup](https://pypi.org/project/beautifulsoup4/) · [python-dateutil](https://pypi.org/project/python-dateutil/) | Revisar versão ou biblioteca com evidência de correção relevante, lentidão, limitação de compatibilidade ou falha num anúncio reproduzível. |
| Ambiente e dependências | Manter `venv`, `pip` e `requirements.txt` no fluxo principal. A lista fixa as dependências diretas e permite variar as transitivas. `uv` é candidato para ganhar um lockfile compartilhado entre plataformas. [Documentação do uv](https://docs.astral.sh/uv/concepts/projects/layout/) | Medir instabilidade ou tempo de instalação. Se houver benefício, experimentar `uv sync --locked` em Windows e Linux com uma única origem para as versões. |
| Qualidade e navegador | Manter pytest e `node:test`. Adotar Ruff como lint local opcional para Python. Playwright é candidato para automatizar o painel quando houver fluxo de importação ou publicação, começando por teclado, viewport móvel e download da agenda. [Ruff](https://docs.astral.sh/ruff/) · [Playwright](https://playwright.dev/docs/intro) | Avaliar lint obrigatório no CI em um PR próprio. Adotar testes de navegador quando os cenários acima fizerem parte do PR de interface. |
| Agendamento e avisos | Manter **Cloudflare Worker + GitHub Actions**. O cron externo opera a cada 15 minutos e permite alertar mesmo quando o GitHub falha. Usar só Actions simplificaria a operação e removeria essa cobertura externa. O GitHub documenta atrasos e descarte de agendamentos sob carga. Rodar a coleta inteira no Worker exigiria validar o runtime Python, seus pacotes e os limites do plano. [GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Limites de Workers](https://developers.cloudflare.com/workers/platform/limits/) | Medir tempo da hora prevista até o início e o término das rodadas, quantidade de atrasos e incidentes capturados pelo Worker. Comparar essas medidas com a meta de entrega que o projeto definir. |
| Estado público e KV | Manter JSON v2 no Git para exportação offline e KV para os marcadores do Worker. O volume de commits justifica medir retenção e custo de checkout. KV tem consistência eventual. Se o problema for concorrência nos marcadores, avaliar Durable Objects. Se for consulta ou retenção compartilhada do histórico, comparar D1 com exportação pública separada. SQLite local pode servir a uma execução em uma máquina com disco persistente. [Workers KV](https://developers.cloudflare.com/kv/concepts/how-kv-works/) · [D1](https://developers.cloudflare.com/d1/worker-api/) · [SQLite no Python](https://docs.python.org/3/library/sqlite3.html) | Testar replay, idempotência, migração e preservação dos UIDs se os dados precisarem mudar de lugar. Comparar o volume do Git em uma instalação de teste antes de migrar produção. |
| Interface e uso no Cloud | Manter o HTML offline com JavaScript e o modo privado no computador da pessoa. Usar o mesmo guia de manutenção pelo Codex Cloud e pelo Claude Code. Um build web com Vite ou framework ganha utilidade quando houver módulos compartilhados entre o HTML local e o site. [Codex Cloud](https://learn.chatgpt.com/docs/cloud) · [Instruções do Claude Code](https://code.claude.com/docs/en/memory) | Estudar a camada web junto com o primeiro fluxo publicado de importação, depois de validar a portabilidade dos registros locais. |

## O que foi medido

- O snapshot versionado de `state/alerts.json` no commit `ffb0c13e` tem **224.481 bytes**. De 1º de dezembro até essa referência, há **2.127 commits** com a mensagem `chore: update monitor state`. A contagem mede gravações automatizadas no histórico.
- No Windows com Node 24, Python 3.12.8 e Python 3.14.3 passaram a suíte de **81 testes Python e 29 testes Node**. A 3.14.3 foi testada em um ambiente separado com as dependências atuais, passou em `pip check` e gerou histórico e agenda offline. A comparação da candidata em Linux e no Codex Cloud continua pendente.
- Ruff 0.17.8 passou nas regras `E4,E7,E9,F` em `src/`, `tests/` e `scripts/`. A verificação de formatação com largura de 100 colunas indicou **22 de 26 arquivos Python** para reformatar. A adoção de um formatador merece um PR separado.
- A configuração consultada do GitHub permite squash, rebase e merge commit. O fluxo de contribuição já pode usar squash quando for adequado. Uma regra obrigatória exige considerar os dois fluxos de automação que publicam saídas em `main`.

Para repetir a medição do Git na mesma referência, execute

```powershell
git cat-file -s ffb0c13e:state/alerts.json
(git log ffb0c13e --since=2026-12-01 '--grep=^chore: update monitor state$' --format=%h | Measure-Object).Count
```

## Comparar as versões do Python

O [workflow de compatibilidade](../../.github/workflows/python-compatibility.yml) testa Python 3.12 e 3.14 com Node 24 no Linux e no Windows. Ele roda em PRs que alteram os caminhos indicados no workflow e pode ser iniciado em **Actions → Compatibilidade do Python → Run workflow** após o merge. Cada sistema compara os resultados das duas versões. A coleta em produção permanece em 3.12.

Para repetir no Codex Cloud, confirme que os dois interpretadores estão disponíveis. Use diretórios separados. O [preparo](../../scripts/setup-cloud.sh) imprime a versão efetiva e verifica as dependências instaladas. A [amostra](../../scripts/export_sample.py) usa um relógio fixo, quatro eventos fictícios e uma pasta temporária. Os resumos SHA-256 cobrem o HTML, a agenda JSON e os bytes do iCalendar, incluindo UIDs, alarmes e CRLF. Apenas os arquivos de texto HTML e JSON têm as quebras de linha normalizadas.

```bash
set -euo pipefail
node --version
for version in 3.12 3.14; do
  venv="build/compat-$version"
  bash scripts/setup-cloud.sh "$version" "$venv"
  "$venv/bin/python" scripts/check.py
  "$venv/bin/python" scripts/export_sample.py | tee "$venv/exports.txt"
done
diff -u build/compat-3.12/exports.txt build/compat-3.14/exports.txt
```

Registre as versões e o resultado no PR. Uma diferença exige revisar a saída afetada antes de propor a troca. A amostra cobre o fluxo público offline e não lê os dados do painel pessoal.

## Próximos experimentos

1. Repita a comparação no ambiente Cloud selecionado. Se passar nos três ambientes, proponha a troca de versão em PR próprio.
2. Use Ruff localmente com `E4,E7,E9,F`. Antes de tornar o lint obrigatório, valide a instalação da ferramenta no CI e no Codex Cloud. Avalie formatação separadamente para manter cada diff legível.
3. Revise as versões fixadas das bibliotecas e dos Actions por grupos pequenos. Avalie Dependabot para propor essas atualizações sem misturá-las com mudanças de comportamento. [Dependabot](https://docs.github.com/en/code-security/dependabot/dependabot-version-updates/configuring-dependabot-version-updates)
4. Decida como aplicar a regra de PR no GitHub depois de conferir o monitor e o heartbeat. Em operação, os dois precisam gravar arquivos públicos em `main`.

O [plano inicial](../plans/2026-12-24-governanca-e-revisao-tecnica.md) lista os critérios de conclusão. A revisão desta rodada recomenda manter o agendamento, o estado e os runtimes de produção durante os experimentos.
