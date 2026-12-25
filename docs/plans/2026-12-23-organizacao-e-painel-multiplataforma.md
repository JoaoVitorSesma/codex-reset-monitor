---
title: "Reset Monitor — organização do código e evolução do painel"
type: feat
date: 2026-12-23
execution: code
---

# Reset Monitor — organização do código e evolução do painel

**Objetivo de quem usa** — Abrir o painel no computador ou no celular, identificar quanto ainda pode usar, quando o limite renova e se vale a pena aproveitar um resgate. A pessoa deve conseguir fazer isso com os próprios dados, sem editar código.

**Primeira entrega recomendada** — Uma pessoa que usa o HTML local consegue levar suas anotações para uma instalação própria do site. Outra pessoa, ao abrir o mesmo endereço em um navegador novo, começa com o painel vazio. Essa entrega já tem utilidade antes de existir uma conta na nuvem.

**Revisão de 24/12/2026** — Priorizar as [correções de segurança e entrega](2026-12-24-governanca-e-revisao-tecnica.md) antes de ampliar a coleta ou publicar o site. A [avaliação dos agentes](../decisoes/2026-12-24-integracoes-e-metricas.md) orienta o primeiro teste local com modelos. O widget pode ser validado no aparelho antes de decidir sobre sincronização.

[Como usar hoje](#como-usar-hoje) · [Fluxograma](#fluxograma-proposto) · [Organização do código](#organização-do-código) · [Etapas](#etapas-de-implementação) · [Site próprio](#como-configurar-um-site-próprio) · [GIF do README](#roteiro-do-gif-para-o-readme)

## Ponto de partida

A referência é a versão `2ce38d3f` do [PR #20](https://github.com/JoaoVitorSesma/codex-reset-monitor/pull/20). Os caminhos e comandos desta seção correspondem a essa versão. As etapas seguintes descrevem propostas.

| O que existe | O que falta para usar em mais de um dispositivo |
| --- | --- |
| O monitor coleta anúncios de Codex e Claude, registra eventos e prepara avisos, histórico e agenda. | Entregar ao site apenas os dados públicos necessários, com data da coleta e fontes indisponíveis. |
| `--personal` gera um HTML interativo com métricas do computador. O relógio continua avançando depois de aberto. | Mostrar com clareza quando a pessoa precisa atualizar uma leitura ou trazer um arquivo novo. |
| O navegador salva os registros manuais e a preferência de franquia compartilhada. | Permitir cópia de segurança, migração, edição e sincronização opcional. |
| O painel já calcula saldo, gastos por moeda e variações antes e depois de um evento. | Reutilizar os cálculos no site e no app. O widget precisa de um resumo com a hora da leitura. |

## Como usar hoje

1. Siga a [instalação no README](../../README.md#abrir-o-histórico). No Windows, abra [abrir-painel.cmd](../../abrir-painel.cmd). Para trazer anúncios novos também, execute `.\abrir-painel.cmd --refresh`. Com o ambiente Python ativado, a alternativa é `python src/run_monitor.py --personal --refresh`.
2. Abra `build/privado/uso.html`. Escolha **ChatGPT**, **Claude** ou **Codex**. Consulte a tela de uso da conta e confira se o percentual representa saldo ou consumo.
3. Clique em **Registrar uso ou gasto → Leitura de uso**. Escolha a janela, o significado do percentual e a hora da leitura em Brasília. Informe a renovação se ela aparecer na conta e clique em **Salvar registro**. Repita para cada janela disponível.
4. Para corrigir uma anotação, abra **Meus registros manuais**, exclua a entrada incorreta e cadastre a correta. Ao usar o coletor local, gere o painel novamente e recarregue a página para incorporar novas medições.

| Informação | Onde obter e como registrar |
| --- | --- |
| ChatGPT | Consulte **Configurações → Uso**. Se a conta compartilhar limites com o Codex, marque a opção na aba ChatGPT. Leia o valor como consumo conjunto. [Guia da OpenAI](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits) |
| Codex | `--personal` lê as métricas disponíveis em `~/.codex/sessions`. Confira o horário da última atividade. |
| Claude | Copie os percentuais de [Configurações → Uso](https://claude.ai/settings/usage). Para capturar as janelas informadas pelo Claude Code, gere o painel, inicie uma sessão na raiz com `claude --settings ./build/privado/claude-settings.json` e atualize o painel depois de usar essa sessão. [Linha de status](https://code.claude.com/docs/en/statusline) |
| Gastos | Em **Registrar cobrança**, lance o valor efetivamente pago, a moeda e a data. Lance uma assinatura compartilhada uma única vez. Os totais de tokens descrevem atividade. |
| Oferta e resgate | Cadastre o vencimento em **Prazo de resgate disponível** se faltar um prazo pessoal. Confira a elegibilidade no produto. Use **Adicionar ao calendário** para baixar o evento. Depois de resgatar no produto, clique em **Já resgatei** e registre a nova leitura. |

**Exemplo fictício para acompanhar o fluxo** — Às 14h, Ana registra 8% de saldo do Claude na janela de 5 horas. O painel mostra 92% usados. O resgate vence às 16h e a janela renova às 18h. Ela precisa terminar uma tarefa, resgata no Claude às 14h10 e registra 5% usados às 14h15. O saldo passa de 8% para 95%, uma diferença observada de **+87 pontos percentuais**. O painel conserva os dois horários porque pode ter havido consumo no intervalo.

## Fluxograma proposto

```mermaid
flowchart TD
    A(["Escolher produto e janela"]) --> B["Digitar uso ou saldo"]
    A --> C["Importar e conferir arquivo"]
    B --> D["Validar e salvar no aparelho"]
    C --> D
    D --> E["Site ou app · Ver saldo e prazos"]
    P["Anúncios públicos"] --> E
    E -->|Dados antigos| Q["Atualizar a leitura"]
    E -->|Leitura atual| F{"Resgatar agora?"}
    E -->|Importar resumo ou sincronizar| G["Widget · Saldo e hora da leitura"]
    F -->|Aguardar| H["Agendar lembrete"]
    F -->|Se elegível| I["Resgatar no produto e anotar a hora"]
    I --> J(["Registrar o novo saldo e comparar"])
    classDef painel fill:#352399,color:#fff,stroke:#251875
    classDef opcao fill:#fff4d6,color:#603900,stroke:#a56708
    classDef agenda fill:#e7f4ff,color:#143e70,stroke:#2668a9
    classDef resgate fill:#f3eaff,color:#471b78,stroke:#8745bd
    classDef dado fill:#f4f6fb,color:#152446,stroke:#7082a2
    class A,E painel
    class B,C,D,J,Q dado
    class F opcao
    class G,H,P agenda
    class I resgate
```

A previsão entra no painel com o rótulo **Previsto**. A confirmação atualiza o evento. Para descobrir se o limite daquela conta mudou, o painel precisa de uma nova leitura. O caminho de importação, a instalação e o vínculo com o celular fazem parte da evolução proposta.

## Organização do código

A proposta conserva o comando de entrada e extrai responsabilidades conforme cada entrega precisar delas. Crie uma pasta junto com o primeiro recurso que a utiliza. Mantenha o mapa de [AGENTS.md](../../AGENTS.md) atualizado em cada mudança.

| Área | Ponto de partida e destino proposto | Responsabilidade |
| --- | --- | --- |
| Execução | `src/run_monitor.py` e `src/monitor.py` | Preservar as opções atuais. Deixar a coordenação da rodada em `monitor.py`. |
| Anúncios | `src/sources/`, `src/common.py` e `src/classification.py` | Manter extração por produto e regras de classificação independentes de rede e tela. |
| Estado e entrega | Módulos já separados no PR nº 21 em `src/events.py`, `src/state_store.py` e `src/discord.py` | Agrupar sinais e promover previsões, ler e gravar o estado v2, entregar avisos. Manter textos e cores em `src/notifications.py`. |
| Saídas públicas | `src/agenda.py`, `src/viewer/`, `cloudflare/` e `.github/workflows/` | Preservar histórico, calendário, agendamento e verificação de saúde. Gerar um arquivo público reduzido para o site. |
| Dados pessoais | `src/personal/usage.py`, `src/personal/claude_status.py` e novo `src/personal/export.py` | Ler sessões somente por escolha local e exportar métricas permitidas. O coletor roda no computador da pessoa. |
| Interface comum | Extrair de `src/personal/dashboard.js` para `web/`, com `insights.mjs`, `storage.mjs`, `forms.mjs` e `dashboard.mjs` | Reutilizar uma única implementação de cálculos, armazenamento, validação e telas. O gerador Python incorpora esses mesmos recursos ao HTML offline. |
| Sincronização e celular | `sync/`, `mobile/android/` ou `mobile/ios/`, nas etapas correspondentes | Guardar o resumo autorizado por perfil, conectar o aparelho e exibir o widget. |
| Qualidade e orientação | `tests/`, `tests/fixtures/`, `docs/`, `README.md` e `AGENTS.md` | Manter exemplos fictícios reproduzíveis, testes por responsabilidade e instruções de instalação. |

**Regra de dependência** — O painel pode ler anúncios públicos. A automação pública utiliza exclusivamente as fontes públicas. A sincronização pessoal tem credenciais e armazenamento próprios. O HTML de `build/privado/` contém dados reais e fica fora do pacote publicado.

**Como adicionar outra fonte de anúncios** — Criar o coletor e a extração em `src/sources/`, registrar a função em `SOURCE_FETCHERS`, indicar confiança, nome legível e domínios permitidos. Cobrir um anúncio, uma pergunta, uma lista vazia e uma página inesperada em `tests/test_announcements.py`. Validar a primeira coleta silenciosa antes de habilitar os avisos.

## Etapas de implementação

### 1. Organizar o código e proteger a migração

**Revisão de 25/12/2026.** A [proteção do painel local](../decisoes/2026-12-25-privacidade-painel.md) restringe conexões e valida a agenda antes de reutilizá-la. Antes de mover o arquivo, conferir a exportação e a restauração em perfis distintos, a conservação das preferências e a separação entre dados públicos e privados.

Começar pelo comportamento existente. Registrar exemplos de estado antigo e novo, separar o armazenamento da tela e dar ao HTML atual a ação **Exportar meus dados** antes de mudar seu caminho. Em seguida, extrair os módulos, uma responsabilidade por alteração. Manter `--viewer`, `--personal`, `--calendar`, `--refresh` e o atalho funcionando.

O HTML original deve conseguir ler `reset-monitor:entries:v1` e `reset-monitor:shared:v1` no mesmo navegador e caminho. Um site em outro endereço precisa receber uma exportação explícita. O comportamento do armazenamento para arquivos locais varia entre navegadores. [Referência do localStorage](https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage)

**Entrega local de 25/12/2026.** A [cópia das anotações](../decisoes/2026-12-25-copia-anotacoes.md) permite transferir registros manuais com prévia, cancelamento e reimportação sem duplicar identificadores. A pessoa compara cada conflito, escolhe a versão local ou a do arquivo e pode baixar a cópia anterior antes de substituir. A [transferência de uso](../decisoes/2026-12-25-portabilidade-uso.md) permite levar as métricas automáticas, a franquia compartilhada e o período selecionado. É possível voltar à coleta local sem somar duas origens. A importação no site permanece pendente.

**Critério de saída** — Recuperar as anotações anteriores no arquivo original, exportá-las e conferir os totais. Reprocessar uma cópia de estado v2 com evento sem produto, previsão confirmada e falha de entrega simulada. O legado aparece como Codex e a nova tentativa entrega apenas o que ficou pendente. Cobrir em `tests/test_monitor.py`, `tests/test_delivery.py` e `tests/storage.test.mjs`.

### 2. Permitir entrada de dados e configuração individual

Criar **Meu painel → Configurações**. No primeiro acesso, oferecer **Começar vazio**, **Ver exemplo** e **Importar meus dados**. Manter a demonstração isolada dos registros reais. Permitir editar, exportar e excluir registros. Adotar JSON versionado como primeiro formato de troca para preservar horários, origem e preferências.

| Registro | Conteúdo mínimo e validação |
| --- | --- |
| Leitura | Produto, franquia ou grupo compartilhado, janela, origem, hora, unidade e valor. Preservar as janelas atuais de 5 h e 7 dias. Em percentuais de 0 a 100, converter saldo restante uma só vez. Manter créditos avulsos em separado. Renovação opcional posterior à leitura. |
| Atividade | Dia, fuso, origem, produto, modelo observado quando disponível, entrada nova, cache lido e saída. Informar tipo e quantidade de interações apenas se a fonte permitir. Ao reimportar um dia completo da mesma origem e produto, substituir juntos os grupos desse dia. |
| Cobrança | Identificador, data, produto, moeda e valor positivo em centavos. Manter reais e dólares em totais próprios. |
| Resgate | Identificador da oferta, produto, vencimento se conhecido e hora de uso quando registrado. Duas ofertas podem vencer na mesma hora. |
| Preferências | Produtos visíveis, franquia compartilhada, fuso, janela favorita, limite de aviso e antecedência de lembretes. |

O arquivo deve informar versão, hora da exportação e identificadores estáveis de registros. Preservar instantes em segundos Unix, como no painel atual. Exportar só campos permitidos. Excluir textos de conversa, IDs de sessão, caminhos do computador e credenciais. Se o computador reunir contas distintas sem identificação confiável, apresentar a origem como **Este computador** e deixar a pessoa escolher o que importar.

No painel local, **Exportar meus dados** reúne as métricas geradas pelo Python e as anotações lidas no navegador. No site, **Importar meus dados** permite escolher um arquivo no aparelho e processá-lo localmente. Guardar o conjunto validado em uma transação no IndexedDB. Antes de substituir uma versão, oferecer uma cópia de segurança. Para atualizar a partir do computador, gerar as métricas novamente, exportar e repetir a importação. A edição manual atende quem usa apenas o celular.

**Critério de saída** — A prévia lista inclusões, repetições e conflitos. Reimportar o mesmo arquivo produz os mesmos totais. Um conflito exige escolha entre as versões. Erro de formato ou cancelamento preserva o conjunto anterior. Testar também 0% real, leitura ausente e arquivo de versão desconhecida em `tests/test_personal.py` e `tests/import.test.mjs`.

#### Primeiro teste de uso por modelo

1. Com respostas fictícias do Claude Code, agrupar cada resposta uma única vez no coletor local. Preservar o total diário atual. Incluir apenas o nome público do modelo reconhecido, sem copiar mensagens ou identificadores privados. Registrar **Modelo não informado** para dados antigos ou ambíguos.
2. Em **Atividade e gastos**, oferecer filtros por modelo e origem, contagem de dias com atividade, tokens por dia e quantidade de respostas únicas quando mensurável. Mostrar a parcela com modelo identificado. Comparar semanas apenas com cobertura equivalente. Para o Codex, exigir evidência do modelo efetivo em cada medição antes de distribuir os tokens.
3. Reproduzir o [exemplo de dois modelos](../decisoes/2026-12-24-integracoes-e-metricas.md#como-conferir-os-números) no HTML local e depois da importação. Com 17 e 8 tokens, esperar 25 no total, inclusive ao reimportar e ao trocar um modelo por desconhecido. Assegurar que as franquias compartilhadas aparecem uma única vez.

Testar a agenda com Dot, Duet e Muse em separado. Para cada um, verificar a visibilidade de um evento público fictício, mudança de horário e duplicação de avisos. Não condicionar o painel local ao acesso a essas contas.

### 3. Entregar o dashboard interativo como site

Depende das etapas 1 e 2. Gerar em `build/site/` uma interface responsiva com dados públicos e um perfil vazio. Incluir os fluxos abaixo e preservar o HTML local para quem trabalha offline.

Criar um modo `--site` em `src/run_monitor.py` que monte a pasta publicável do zero a partir de uma lista de arquivos permitidos. Gerar o resumo público com `public_row` e `public_dates`. A cada alteração de eventos, atualizar o JSON e a agenda da instalação. Em caso de falha, conservar a última cópia válida e exibir a data da coleta. A geração do site deve funcionar em um ambiente sem sessões pessoais ou webhook.

- **Visão geral** com saldo por produto e janela, valor anterior, origem, hora da leitura e próximo prazo. Se as franquias forem compartilhadas, exibir uma única medida conjunta.
- **Detalhes** com os filtros por modelo e origem do painel local, períodos de hoje, 7 e 30 dias, gráfico diário navegável por teclado, valores em texto, gastos por moeda e comparação antes e depois.
- **Agenda** com filtros por produto e evento, fonte, prazo pessoal e ação para baixar o calendário. Distinguir previsão, confirmação, resgate, promoção e renovação por rótulo, ícone e cor.
- **Quando resgatar** com o motivo da sugestão. Usar 85% como valor inicial ajustável. Considerar a renovação próxima e a validade do benefício. Uma leitura vencida pede atualização. Uma janela sem dados mostra **Registrar percentual**.

**Critério de saída** — Reproduzir o exemplo de Ana no celular e no computador. Com dados ausentes, eventos simultâneos ou leituras a mais de seis horas de um dos lados do evento, indicar as limitações da comparação. Verificar que o pacote público começa vazio mesmo se houver um painel privado na máquina de compilação. Usar `tests/insights.test.mjs`, `tests/test_site_export.py` e `tests/e2e/dashboard.spec.mjs`.

### 4. Oferecer o site como app instalável

Após a etapa 3, adicionar manifesto, ícones e suporte offline em `web/manifest.webmanifest` e `web/sw.js`. Servir o site por HTTPS. Nos aparelhos compatíveis, orientar a instalação pelo navegador. Essa versão de app, chamada PWA, reaproveita as telas e os formulários do site. [Guia de instalação de PWAs](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable)

Guardar no cache da aplicação apenas a interface e recursos públicos. Em modo offline, mostrar o último horário conhecido e permitir registrar uso localmente. Se o app abrir em um espaço de armazenamento novo, oferecer a importação da etapa 2.

Atualizar os anúncios ao abrir a tela e por uma ação **Atualizar anúncios**. Indicar o horário da coleta pública e o da última leitura pessoal separadamente. O agendamento público de 15 minutos não atualiza as sessões do computador. Para incorporar atividade nova, exportar e importar novamente os dados da etapa 2. A [sincronização periódica no navegador](https://developer.mozilla.org/en-US/docs/Web/API/PeriodicSyncManager) tem suporte limitado.

**Critério de saída** — Instalar, reabrir sem rede, registrar uma leitura, voltar à rede e atualizar a versão preservando os registros. Conferir funcionamento pelo navegador onde a instalação estiver indisponível. Usar `tests/e2e/offline.spec.mjs` e um aparelho real.

### 5. Criar o widget para a tela inicial

Escolher o sistema do aparelho de teste. Em Android, preparar um App Widget. Em iOS, usar uma extensão WidgetKit. Primeiro testar com dados fictícios. Depois, no app nativo, importar um resumo exportado pelo painel com produto, franquia, janela, valor, unidade, hora da leitura, renovação e prazo escolhido. Compartilhar esse resumo localmente com o widget. A instalação da PWA, por si só, não estabelece essa troca. [Widgets Android](https://developer.android.com/develop/ui/views/appwidgets/overview) · [WidgetKit](https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date)

**Exemplo do tamanho compacto**, com dados fictícios da segunda leitura de Ana.

```text
Claude · 5 horas
95% disponíveis
Renova às 18h
Leitura das 14h15
```

A pessoa adiciona o widget pela tela inicial, escolhe produto e janela e decide se deseja exibir o percentual. Um toque abre o detalhe correspondente. A versão maior pode mostrar o limite semanal e o prazo de resgate. Se a renovação passar sem nova leitura, mostrar **Atualize o saldo**. O sistema operacional define a oportunidade de atualização. O calendário e o Discord continuam responsáveis pelos lembretes de prazo.

O [agendamento periódico padrão do Android](https://developer.android.com/develop/ui/views/appwidgets/advanced) tem intervalo mínimo de 30 minutos. O [WidgetKit](https://developer.apple.com/documentation/widgetkit/keeping-a-widget-up-to-date) distribui as atualizações conforme o uso. Evitar prometer um horário fixo.

**Critério de saída** — Em aparelho real, testar primeiro uso sem dados, tamanho pequeno e grande, toque, mudança de janela, modo privado, remoção do resumo e leitura vencida. Conferir a atualização após nova importação e o comportamento sem rede. Registrar os cenários em `docs/testes/widget.md` e automatizar o resumo na suíte da plataforma escolhida.

### 6. Sincronizar um resumo privado entre dispositivos, se necessário

Se a atualização manual se mostrar insuficiente, permitir **Vincular dispositivo** por escolha da pessoa. A primeira versão sincroniza somente o resumo necessário ao widget. Históricos completos e gastos ficam no dispositivo de origem.

1. A pessoa autentica o perfil no serviço privado e escolhe quais produtos compartilhar. O celular confirma o vínculo com um código de uso único e validade curta.
2. Ao salvar ou importar uma leitura, enviar ao serviço privado somente os campos do resumo da etapa 5. O serviço identifica o proprietário pela sessão autenticada. A interface indica a última sincronização bem-sucedida.
3. Manter a leitura mais recente por perfil, franquia e janela. Reenvios do mesmo registro são idempotentes. Rejeitar substituição por leitura antiga. Empates divergentes pedem revisão no painel.
4. Permitir revogar o vínculo e apagar o resumo remoto. O aparelho deve limpar sua cópia ao receber a revogação. Enquanto estiver desconectado, aplicar a validade local à última leitura.

O site, o app e o widget vinculados leem o mesmo resumo. Uma nova leitura no formulário pode substituir o valor remoto quando for mais recente. Se o computador estiver desligado, exibir a hora real da última medição. Uma sincronização bem-sucedida, por si só, não renova a validade do saldo.

**Critério de saída** — Simular dois usuários, tentativa de acesso cruzado, repetição, envio fora de ordem, perda de rede e revogação. Ao retomar a conexão, o aparelho recebe a versão válida. Cobrir em `sync/tests/summary.test.mjs` e `tests/e2e/link-device.spec.mjs`. Escolher hospedagem e autenticação antes desta etapa, conforme custo e suporte à exclusão dos dados.

## Como configurar um site próprio

Este é o roteiro de instalação a entregar com a etapa 3. Os comandos de publicação e o arquivo de configuração serão criados nessa etapa.

| Quem configura | Ação e resultado esperado |
| --- | --- |
| Responsável pelo site | Criar uma cópia do projeto. Copiar `web/config.example.json` para `web/config.json`, ajustar o nome e os padrões públicos. Colocar o ícone em `web/assets/` e indicar o caminho na configuração. Usar uma URL própria para a agenda ou desativá-la. |
| Responsável pela publicação | Com o ambiente Python ativado, o comando proposto é `python src/run_monitor.py --site`. Publicar **somente `build/site/`** em um domínio HTTPS. Verificar em navegador novo que o site mostra anúncios públicos e um perfil vazio. |
| Pessoa que vai usar | Abrir o endereço, escolher **Começar vazio** ou **Importar meus dados**, selecionar os serviços, indicar se há franquia compartilhada e ajustar as preferências. |
| Quem já usa o HTML local | Exportar no navegador e caminho originais, abrir o novo site, selecionar o JSON privado, conferir a prévia e confirmar. Comparar a última leitura e os totais antes de descartar a cópia anterior. |
| Quem quer usar no celular | Acessar o endereço no telefone. Instalar o app quando disponível. Para o widget, importar o resumo no app nativo ou vincular o aparelho, selecionar o produto e conferir a hora da leitura. |

**Exemplo de personalização** — Ana chama a instalação de “Meu consumo”, escolhe Claude e ChatGPT, define Brasília como fuso e pede aviso aos 80%. Com 82% usados, a orientação de uso alto já aparece no perfil dela. Outra pessoa mantém os 85% iniciais. O site deve aplicar o limite escolhido ao indicador, ao texto e à recomendação.

Usar `America/Sao_Paulo` como padrão. Centralizar a interpretação de datas antes de oferecer outro fuso. Hoje `dashboard.js` usa um deslocamento fixo em alguns campos e `usage.py` agrega tokens por dia de Brasília. Preservar o fuso original dos totais históricos e informar esse detalhe na legenda. O teste de mudança de dia deve cobrir o formulário, a agenda e o gráfico.

## Roteiro do GIF para o README

Preparar a primeira animação quando o fluxo web da etapa 3 estiver estável. Inserir a demonstração logo após a introdução do [README](../../README.md), com o título **Do primeiro registro ao próximo reset**. Usar uma gravação da demonstração fictícia e destacar uma ação por vez. Acrescentar o trecho do app e do widget quando essas telas existirem.

| Tempo sugerido | O que aparece | Mensagem visível |
| --- | --- | --- |
| 0–3 s | A pessoa escolhe Claude e a janela de 5 horas. | Escolha o que acompanhar |
| 3–6 s | No formulário, seleciona saldo restante, digita 8% e salva. | Informe o saldo da sua conta |
| 6–9 s | A barra chega a 92% de uso e mostra 8% livres. | Confira o que ainda pode usar |
| 9–12 s | A agenda destaca resgate às 16h e renovação às 18h. | Compare os dois horários |
| 12–15 s | Um desenho bifurca o fluxo entre guardar com lembrete e resgatar no Claude. | A decisão é sua |
| 15–19 s | Após o resgate no Claude, a pessoa toca em **Já resgatei** e registra 5% usados. | Registre a nova leitura |
| 19–22 s | O painel mostra a passagem de 8% para 95% livres. | Saldo aumentou 87 pontos percentuais |
| Extensão futura | A mesma leitura aparece no app e no widget com o horário de 14h15. | Confira a última atualização |

**Materiais** — Manter o exemplo fictício em `tests/fixtures/demo-uso.json` e o roteiro de captura em `docs/media/README.md`. Publicar `docs/media/fluxo-uso.gif` e uma versão estática `docs/media/fluxo-uso.png` com texto alternativo e instruções em texto. O diagrama acima também pode ser reproduzido no GitHub. [Diagramas em Markdown](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams)

**Critério de saída** — Abrir o README no computador e no celular. Confirmar que o fluxo continua compreensível com a animação parada, os textos são legíveis em tela pequena e os nomes dos controles coincidem com os da versão publicada. Pedir a alguém que abra o exemplo e reproduza o resultado de +87 pontos usando só o guia.

## Verificação e ordem de entrega

- **Primeira entrega pública, etapas 1 a 3.** A pessoa consegue configurar o próprio site, trazer anotações e entender saldo e prazos. Incluir o guia, o GIF inicial e a alternativa estática. Em caso de falha na migração, usar o arquivo original e a cópia de segurança.
- **Segunda entrega, etapa 4.** A pessoa consegue instalar o app e consultar o painel offline. A versão no navegador permanece disponível.
- **Terceira entrega, etapa 5.** O widget exibe o resumo local e sua validade em um aparelho real. Escolher Android ou iOS antes de implementar o primeiro protótipo.
- **Sincronização opcional, etapa 6.** Validar custo, isolamento entre perfis, revogação e exclusão antes de disponibilizar a atualização entre dispositivos.

A cada alteração de código, executar as verificações do [guia de manutenção](../../AGENTS.md#validação). Incluir as novas suítes na automação à medida que forem criadas. Usar relógio fixo, dados simulados e diretórios temporários. Conferir o pacote publicado em busca de dados pessoais e garantir que os fluxos de demonstração não enviem avisos reais.

A entrega completa deve permitir que uma pessoa instale a própria versão, registre uma leitura, entenda a recomendação, acompanhe um prazo e verifique o efeito observado do resgate em seus dispositivos. O exemplo de Ana serve como teste de ponta a ponta para repetir a cada versão.
