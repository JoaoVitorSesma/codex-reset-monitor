# Substituição de codexreset.org pelo ResetNote

**Decisão de 25/12/2026, em UTC.** Retirar as duas consultas a `codexreset.org` e usar o [RSS em inglês do ResetNote](https://codexreset.postharness.com/en/rss.xml) como fonte secundária de histórico. Manter a ajuda e a comunidade da OpenAI e o Will Codex Reset.

## Evidências e alternativas

O [estado público de referência](https://github.com/JoaoVitorSesma/codex-reset-monitor/blob/d4718781f7f75e9d2dc9a7d576ac66b75739e63e/state/alerts.json) registrou o último sucesso em 16/11 às 04h22 e a primeira falha às 04h37. Até 25/12 às 02h38 foram 3.763 falhas consecutivas. A página principal e a de histórico falharam antes do HTTP. Google Public DNS e Cloudflare responderam sem endereços A ou AAAA. Isso não comprova encerramento definitivo do site.

Dos 59 eventos armazenados, 16 tinham apenas o rastreador antigo como evidência. Manter uma segunda fonte de histórico permite conferir anúncios que podem sair da página inicial de outro rastreador.

| Opção | Evidência e decisão |
| --- | --- |
| [ResetNote](https://codexreset.postharness.com/en/method/) | Descreve a conferência manual de autoria, texto e horário. O RSS oferece identificadores persistentes e links por evento. A atualização manual pode atrasar e o arquivo inclui relatos de usuários, por isso o título sozinho não basta. |
| [Will Codex Reset](https://willcodexresets.com/api/docs) | Já acompanha o anúncio mais recente. A API separa anúncio e confirmação. Usar somente esse arquivo concentraria a cobertura em um provedor. |
| [Codex Reset](https://codex-reset.com/timeline) | O [histórico em JSON](https://codex-reset.com/api/timeline) inclui observações próprias e prévias. Na amostra, houve registros com `confirmed: true` e verificação ainda pendente. Esses campos exigiriam conciliação antes de gerar um alerta. |

## Regras de operação

- O [coletor](../../src/sources/codex.py) lê os últimos 21 dias e aceita apenas referências do próprio canal com GUID numérico. Previsões para o dia seguinte com mais de 48 horas ficam de fora. Um canal válido sem itens recentes é uma coleta bem-sucedida. XML ou referências inválidas indicam falha.
- A [classificação](../../src/classification.py) exige evidência explícita na descrição. Separa previsão, confirmação e resgate manual. Relatos de usuários por si sós não confirmam um reset. A data do RSS não define o horário da renovação nem o vencimento do resgate.
- Para o mesmo produto e tipo, o GUID do ResetNote e o ID da publicação original do Will Codex Reset vinculam previsão e confirmação mesmo após 18 horas. IDs diferentes identificam eventos distintos. Quando falta o ID de um dos lados, continuam valendo os critérios de público e proximidade de horário.
- A leitura do estado v2 descarta apenas a saúde de `codexreset`. A primeira coleta bem-sucedida de `resetnote` importa o histórico sem reenviá-lo. A automação grava o resultado na próxima rodada. Não é necessário editar arquivos de estado.

## Prazo anunciado e confirmação

Em 26/12/2026, o RSS trazia a data do anúncio e o Will Codex Reset publicava o prazo em um bloco separado do arquivo. O coletor lê o bloco de previsão oficial na mesma requisição. Exige a referência numérica à publicação de @thsottiaux e horários com fuso. Não segue o link externo.

O estado v2 mantém o ID do evento e os avisos anteriores. As fontes do Will Codex Reset podem incluir `reset_post_id` e `expected_by`. O monitor recupera o GUID do RSS pelo `signal_id` que já estava salvo. O prazo entra em `expected_at` para a agenda e os lembretes. A confirmação encerra a previsão sem transformar o prazo em horário de ocorrência.

Em 27/12/2026, uma publicação confirmou o reset do Plus e deu um prazo para outro reset sem um quadro de previsão separado. O arquivo manteve o ID do primeiro evento em `data-reset-id`. O atributo `cite` da publicação trazia o GUID do novo anúncio no RSS. Por isso o coletor preserva a confirmação e, na ausência de uma previsão válida no quadro, gera um segundo sinal com o ID da citação de @thsottiaux. Exige IDs distintos, anúncio explícito de outro reset para amanhã e horário do Pacífico. A referência serve apenas para identificar a publicação. Se o arquivo mudar a atribuição desses IDs, revise o vínculo antes de ampliar as regras de texto.

## Como conferir e quando revisar

Em 26/12/2026, a análise dos registros de 25/12 mostrou que o coletor leu dois itens que o classificador descartou. O anúncio em verificação e a liberação parcial atribuída a Tibo entram como `likely` por até 48 horas após a publicação. O Discord distingue a liberação em andamento pela fonte armazenada, inclusive em uma nova tentativa de entrega. Mantemos o estado v2 e um único aviso por status e evento. Uma confirmação explícita posterior pode promover o mesmo GUID.

Rode `python -m pytest -q tests/test_resetnote.py`. No ensaio sem entrega, as sete fontes responderam. O ResetNote trouxe três registros recentes. Duas confirmações passaram nas regras, incluindo uma que já constava no histórico. O terceiro registro citava relatos de usuários. Os 59 eventos anteriores foram preservados, com uma inclusão e nenhum aviso retroativo.

Após a implantação, confira a saúde de `resetnote` e a ausência de `codexreset` em `health`. Revise o coletor se o RSS mudar de formato ou se um anúncio explícito presente no [arquivo público](https://codexreset.postharness.com/en/archive/) deixar de aparecer no monitor. Antes de reativar o domínio antigo, confira a procedência, a disponibilidade e a qualidade dos registros recentes.
