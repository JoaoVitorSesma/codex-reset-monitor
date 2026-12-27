# Reset Monitor · Codex e Claude

Monitor de anúncios públicos sobre resets extraordinários, promoções e alterações nos limites de uso. Envia alertas pelo Discord e gera histórico e agenda. O painel privado opcional cruza esses horários com métricas locais do Codex, Claude Code e registros manuais. Funciona sem login do monitor, API paga ou LLM.

| Se você quer… | Comece aqui |
| --- | --- |
| Ver percentuais de uso, saldo e próximos prazos | [Meu uso](#meu-uso) |
| Saber quais agentes e modelos podem informar o consumo | [Agentes e métricas por modelo](#agentes-e-métricas-por-modelo) |
| Consultar anúncios públicos de Codex e Claude | [Abrir o histórico](#abrir-o-histórico) |
| Importar os prazos para o celular | [Calendário e lembretes](#calendário-e-lembretes) |
| Configurar ou operar o monitor | [Operação](#operação) |
| Localizar código ou preparar uma contribuição | [Arquitetura](docs/arquitetura.md) e [guia de contribuição](CONTRIBUTING.md) |
| Fazer alterações pelo Codex Cloud ou Claude Code | [Desenvolvimento](#desenvolvimento) |
| Entender a evolução para site, app e widget | [O que está planejado](#site-app-e-widget) |

## Como ler um aviso

A primeira linha informa o produto, o que ocorreu e a próxima ação. No anúncio original, o título do bloco abre a fonte. O horário vem em Brasília. Uma previsão continua identificada como previsão mesmo após o horário anunciado.

| Sinal | Cor | O que fazer |
| --- | --- | --- |
| ✅ Reset confirmado | Verde | A renovação é automática. Confira o saldo se necessário. |
| ⏳ Reset previsto | Amarelo | Aguarde a confirmação. |
| ✋ Resgate manual | Roxo | Abra Configurações → Uso e confira a validade antes de resgatar. |
| 🎁 Promoção de uso | Rosa | Confira o benefício, os planos e o período na fonte. |
| 📊 Mudança de limite | Azul | Confira o que mudou no seu plano. |

Por exemplo, `⏳ Codex · Reset previsto · Aguarde a confirmação · Planos pagos` e `✋ Claude · Resgate manual · Confira em Configurações → Uso · Contas elegíveis` indicam ações diferentes mesmo sem cor. Uma promoção com uso extra e um resgate independente pode gerar dois avisos.

Avisos técnicos começam com **Monitor** ou **Reset Monitor**. Laranja indica cobertura parcial, tons de vermelho e marrom sinalizam problemas de execução ou agendamento, ciano indica recuperação e cinza identifica testes.

## Abrir o histórico

Use Python 3.12 na raiz do projeto. No Windows com PowerShell, execute

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe src/run_monitor.py --viewer --refresh
```

No Linux ou macOS, crie o ambiente com `python3.12 -m venv .venv` e substitua `.\.venv\Scripts\python.exe` por `.venv/bin/python`.

Abra **`build/historico.html`** no navegador. Selecione **Claude**, **Codex** ou **Todos** e filtre pelo tipo de evento. Clique na linha para ver horários e abrir o anúncio original.

- `--viewer` lê apenas [o histórico versionado](state/alerts.json). Em um clone anterior à inclusão do Claude, essa cópia pode ter só Codex.
- `--viewer --refresh` também consulta as fontes públicas em memória. A página mostra a coleta mais recente e indica fontes indisponíveis. Repita o comando para atualizar a cópia.
- Os dois modos funcionam sem webhook. Nenhum envia mensagens ou altera o estado do monitor. O HTML funciona offline, exceto pelos links externos.

**Data da fonte** pode representar a publicação, a última atualização do artigo ou o registro disponível no rastreador. **Detectado pelo monitor** mostra quando o evento foi visto pela primeira vez. O horário efetivo do reset só aparece se houver evidência. A página usa o fuso `America/Sao_Paulo` e preserva datas de calendário quando a fonte omite o horário.

## O que entra no monitor

| Produto | Fontes | Critérios |
| --- | --- | --- |
| Codex | [Ajuda da OpenAI](https://help.openai.com/en/articles/20001498-how-banked-codex-resets-work), [Comunidade](https://community.openai.com/), [Will Codex Reset](https://willcodexresets.com/) e [ResetNote](https://codexreset.postharness.com/en/) | Declarações diretas, anúncios atribuídos à equipe e histórico de resets. Os dois rastreadores são fontes secundárias. |
| Claude | [Claude Status](https://status.claude.com/api/v2/incidents.json), [Changelog](https://claude.com/changelog), [Conta](https://support.claude.com/en/collections/9811145-account-management) e [Uso e limites](https://support.claude.com/en/collections/18031876-usage-and-limits) | Atualizações explícitas sobre resets, mudanças de limites e artigos de ofertas descobertos nas coleções de ajuda. |

O [RSS do ResetNote](https://codexreset.postharness.com/en/rss.xml) complementa os anúncios recentes com registros revisados manualmente. A publicação pode atrasar. Quando o anúncio ainda está em verificação, o aviso indica **Reset previsto**. Se a fonte atribuir à equipe uma liberação já avançada, o Discord avisa **Reset em andamento · Confira seu saldo**. Esses dois avisos só consideram publicações das últimas 48 horas. O monitor exige evidência de conclusão na descrição antes de confirmar um reset automático. O horário de publicação não comprova quando o saldo foi renovado. Consulte a [decisão sobre a troca de fonte](docs/decisoes/2026-12-25-fonte-codex.md).

Quando o Will Codex Reset exibe uma previsão oficial com prazo e fuso, o Discord indica **Até** antes do horário de Brasília. A agenda usa esse prazo para o lembrete da última hora. Se o ResetNote já anunciou o mesmo reset, o monitor completa o horário sem repetir o aviso. A confirmação pode chegar antes do prazo e cancela o lembrete pendente.

Uma publicação pode confirmar um reset depois do prazo e anunciar outro para o dia seguinte. O monitor usa o identificador do arquivo do Will Codex Reset para atualizar a previsão anterior. Se a conclusão for específica de um plano, o aviso indica o público, como em **✅ Codex · Reset confirmado · Sem ação manual · Plus**.

Se faltar o quadro de previsão, o monitor também procura na publicação citada um prazo explícito para outro reset no dia seguinte. O identificador da publicação vincula esse prazo à nova previsão do ResetNote. O monitor interpreta “amanhã” no horário do Pacífico e exibe o prazo em Brasília. O Discord envia o lembrete na primeira coleta bem-sucedida da última hora, desde que a previsão continue aberta e o anúncio já tenha sido enviado antes dessa janela.

Os coletores aceitam até três redirecionamentos por consulta, sempre por HTTPS no domínio da fonte. Se uma fonte mudar de domínio, confira o endereço oficial antes de atualizar a lista permitida. Falhas de coleta registram uma categoria de erro ou código HTTP.

As regras interpretam textos em inglês. Perguntas, definições, resolução genérica de incidentes e janelas recorrentes de uso são filtradas. A cobertura depende das fontes e da linguagem dos anúncios. Uma campanha publicada apenas nas redes sociais pode passar despercebida. A classificação de um anúncio público não comprova a elegibilidade da sua conta.

Para consultar o saldo pessoal e o próximo reset individual do Claude, use [Configurações → Uso](https://claude.ai/settings/usage). Veja também a [orientação oficial de resgate](https://support.claude.com/en/articles/17007452-what-is-a-limit-reset). A automação pública não acessa os arquivos pessoais.

## Site com importação local

Para testar uma instalação própria, atualize o estado público do projeto, ative o ambiente Python e execute na raiz

```sh
python src/run_monitor.py --site
python -m http.server 8000 --bind 127.0.0.1 --directory build/site
```

Abra [o site local](http://127.0.0.1:8000/). A geração usa o histórico público disponível e funciona sem webhook, coleta ou acesso às sessões pessoais. Repita o primeiro comando para incorporar novas coletas. O site contém uma cópia da agenda e do histórico do momento da geração.

1. Em um perfil novo, escolha **Começar vazio** para registrar o uso manualmente ou abra **Importar meus dados**. Use HTTPS ou um servidor local. Abrir o arquivo do site diretamente bloqueia a importação.
2. No [painel privado](#meu-uso), baixe as cópias desejadas. No site, use **Anotações e gastos** ou **Métricas e preferências**. Selecione o JSON correspondente de até 5 MiB. Cada arquivo tem sua própria prévia e confirmação.
3. Confira as versões em conflito e o que será substituído. Baixe uma cópia anterior se necessário. Cancele para sair sem gravar ou confirme e confira os totais após recarregar.

O site salva os dados no IndexedDB do navegador. A importação funciona sem enviar o arquivo ao servidor. Pessoas com acesso ao mesmo perfil podem ver esses dados. Antes de limpar os dados do site ou mudar de endereço, baixe as cópias. Os arquivos não têm criptografia.

**Publicação.** Use uma origem HTTPS exclusiva e publique somente `build/site/`. Nunca exponha a raiz do projeto, `build/` ou `build/privado/`. Confira os cabeçalhos e os [limites de privacidade do site](docs/decisoes/2026-12-25-importacao-site.md) antes de disponibilizar a instalação. A geração não publica o site nem altera o Worker.

## Meu uso

Após instalar as dependências, execute na raiz e abra **`build/privado/uso.html`**.

```powershell
.\.venv\Scripts\python.exe src/run_monitor.py --personal --refresh
```

No Windows, dê dois cliques em **`abrir-painel.cmd`** para atualizar as métricas locais e abrir o painel. O atalho usa `--personal` sem rede. Para conferir anúncios novos também, use `.\abrir-painel.cmd --refresh`. O painel é uma fotografia da última geração. A contagem regressiva avança a cada minuto. Execute de novo para incorporar novas leituras e recarregue a página se já estiver aberta.

| Aba | Dados disponíveis |
| --- | --- |
| Codex | Percentuais e próxima renovação das janelas de cinco horas e semanal, quando registrados em `~/.codex/sessions`. Os totais de tokens separam entrada nova, cache lido e saída. |
| Claude | Tokens em `~/.claude/projects`, agrupados por resposta para evitar duplicações. A entrada inclui gravações em cache. Os limites vêm da linha de status opcional ou do registro manual. |
| ChatGPT | Digite a leitura de **Configurações → Uso**. Se sua conta tiver [franquia compartilhada](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits), marque essa opção para exibir as leituras conjuntas do Codex. A divisão do consumo entre os dois aplicativos permanece desconhecida. |

Para ativar a [linha de status do Claude Code](https://code.claude.com/docs/en/statusline) apenas na sessão desejada, gere o painel e inicie o Claude na raiz com `claude --settings ./build/privado/claude-settings.json`. Ao receber `rate_limits`, a integração grava somente percentuais, janela e horários em `build/privado/claude.jsonl`. Ela preserva a configuração global. O uso da janela de contexto é uma medida diferente do consumo da franquia.

Em **Registrar uso ou gasto**, informe uso consumido ou saldo restante, data, janela e renovação opcional. Em **Atividade e gastos**, selecione hoje, 7 ou 30 dias. O painel lembra o período e conta os tokens apenas da origem selecionada. Informe cobranças reais para acompanhar gastos em reais ou dólares, separados por moeda. Assinatura, cache e créditos impedem calcular a fatura apenas pelo volume de tokens.

Se as anotações não puderem ser lidas, o painel bloqueia a gravação para preservar o conteúdo anterior. Se outra aba alterou os registros, recarregue o painel antes de tentar novamente. Uma falha ao salvar mantém o formulário aberto. As chaves locais e o caminho do HTML permanecem os mesmos.

### Como transferir métricas e preferências

1. Gere o painel com `--personal` e abra **Transferir métricas e preferências**. Marque o que deseja levar e escolha **Baixar arquivo**. As métricas incluem tokens por dia e leituras de limite de Codex e Claude dos últimos 30 dias de Brasília, até a data indicada. As preferências incluem a franquia compartilhada e o período de atividade.
2. No perfil de destino, abra o painel atualizado e clique em **Escolher arquivo**. Confira a data, a quantidade de dias e as leituras por produto. Marque os itens desejados. Use **Baixar cópia anterior** para guardar os dados que serão substituídos. Escolha **Aplicar seleção** ou **Cancelar**.
3. Em **Origem das métricas**, alterne entre **Este computador** e a cópia importada. O painel usa uma origem automática por vez e mantém as anotações manuais deste navegador. Cada importação de métricas substitui a cópia inteira, inclusive dias ausentes no arquivo novo. **Excluir cópia importada** volta aos dados locais e preserva as preferências e anotações.

O arquivo `reset-monitor-uso-*.json` é privado, sem criptografia e limitado a 5 MiB. Guarde-o fora do repositório e importe apenas arquivos de confiança. A cópia permanece fixa mesmo após gerar o HTML novamente. Para ver dados mais recentes, volte à origem local ou transfira outro arquivo. [Formato e limites da transferência](docs/decisoes/2026-12-25-portabilidade-uso.md).

### Como proteger e restaurar anotações

1. No painel privado, abra **Cópia de segurança das anotações** e escolha **Baixar cópia** antes de trocar de navegador ou mover o HTML.
2. No outro perfil, abra o painel e escolha **Importar cópia**. Confira os registros novos por produto, os repetidos e os conflitos. Até aqui o navegador ainda não gravou nada.
3. Se só houver registros novos e repetidos, escolha **Adicionar novos registros**. O painel ignora as repetições. Se tudo já estiver salvo, basta fechar a prévia.
4. Se uma anotação tiver o mesmo identificador e conteúdo diferente, compare o par e escolha **Manter a versão local** ou **Usar a versão do arquivo**. Use **Anterior** e **Próximo** para revisar todos os conflitos. Nenhuma opção vem marcada.
5. Confira quantas anotações serão incluídas e substituídas. Antes de substituir, use **Baixar cópia atual** para guardar a versão anterior. Escolha **Aplicar escolhas** para salvar tudo de uma vez ou **Cancelar** para descartar a importação.

Reimportar o mesmo arquivo preserva as cobranças já incluídas. Se você manteve uma versão local diferente, o painel voltará a pedir uma escolha para ela. Para recuperar uma versão anterior, importe a cópia guardada e escolha a versão do arquivo para a anotação desejada. A importação preserva os registros ausentes da cópia.

O JSON de até 5 MiB contém somente leituras manuais, cobranças, prazos e resgates de todos os produtos. A preferência de franquia compartilhada e as métricas automáticas ficam de fora. O arquivo não é criptografado. Guarde-o fora do repositório e importe apenas cópias de confiança. [Formato e limites](docs/decisoes/2026-12-25-copia-anotacoes.md).

### Quando aproveitar o resgate

1. Confira na conta a validade e quais limites o benefício cobre. Cadastre um prazo pessoal quando o anúncio omitir o horário. O painel sinaliza uso alto a partir de 85%, uma sugestão para reavaliar a necessidade de continuar.
2. Se a janela mais usada renova em até uma hora, considere esperar. Uma previsão pública nas próximas duas horas pede confirmação. Dê prioridade ao prazo do próprio resgate se vencer antes. Leituras de cinco horas com mais de cinco horas, semanais com um dia ou mais e janelas já vencidas ficam fora da recomendação.
3. Registre o percentual antes de resgatar no produto. Clique em **Já resgatei** na oferta para ocultar apenas essa opção e salvar a hora. Se duas ofertas vencerem juntas, o painel numera as opções. Um resgate antigo identificado apenas pelo horário mantém as opções ambíguas visíveis com um aviso. Confira a conta antes de anotar outro resgate. **Resgate que já usei** permite registrar a hora sem escolher uma oferta. O monitor nunca executa resgates. Excluir a anotação vinculada restaura um prazo ainda válido.
4. Registre outra leitura após o resgate. **Antes e depois dos resets** mostra a variação do saldo em pontos percentuais quando existem leituras da mesma janela até seis horas de cada lado. Por exemplo, passar de 92% usados para 5% indica ganho líquido de 87 pontos. A atividade no intervalo e eventos simultâneos impedem atribuir toda a diferença ao reset.

**Privacidade.** A exportação pessoal lê arquivos locais dos últimos 30 dias, que podem incluir sessões de contas diferentes no mesmo perfil do computador. O HTML contém métricas privadas. O painel salva anotações, preferências e métricas importadas no armazenamento local do navegador, associado ao caminho do arquivo. Baixe as duas cópias antes de mudar de navegador, mover o HTML ou limpar o armazenamento. Preserve `build/privado/` fora do Git e não compartilhe o HTML. Mensagens, IDs de sessão, cookies e credenciais não fazem parte da exportação. Discord, histórico público e agenda pública não incluem métricas pessoais.

O painel privado funciona offline. A [política do HTML local](docs/decisoes/2026-12-25-privacidade-painel.md) bloqueia conexões iniciadas por scripts e restringe a execução ao módulo gerado pelo projeto. A agenda em cache precisa seguir o formato público esperado. Se estiver inválida, o painel refaz a agenda com o estado público disponível. Para receber a proteção, gere novamente o painel no caminho habitual.

## Calendário e lembretes

Os modos `--viewer` e `--personal` geram **`build/agenda.ics`**. Importe o arquivo para copiar os eventos públicos uma vez. **Adicionar ao calendário** baixa um único evento, inclusive para renovações e vencimentos pessoais. O arquivo individual contém o tipo, produto e horários, sem uso ou valores pagos. A importação não acompanha alterações posteriores.

| Evento | Calendário | Discord do monitor público |
| --- | --- | --- |
| Reset previsto com horário | Provisório, aviso 1 h antes | Anúncio e lembrete na última hora, se a previsão continuar válida |
| Reset confirmado | Registro dos últimos 30 dias quando há horário efetivo, sem alarme retroativo | Confirmação na detecção, inclusive após previsão |
| Resgate manual e fim de promoção | Alarmes 24 h e 1 h antes. Para resgates que vencem antes das 8h em Brasília, também 12 h antes | Lembretes nas últimas 24 h e na última hora |
| Renovação individual | Somente no arquivo individual, aviso 1 h antes | Nenhum |

Os lembretes saem na primeira rodada dentro de cada intervalo. O anúncio inicial substitui o lembrete do mesmo intervalo. Um prazo de resgate pode terminar antes da promoção. A agenda exige horário explícito para criar o evento. Um aviso público não considera se você já resgatou ou se sua conta é elegível.

Para acompanhar atualizações, depois que o fluxo atualizado rodar em um repositório público, assine o endereço abaixo em um calendário que aceite URLs iCalendar. Ajuste proprietário, repositório e branch em forks.

```text
https://raw.githubusercontent.com/JoaoVitorSesma/codex-reset-monitor/main/state/agenda.ics
```

O aplicativo de calendário controla a frequência de sincronização e pode ignorar os alarmes do arquivo. Confira os lembretes após importar. A entrega de alertas urgentes depende também da execução do monitor no Discord.

## Operação

1. Configure `DISCORD_WEBHOOK_URL` como segredo do GitHub Actions. Mantenha tokens e webhooks fora do repositório.
2. Em **Actions → Reset Monitor → Run workflow**, selecione a branch `main` e marque **Enviar uma notificação de teste ao Discord** para testar a entrega. O teste não registra eventos. Em outras branches, o workflow pula a tarefa que acessa o webhook e publica o estado.
3. Para o relógio externo, siga [o guia do Worker](cloudflare/README.md). O Worker e o monitor Python têm implantações independentes.

O [workflow](.github/workflows/monitor.yml) executa `python src/run_monitor.py` e grava `state/alerts.json` em execuções normais. Depois usa `--calendar` para gerar `state/agenda.ics` a partir do estado público. O Cloudflare dispara a cada 15 minutos, nos minutos 07, 22, 37 e 52. O agendamento de reserva no GitHub roda cinco minutos depois e pula a coleta se houver um disparo saudável nos últimos dez minutos. O [heartbeat semanal](.github/workflows/heartbeat.yml) mantém a atividade do repositório.

- A primeira leitura de um estado novo é silenciosa. Ao atualizar uma instalação existente, o ResetNote e cada fonte do Claude importam o histórico em silêncio na primeira coleta bem-sucedida. A troca de rastreador preserva os eventos anteriores e não envia um aviso de recuperação da fonte desativada.
- Eventos legados pertencem ao Codex. Produto e tipo separam os registros. Resets compatíveis podem ser agrupados em uma janela de 18 horas. A mesma publicação do Claude pode receber uma confirmação posterior. Campanhas distintas têm identidades próprias.
- A rodada inteira é consolidada antes do envio. Uma confirmação nova pode atualizar uma previsão anterior. A mesma confirmação não deve disparar vários avisos por ter sido encontrada em fontes diferentes.
- O estado guarda até 250 eventos, evidências, estados notificados e saúde por fonte. Cada entrega confirmada pelo Discord é salva localmente. Se um aviso posterior falhar, o workflow tenta publicar o progresso e continua indicando falha. A agenda é atualizada na próxima rodada bem-sucedida.
- Quando o progresso é publicado, a próxima rodada retoma os avisos pendentes ainda válidos. Se o Discord receber uma mensagem e a resposta se perder, ou se falhar a gravação ou publicação do estado, o aviso pode se repetir.
- A indisponibilidade de uma fonte gera aviso após três falhas consecutivas ou 45 minutos desde a primeira. Uma recuperação só gera aviso após um alerta de falha.

## Desenvolvimento

Comece pelo [índice de código e testes por tarefa](docs/arquitetura.md#onde-investigar-uma-mudança). O [guia de contribuição](CONTRIBUTING.md) orienta a escrita e a documentação do código, a medição de desempenho, os commits e a revisão de PRs. Codex e Claude Code compartilham as [instruções do projeto](AGENTS.md). Para acompanhar as próximas mudanças, consulte o [plano inicial de manutenção](docs/plans/2026-12-24-governanca-e-revisao-tecnica.md) e a [avaliação das ferramentas](docs/decisoes/2026-12-24-avaliacao-de-ferramentas.md).

Use Python 3.12 para gerar o painel. Para executar a suíte completa, instale também o Node.js 24. O [guia de ferramentas por finalidade](docs/decisoes/2026-12-24-avaliacao-de-ferramentas.md#o-que-instalar-para-cada-finalidade) indica quais serviços são opcionais. Com o ambiente Python ativado, execute a mesma validação usada pelo GitHub Actions.

```sh
python scripts/check.py
```

### Codex Cloud

Selecione **Cloud** no Codex e abra uma tarefa com este repositório. Use um ambiente com Python 3.12 e Node.js 24. Na raiz do repositório, prepare as dependências uma vez e use o Python do ambiente virtual nas próximas execuções.

```sh
bash scripts/setup-cloud.sh
.venv/bin/python scripts/check.py
.venv/bin/python src/run_monitor.py --viewer
```

O preparo precisa de acesso ao índice de pacotes Python. Depois, os testes e a geração de `build/historico.html` e `build/agenda.ics` funcionam offline, usando o estado público do Git. Use `--personal` no computador que contém as sessões. Guarde os segredos de produção no GitHub Actions e no Cloudflare. [Guia do Codex Cloud](https://learn.chatgpt.com/docs/cloud)

O preparo sem argumentos continua usando Python 3.12 e `.venv`. Para testar Python 3.14 em outro diretório, use `bash scripts/setup-cloud.sh 3.14 build/compat-3.14`. A variável `PYTHON_BIN` aceita o caminho de um interpretador específico. Se o ambiente já tiver outra versão, o script interrompe a preparação antes de instalar os pacotes. Veja [como comparar as exportações](docs/decisoes/2026-12-24-avaliacao-de-ferramentas.md#comparar-as-versões-do-python).

### Claude Code

Abra o Claude Code na raiz do projeto com `claude`. O [CLAUDE.md](CLAUDE.md) importa o [AGENTS.md](AGENTS.md), que reúne o mapa do projeto, as regras de classificação e os comandos de teste. [Guia do Claude Code](https://code.claude.com/docs/en/memory)

## Agentes e métricas por modelo

Hoje, **Meu uso** mostra tokens por produto e dia neste computador. Para conferir a atividade da conta, use [`/usage daily` no Codex](https://learn.chatgpt.com/docs/developer-commands?surface=cli). Para conferir os tokens da sessão por modelo, use [`/usage` no Claude Code](https://code.claude.com/docs/en/costs). Uma conta pode incluir atividade de outros aparelhos.

O [Dot da OpenAI](https://help.openai.com/en/articles/20001530-getting-started-with-your-dot), o [Claude Duet da Anthropic](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) e o [Muse da Meta](https://www.meta.com/help/superintelligence/1687253048996149/) permitem consultar calendários conectados. Para testar um lembrete, importe um evento da [agenda pública](#calendário-e-lembretes) em um calendário que o agente já possa ler e confira o horário. O monitor não recebe dados de uso por essa conexão.

A [avaliação de sete agentes](docs/decisoes/2026-12-24-integracoes-e-metricas.md) detalha os limites compartilhados e as fontes disponíveis. O plano prevê filtros por modelo, dias com atividade e contagem de respostas ou chamadas quando a fonte permitir. Ainda não há coleta direta de Dot, Duet ou Muse.

## Site, app e widget

Hoje você pode abrir o HTML local e importar prazos no calendário do celular. Para a próxima versão, a proposta é reutilizar a interface no site e no app instalável pelo navegador (PWA). O widget da tela inicial precisará de um componente próprio para Android ou iOS. O projeto dispensa Dart e Flutter.

O [plano multiplataforma](docs/plans/2026-12-23-organizacao-e-painel-multiplataforma.md) começa pela proteção das anotações e pela importação local. O site deve abrir com o perfil vazio. O widget deve mostrar a hora da última leitura e avisar quando o saldo estiver desatualizado. A sincronização entre aparelhos será opcional.
