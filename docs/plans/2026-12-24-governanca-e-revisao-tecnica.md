# Plano inicial de manutenção do Reset Monitor

**Data** 24/12/2026 · **Base** reorganização iniciada no PR nº 21

Uma pessoa que chega ao repositório deve conseguir localizar o código de uma mudança, rodar as verificações e preparar um PR. Para cada ferramenta, o projeto precisa registrar por que ela serve hoje, que alternativa vale experimentar e qual evidência justificaria a troca.

O resultado esperado para quem usa o monitor é receber um aviso confiável, saber se o evento é uma previsão, uma confirmação ou um resgate e conferir o saldo no próprio aparelho. A agenda e o histórico públicos devem funcionar sem acesso a sessões pessoais. A confirmação de um anúncio público não prova uma mudança na franquia individual.

## Entregas em ordem

| Etapa | Entrega | Critério para concluir |
| --- | --- | --- |
| 1. Planejar | Este documento no primeiro commit de manutenção. | As entregas, os critérios e as decisões em aberto estão registrados. |
| 2. Padronizar a contribuição | Guia de contribuição, mapa de leitura, convenções do editor e modelo de PR. | README, agentes e template apontam para as mesmas instruções. Uma mudança de exemplo tem branch, commit, validação e título de PR definidos. |
| 3. Reavaliar as ferramentas | Parecer com fontes oficiais e verificações locais reproduzíveis. | Cada escolha tem fundamento no uso atual do projeto e um critério para ser revista. Resultados locais e evidências pendentes estão identificados. |
| 4. Proteger a operação | Corrigir a exposição de dados em logs, restringir a coleta e verificar a entrega após falhas parciais. | Os cenários de segurança e entrega abaixo passam com dados simulados, inclusive numa execução nova do monitor. |
| 5. Validar as mudanças candidatas | Comparar Python 3.12 e 3.14 em Windows e Linux e repetir no ambiente escolhido do Codex Cloud. | Cada execução registra a versão efetiva, instala as dependências e passa a mesma suíte. Histórico e agenda preservam conteúdo, horários e UIDs para entradas e relógio iguais. |
| 6. Aplicar as melhorias aprovadas | PR independente para cada mudança operacional ou de ferramenta. | O benefício foi medido, o custo de manutenção está claro e existe caminho de reversão que preserva o estado e os registros pessoais. |

As três primeiras etapas cabem no PR de organização. A [avaliação das ferramentas](../decisoes/2026-12-24-avaliacao-de-ferramentas.md) fundamenta as escolhas. A comparação de versões pode avançar em paralelo às correções. O [plano multiplataforma](2026-12-23-organizacao-e-painel-multiplataforma.md) orienta a evolução do painel após a validação dos fluxos locais.

## Revisão do PR nº 21 em 24/12/2026

No commit `44579fcb`, os 81 testes Python passaram no Windows em 3.12 e 3.14. Os 29 testes Node também passaram. As simulações adicionais abaixo identificaram lacunas de cobertura. O andamento de cada correção está registrado no item correspondente.

### Segurança da coleta e da automação

