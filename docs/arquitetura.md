# Como ler o Reset Monitor

Para usar ou instalar o projeto, comece no [README](../README.md). Para contribuir, use o [guia de contribuição](../CONTRIBUTING.md). O [mapa em AGENTS.md](../AGENTS.md#mapa-do-projeto) lista a responsabilidade de cada módulo.

## Da coleta até o aviso

1. Leia [src/run_monitor.py](../src/run_monitor.py) para identificar o modo de execução. A [automação do GitHub](../.github/workflows/monitor.yml) usa essa entrada para coletar e exportar a agenda.
2. Veja como [src/monitor.py](../src/monitor.py) registra as fontes, junta sinais e coordena uma rodada. Os parsers ficam em [src/sources/](../src/sources/) e a classificação fica em [src/classification.py](../src/classification.py).
3. Siga o evento até [src/events.py](../src/events.py) para entender agrupamento e identidade. O [armazenamento](../src/state_store.py) aplica migrações e grava o estado público.
4. Consulte [src/notifications.py](../src/notifications.py) para entender a mensagem e [src/discord.py](../src/discord.py) para a entrega. A [agenda](../src/agenda.py) usa os mesmos eventos públicos para gerar prazos e lembretes.

## Onde investigar uma mudança

| Se a mudança é sobre… | Abra primeiro | Confira com |
| --- | --- | --- |
| Uma nova fonte ou anúncio mal interpretado | [Coletores](../src/sources/) e [classificação](../src/classification.py) | [Anúncios](../tests/test_announcements.py) e [regras do monitor](../tests/test_monitor.py) |
| Aviso repetido ou promoção de previsão para confirmação | [Eventos](../src/events.py) e [rodada de coleta](../src/monitor.py) | [Entrega e deduplicação](../tests/test_delivery.py) e [estado](../tests/test_state_store.py) |
| Horário, fuso ou lembrete | [Agenda](../src/agenda.py) e [funções compartilhadas](../src/common.py) | [Agenda](../tests/test_agenda.py) e [mensagens do Discord](../tests/test_discord_time.py) |
| Histórico público e filtros | [Visualizador](../src/viewer/) | [Exportação sem entrega](../tests/test_delivery.py) e teste do HTML no navegador |
| Saldo, anotações ou painel privado | [Painel pessoal](../src/personal/) | [Coleta local](../tests/test_personal.py) e [cálculos de uso](../tests/insights.test.mjs) |
| Horários de coleta e falha técnica | [Configuração do Worker](../cloudflare/wrangler.toml), [detecção de falhas](../cloudflare/watchdog.js) e [workflow](../.github/workflows/monitor.yml) | [Worker](../cloudflare/worker.test.js) e [configuração do agendamento](../tests/test_scheduler_config.py) |

## Limites entre as partes

- O Cloudflare aciona e observa o GitHub Actions. O monitor Python faz a coleta, entrega os avisos e salva o histórico. O Worker pode avisar sobre falhas independentemente do Python.
- O visualizador e a agenda leem eventos públicos. O painel privado combina esses eventos com métricas e anotações do dispositivo, usando uma saída própria em `build/privado/`.
- Use `python src/run_monitor.py --viewer` para reproduzir a saída pública offline. Rode `python scripts/check.py` para a suíte compartilhada com o CI.

Em [docs/plans/](plans/) ficam as próximas entregas. Em [docs/decisoes/](decisoes/) ficam as escolhas de arquitetura e ferramentas com sua justificativa.
