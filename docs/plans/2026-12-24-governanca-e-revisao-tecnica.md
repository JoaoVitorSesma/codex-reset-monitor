# Plano inicial de manutenção do Reset Monitor

**Data** 24/12/2026 · **Base** reorganização iniciada no PR nº 21

Uma pessoa que chega ao repositório deve conseguir localizar o código de uma mudança, rodar as verificações e preparar um PR. Para cada ferramenta, o projeto precisa registrar por que ela serve hoje, que alternativa vale experimentar e qual evidência justificaria a troca.

## Entregas em ordem

| Etapa | Entrega | Critério para concluir |
| --- | --- | --- |
| 1. Planejar | Este documento no primeiro commit de manutenção. | As entregas, os critérios e as decisões em aberto estão registrados. |
| 2. Padronizar a contribuição | Guia de contribuição, mapa de leitura, convenções do editor e modelo de PR. | README, agentes e template apontam para as mesmas instruções. Uma mudança de exemplo tem branch, commit, validação e título de PR definidos. |
| 3. Reavaliar as ferramentas | Parecer com fontes oficiais e verificações locais reproduzíveis. | Cada escolha tem fundamento no uso atual do projeto e um critério para ser revista. Resultados locais e evidências pendentes estão identificados. |
| 4. Validar as mudanças candidatas | PR específico para comparar a versão Python candidata com a de referência em Windows e Linux, usando o mesmo conjunto de testes. | Dependências instaláveis, agenda e histórico gerados, invariantes de estado verificadas e versão anterior disponível para reversão. |
| 5. Aplicar as melhorias aprovadas | PR independente para cada mudança operacional ou de ferramenta. | O benefício foi medido, o custo de manutenção está claro e existe caminho de reversão. |

As três primeiras etapas cabem no PR de organização. As etapas 4 e 5 avaliam mudanças de dependências e produção separadamente. O [plano multiplataforma](2026-12-23-organizacao-e-painel-multiplataforma.md) segue como referência para o painel e a agenda.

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