- **Credenciais e logs.** O [CI](../../.github/workflows/tests.yml) passou a usar `git grep -qI`. Em um repositório temporário, o passo aceitou um arquivo limpo, bloqueou uma credencial fictícia sem imprimir seu valor e falhou quando a busca retornou erro. Ainda falta revisar as mensagens de erro das fontes gravadas no estado público. [Git grep](https://git-scm.com/docs/git-grep) · [Segurança do GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use)
- **Destinos permitidos.** Os [coletores](../../src/sources/) usam o redirecionamento automático do Requests. Conferir HTTPS e domínio autorizado por fonte antes de cada requisição, inclusive nos redirecionamentos. Com HTTP simulado, aceitar um destino válido e bloquear a saída para outro domínio antes do segundo pedido. [Requests](https://requests.readthedocs.io/en/latest/user/quickstart/#redirection-and-history) · [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)
- **Permissões e dependências.** No [workflow do monitor](../../.github/workflows/monitor.yml), o job que consulta execuções herda permissão de escrita. Restringir permissões por job e verificar a gravação do estado e do heartbeat. Avaliar Actions fixadas por SHA completo e verificar dependências diretas e transitivas em uma tarefa separada dos testes offline. Registrar a versão, a aplicabilidade de cada aviso e a correção disponível. [Permissões do GitHub](https://docs.github.com/en/actions/how-tos/security-for-github-actions/security-guides/use-github_token-in-workflows) · [pip-audit](https://github.com/pypa/pip-audit)

Em 24/12/2026, a revisão das [dependências](../../requirements.txt) identificou dois avisos. A consulta por versão na [API do PyPI](https://docs.pypi.org/api/json/) não retornou avisos ativos para os 17 pacotes resolvidos após as atualizações, em ambiente isolado com Python 3.12 no Windows. Repetir a consulta ao atualizar dependências ou mudar o ambiente, pois as versões transitivas podem variar.

| Dependência | Aplicação ao projeto | Atualização validada |
| --- | --- | --- |
| [Requests 2.32.5](https://github.com/psf/requests/security/advisories/GHSA-gc5v-m9x4-r6x2) | O aviso CVE-2026-25645 envolve uso direto de `extract_zipped_paths()`. O projeto não chama essa função. | Correção disponível desde 2.33.0. Adotada a versão 2.34.2. |
| [pytest 8.4.2](https://github.com/advisories/GHSA-6w46-j5rx-g56g) | O aviso CVE-2025-71176 envolve usuários locais e diretórios temporários em Unix. O CI executa testes em Linux com `tmp_path`. | Correção disponível desde 9.0.3. Adotada a versão 9.2.0. |

### Confiabilidade da entrega

- **Rodada interrompida.** Nos [testes de retomada](../../tests/test_partial_delivery.py), o Discord confirma A e recusa B. O [monitor](../../src/monitor.py) salva a confirmação de A e o workflow tenta publicar o progresso mesmo com erro. Com o estado publicado, a nova execução tenta apenas B, se ainda for válido. Uma resposta perdida ou uma publicação malsucedida pode causar reenvio. Para investigar, compare o evento e o horário no canal com o último estado publicado antes de repetir a execução manualmente.
- **Avisos técnicos.** O [Worker](../../cloudflare/watchdog.js) aceitou uma resposta simulada 204 e gravou a deduplicação sem solicitar confirmação explícita. Solicitar `wait=true` e verificar a confirmação antes de marcar a entrega ou encerrar um incidente no KV. Simular sucesso, resposta sem confirmação e falha de rede. [Contrato do webhook do Discord](https://docs.discord.com/developers/resources/webhook#execute-webhook)

### Compatibilidade e painel privado

- **Versão efetiva.** O [preparo do Cloud](../../scripts/setup-cloud.sh) confere o Python do ambiente virtual antes de instalar os pacotes. A [comparação](../../.github/workflows/python-compatibility.yml) usa Python 3.12 e 3.14 com Node 24 no Linux e no Windows. Antes de escolher a versão de produção, [repetir no Codex Cloud](../decisoes/2026-12-24-avaliacao-de-ferramentas.md#comparar-as-versões-do-python). Avaliar também Python 3.15 quando disponível nos ambientes de destino.
- **Ofertas simultâneas.** Em [insights.mjs](../../src/personal/insights.mjs), duas ofertas distintas do mesmo produto com prazo igual resultaram em uma opção visível. Após registrar o primeiro resgate, ambas sumiram. Validar que cada oferta mantém seu identificador até a ação de resgate e que a outra continua visível. Para anotações antigas com apenas o horário, preservar o registro e sinalizar correspondências ambíguas.
- **Privacidade antes de publicar.** Testar a exportação e a reimportação do painel com dados fictícios. Rejeitar arquivos inválidos sem perder os registros anteriores. Verificar que o pacote público, o cache de recursos públicos e os pedidos de rede do modo local não contêm as métricas importadas. O primeiro acesso em outro perfil de navegador deve exibir anúncios públicos e zero registros pessoais. Antes de ativar a sincronização opcional, testar isolamento entre contas, expiração do vínculo, revogação e exclusão. [Armazenamento no navegador e segurança](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html)

## Critérios para comparar ferramentas

- Compatibilidade com Windows, Linux, CI e ambiente Cloud.
- Capacidade de executar testes e gerar saídas públicas sem segredos de produção.
- Custo de operação, número de serviços exigidos e facilidade de reverter.
- Preservação do estado v2, dos UIDs da agenda e dos dados privados locais.
- Cobertura de uma lacuna real, com demonstração em um teste ou medida antes da troca.

## Decisões em aberto

| Decisão | Evidência ou confirmação necessária |
| --- | --- |
| Qual versão de Python deve substituir a 3.12? | Rodar a suíte e gerar as saídas públicas no Windows e no Linux. Conferir disponibilidade no Codex Cloud e no runner de produção. |
| Vale automatizar lint ou formatação no CI? | Medir o efeito no código existente, separar correções mecânicas e confirmar que a configuração também funciona para contribuições pelo Cloud. |
| Qual regra de merge pode ser exigida pelo GitHub? | Conferir como uma regra de PR ou de verificações obrigatórias afeta o monitor e o heartbeat, que atualizam `main` por automação. |
| A operação precisa trocar de agendador ou armazenamento? | Medir latência de execução, falhas de entrega e volume de commits de estado. Revisar se houver meta de latência ou retenção que o arranjo atual não consiga cumprir. |

Atualize o parecer quando mudar o suporte de um runtime, o custo de um serviço ou um requisito de operação. Em cada revisão, registre a data, as fontes, a decisão e a evidência que ainda falta.
