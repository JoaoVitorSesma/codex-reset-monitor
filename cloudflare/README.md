# Agendamento no Cloudflare

O Worker inicia o **Reset Monitor** no GitHub Actions a cada 15 minutos, nos minutos 07, 22, 37 e 52 em UTC. O GitHub roda cinco minutos depois como reserva e pula a coleta quando encontra um disparo saudável nos últimos dez minutos. A coleta de anúncios, a agenda e o histórico são gerados pelo GitHub Actions.

| Arquivo | Responsabilidade |
| --- | --- |
| `worker.js` | Entrada HTTP e do cron. |
| `github.js` | Consulta da última execução e disparo do workflow. |
| `watchdog.js` | Alertas, deduplicação e recuperação. |
| `wrangler.toml` | Cron, destino no GitHub e vínculo de KV. |

## Configurar e publicar

1. Confira `GITHUB_REPOSITORY`, `GITHUB_WORKFLOW` e `GITHUB_REF` na seção `[vars]` de `wrangler.toml`. Em outra instalação, aponte essas variáveis para o repositório de destino e vincule o namespace KV dessa instalação a `WATCHDOG_KV`.
2. Crie um token de acesso refinado no GitHub com permissão **Actions: Read and write** apenas no repositório de destino. Use esse token em `GITHUB_TOKEN` e o webhook em `DISCORD_WEBHOOK_URL`.
3. Na pasta `cloudflare/`, entre pelo Wrangler e publique. Informe os segredos nos prompts.

```sh
npx wrangler login
npx wrangler secret put GITHUB_TOKEN
npx wrangler secret put DISCORD_WEBHOOK_URL
npx wrangler deploy
```

No Windows, se precisar usar o cofre do sistema para o login, execute `npx wrangler login --use-keyring`. Depois do próximo disparo previsto, confira no GitHub Actions uma execução de **Reset Monitor** com evento `workflow_dispatch`. A raiz da URL do Worker devolve o estado da execução mais recente.

Mantenha `fetch_redirect_error` em [wrangler.toml](wrangler.toml) enquanto a data de compatibilidade for anterior a 22/12/2026. Sem essa opção, o Worker rejeita as chamadas com `redirect: "error"` antes de consultar o GitHub ou enviar ao Discord. Após publicar, confira se a raiz responde HTTP 200 com `ok: true` e se o ID corresponde à última execução do monitor. [Compatibilidade do Cloudflare](https://developers.cloudflare.com/workers/runtime-apis/request/)

## Alertas técnicos

As consultas e os disparos autenticados no GitHub têm limite de 15 segundos por requisição e recusam redirecionamentos. Em caso de falha, a raiz do Worker e a rota de teste devolvem uma mensagem fixa, sem repassar detalhes de exceções. A rota `/watchdog-test` só aceita POST com o token de teste configurado e válido.

O Worker avisa sobre atrasos, execuções com falha e erros ao consultar ou acionar o GitHub. Quando consulta e disparo falham juntos, o erro de disparo tem prioridade. Uma falha de envio ao Discord mantém a ocorrência elegível para outra tentativa.

- Com `WATCHDOG_KV`, o aviso de atraso ou falha de uma execução é deduplicado por seis horas. Falhas consecutivas do mesmo tipo ao consultar ou iniciar a coleta compartilham um aviso enquanto a ocorrência estiver aberta.
- Sem o vínculo KV, o aviso de atraso sai apenas na primeira janela de 15 minutos. Outros avisos de falha podem se repetir.
- O Worker solicita `wait=true` e exige o ID da mensagem do Discord antes de gravar o marcador no KV. Se o GitHub concluir uma rodada com sucesso e aceitar o próximo disparo, o Worker envia **📡 Monitor · Agendamento restabelecido** e limpa o marcador após a confirmação dessa entrega.
- Uma resposta vazia, inválida ou sem ID deixa a entrega sem confirmação. O aviso permanece elegível para nova tentativa enquanto a condição persistir. Se a mensagem chegou e a resposta se perdeu, o aviso pode se repetir. A publicação do Worker é separada do merge do código.

## Testes

Na raiz do projeto, execute `node --test cloudflare/worker.test.js` para simular o GitHub, o Discord e o KV.

### Teste direto no Discord

Na pasta `cloudflare/`, configure um valor aleatório em `WATCHDOG_TEST_TOKEN` com `npx wrangler secret put WATCHDOG_TEST_TOKEN`. Envie um `POST` para `/watchdog-test` na URL publicada, usando o mesmo valor no cabeçalho `Authorization: Bearer`. Em PowerShell, com o token e a URL do Worker na sessão, execute

```powershell
$headers = @{ Authorization = "Bearer $watchdogToken" }
Invoke-RestMethod -Method Post -Uri "$workerUrl/watchdog-test" -Headers $headers
```

A resposta deve ter `ok: true` e `state_changed: false`. O Discord recebe **🧪 Monitor · Teste do Cloudflare**. Remova `WATCHDOG_TEST_TOKEN` com `npx wrangler secret delete WATCHDOG_TEST_TOKEN` quando encerrar o teste.

### Teste do agendamento reserva

Na pasta `cloudflare/`, use `npx wrangler secret put FAILOVER_TEST_MODE` e informe `skip_dispatch` no prompt. No próximo horário, o Worker verifica a saúde e pula o disparo. Confira a execução com evento `schedule` no GitHub Actions, com os jobs `gate` e `monitor` concluídos. Remova a flag com `npx wrangler secret delete FAILOVER_TEST_MODE` para retomar os disparos externos.
