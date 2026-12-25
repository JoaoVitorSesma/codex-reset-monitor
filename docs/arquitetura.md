# Como ler o Reset Monitor

Para usar ou instalar o projeto, comece no [README](../README.md). Para contribuir, use o [guia de contribuição](../CONTRIBUTING.md). O [mapa em AGENTS.md](../AGENTS.md#mapa-do-projeto) lista a responsabilidade de cada módulo.

## Escolha o modo de execução

Todas as opções abaixo passam por [src/run_monitor.py](../src/run_monitor.py). Para reproduzir um problema com dados públicos sem rede, comece com `python src/run_monitor.py --viewer`.

| Modo | Entradas | Efeitos |
| --- | --- | --- |
| `--viewer` | Estado público local | Gera histórico e agenda em `build/`. |
| `--personal` | Agenda pública e métricas privadas desta máquina | Também grava o painel e as configurações locais em `build/privado/`. Pode reutilizar uma agenda local mais recente. |
| `--refresh` com um dos modos anteriores | Acrescenta consulta às fontes públicas | Atualiza a cópia em memória para exportação. Preserva o estado versionado e dispensa o Discord. |
| `--calendar` | Estado público local | Grava `state/agenda.ics`, um arquivo versionado. |
| Sem opções | Fontes públicas, estado e webhook | Pode enviar mensagens reais e gravar `state/alerts.json`. Com `TEST_DISCORD=true`, envia uma mensagem real de teste e encerra antes da coleta. |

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
| Saldo, anotações ou painel privado | [Painel pessoal](../src/personal/) e [armazenamento local](../src/personal/storage.mjs) | [Coleta local](../tests/test_personal.py), [persistência](../tests/storage.test.mjs) e [cálculos de uso](../tests/insights.test.mjs) |
| Cópia e conflitos de anotações | [Prévia e escolhas](../src/personal/notes.js) e [validação e gravação](../src/personal/storage.mjs) | [Importação, repetição e substituição](../tests/import.test.mjs) |
| Transferência de métricas e preferências | [Formato e perfil](../src/personal/portability.mjs) e [prévia e seleção](../src/personal/transfer.js) | [Importação seletiva, totais e falhas](../tests/portability.test.mjs) e [isolamento do HTML privado](../tests/test_personal.py) |
| Site e importação pelo navegador | [Pacote estático](../src/site_export.py), [interface compartilhada](../src/personal/__init__.py) e [IndexedDB](../src/personal/site-store.mjs) | [Geração sem dados pessoais](../tests/test_site_export.py) e [transações](../tests/site-store.test.mjs) |
| Horários de coleta e falha técnica | [Configuração do Worker](../cloudflare/wrangler.toml), [detecção de falhas](../cloudflare/watchdog.js) e [workflow](../.github/workflows/monitor.yml) | [Worker](../cloudflare/worker.test.js) e [configuração do agendamento](../tests/test_scheduler_config.py) |
| Padrões de revisão e descoberta dos testes | [Comandos compartilhados](../scripts/check.py), [pytest](../pytest.ini) e [CI](../.github/workflows/tests.yml) | [Títulos de PR](../tests/test_check_title.py) e execução de `python scripts/check.py` |
| Avisos de segurança em pacotes Python | [Auditoria de dependências](auditoria.md) e [versões diretas](../requirements.txt) | [Consulta online em Linux e Windows](../.github/workflows/dependency-audit.yml) |

## Como investigar um aviso duplicado

Comece com `python -m pytest -q tests/test_delivery.py tests/test_state_store.py`. Siga o mesmo exemplo de teste pelas três decisões abaixo.

1. Em [`merge_signal_into_event`](../src/events.py), verifique se os sinais apontam para o mesmo evento e se houve promoção de previsão para confirmação.
2. Em [`collect`](../src/monitor.py), confira quantos avisos ficaram pendentes após consolidar a rodada. Em `main`, verifique quando o status entra em `notified_statuses`.
3. Em [`save_state`](../src/state_store.py), diferencie a gravação após cada confirmação da publicação pelo [workflow](../.github/workflows/monitor.yml). Nos [testes de entrega parcial](../tests/test_partial_delivery.py), acompanhe a retomada a partir do último estado salvo. O campo opcional `pending_source_id` referencia uma fonte pública do evento. Sua ausência em eventos antigos nunca dispara reenvio por si só.

## Limites entre as partes

- O Cloudflare aciona e observa o GitHub Actions. O monitor Python faz a coleta, entrega os avisos e salva o histórico. O Worker pode avisar sobre falhas independentemente do Python.
- O visualizador e a agenda leem eventos públicos. O painel privado combina esses eventos com métricas e anotações do dispositivo, usando uma saída própria em `build/privado/`.
- Use `python src/run_monitor.py --viewer` para reproduzir a saída pública offline. Rode `python scripts/check.py` para a suíte compartilhada com o CI.

Em [docs/plans/](plans/) ficam as próximas entregas. Em [docs/decisoes/](decisoes/) ficam as escolhas de arquitetura e ferramentas com sua justificativa.
