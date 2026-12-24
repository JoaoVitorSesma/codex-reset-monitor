import { dispatchMonitor, latestRun } from "./github.js";

const WATCHDOG_OUTAGE_KEY = "watchdog:outage-open";
const DEFAULT_STALE_MINUTES = 40;

export async function sendDiscord(env, payload, fetchImpl = fetch) {
  if (!env.DISCORD_WEBHOOK_URL) throw new Error("Missing DISCORD_WEBHOOK_URL");
  let response;
  try {
    const url = new URL(env.DISCORD_WEBHOOK_URL);
    if (url.protocol !== "https:") throw new Error();
    url.searchParams.set("wait", "true");
    response = await fetchImpl(url.href, {
      method: "POST",
      redirect: "error",
      signal: AbortSignal.timeout(15000),
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  } catch {
    // O erro de transporte pode conter o segredo no caminho da URL.
    throw new Error("Discord watchdog alert failed: falha na comunicação");
  }
  if (!response.ok) {
    throw new Error(`Discord watchdog alert failed: ${response.status}`);
  }
  const message = await response.json().catch(() => null);
  if (typeof message?.id !== "string" || !/^[1-9]\d*$/.test(message.id)) {
    throw new Error("Discord watchdog alert failed: entrega sem confirmação");
  }
}

function brt(value) {
  if (!value || Number.isNaN(Date.parse(value))) return "Não informado";
  return new Intl.DateTimeFormat("pt-BR", {
    timeZone: "America/Sao_Paulo", dateStyle: "short", timeStyle: "short",
  }).format(new Date(value)) + " BRT";
}

function watchdogAlertPayload({ title, description, fields = [], color }) {
  return {
    username: "Reset Monitor",
    allowed_mentions: { parse: [] },
    content: title,
    embeds: [{
      description,
      color,
      fields,
      timestamp: new Date().toISOString(),
    }],
  };
}

export function controlledWatchdogTestPayload() {
  return watchdogAlertPayload({
    title: "🧪 Monitor · Teste do Cloudflare",
    description: "O Discord recebeu o teste direto do Cloudflare. Nenhuma falha real foi detectada.",
    color: 0x94A3B8,
  });
}

function runAgeMinutes(run, nowMs) {
  if (!run?.created_at) return null;
  return (nowMs - Date.parse(run.created_at)) / 60000;
}

function isRunStale(env, run, nowMs) {
  const ageMinutes = runAgeMinutes(run, nowMs);
  if (ageMinutes === null) return false;
  const staleMinutes = Number(env.WATCHDOG_STALE_MINUTES || DEFAULT_STALE_MINUTES);
  return ageMinutes >= staleMinutes;
}

function isCompletedHealthyRun(run) {
  return run?.status === "completed" && run?.conclusion === "success";
}

export async function markWatchdogOutage(env, incident) {
  if (!env.WATCHDOG_KV) return false;
  await env.WATCHDOG_KV.put(
    WATCHDOG_OUTAGE_KEY,
    JSON.stringify({
      ...incident,
      observed_at: new Date().toISOString(),
    }),
  );
  return true;
}

/**
 * Avisa sobre a recuperação de um incidente registrado no KV.
 * Retorna false se não houver recuperação a anunciar. Se o envio falhar,
 * propaga o erro e mantém o marcador para a próxima tentativa.
 */
export async function maybeSendRecovery(
  env,
  run,
  { fetchImpl = fetch } = {},
) {
  if (!env.WATCHDOG_KV || !isCompletedHealthyRun(run)) return false;

  const raw = await env.WATCHDOG_KV.get(WATCHDOG_OUTAGE_KEY);
  if (!raw) return false;

  let incident = {};
  try {
    incident = JSON.parse(raw);
  } catch {
    incident = { type: "watchdog_error", title: "Falha anterior do watchdog" };
  }

  await sendDiscord(env, watchdogAlertPayload({
    title: "📡 Monitor · Agendamento restabelecido",
    description: "O GitHub concluiu a última execução e o Cloudflare iniciou a próxima. Nenhuma ação necessária.",
    color: 0x14B8C8,
    fields: [
      {
        name: "Falha anterior",
        value: String(incident.title || incident.type || "Falha do watchdog").slice(0, 900),
        inline: false,
      },
      {
        name: "Execução saudável",
        value: run.html_url
          ? `#${run.run_number || run.id} — ${run.html_url}`
          : String(run.run_number || run.id || "desconhecida"),
        inline: false,
      },
    ],
  }), fetchImpl);

  await env.WATCHDOG_KV.delete(WATCHDOG_OUTAGE_KEY);
  return true;
}

export async function maybeAlertStaleRun(
  env,
  run,
  { nowMs = Date.now(), fetchImpl = fetch } = {},
) {
  if (!run?.created_at) return false;

  const staleMinutes = Number(env.WATCHDOG_STALE_MINUTES || DEFAULT_STALE_MINUTES);
  const ageMinutes = runAgeMinutes(run, nowMs);
  if (ageMinutes === null || ageMinutes < staleMinutes) return false;

  const alertKey = `stale-run:${run.id}`;
  if (env.WATCHDOG_KV) {
    const alreadySent = await env.WATCHDOG_KV.get(alertKey);
    if (alreadySent) return false;
  } else {
    // Without KV, alert only during the first 15-minute stale window so the
    // watchdog does not spam Discord on every cron tick.
    if (ageMinutes >= staleMinutes + 15) return false;
  }

  await sendDiscord(env, watchdogAlertPayload({
    title: "⌛ Monitor · Coleta atrasada",
    description: "Confira a fila do GitHub Actions. O Cloudflare continuará tentando iniciar a coleta.",
    color: 0xBC6A38,
    fields: [
      {
        name: "Última execução observada",
        value: brt(run.created_at),
        inline: false,
      },
      {
        name: "Tempo desde a execução",
        value: `~${Math.floor(ageMinutes)} min`,
        inline: true,
      },
      {
        name: "Último resultado",
        value: run.conclusion || run.status || "desconhecido",
        inline: true,
      },
    ],
  }), fetchImpl);

  if (env.WATCHDOG_KV) {
    await env.WATCHDOG_KV.put(alertKey, "1", { expirationTtl: 21600 });
  }

  return true;
}

export async function maybeAlertFailedRun(
  env,
  run,
  { fetchImpl = fetch } = {},
) {
  if (!run || run.status !== "completed") return false;

  const conclusion = String(run.conclusion || "").toLowerCase();
  if (!conclusion || conclusion === "success" || conclusion === "skipped") return false;

  const alertKey = `failed-run:${run.id}:${conclusion}`;
  if (env.WATCHDOG_KV) {
    const alreadySent = await env.WATCHDOG_KV.get(alertKey);
    if (alreadySent) return false;
  }

  await sendDiscord(env, watchdogAlertPayload({
    title: "🛑 Monitor · Falha na execução",
    description: "Avisos podem atrasar. Abra a execução no GitHub Actions e verifique a etapa com erro.",
    color: 0xE43F42,
    fields: [
      {
        name: "Execução",
        value: run.html_url ? `#${run.run_number || run.id} — ${run.html_url}` : String(run.run_number || run.id),
        inline: false,
      },
      {
        name: "Resultado",
        value: conclusion,
        inline: true,
      },
      {
        name: "Criado em",
        value: brt(run.created_at),
        inline: true,
      },
    ],
  }), fetchImpl);

  if (env.WATCHDOG_KV) {
    await env.WATCHDOG_KV.put(alertKey, "1", { expirationTtl: 21600 });
  }

  return true;
}

async function reportServiceFailure(env, type, alert, fetchImpl) {
  const raw = await env.WATCHDOG_KV?.get(WATCHDOG_OUTAGE_KEY);
  if (raw) {
    try {
      if (JSON.parse(raw).type === type) return;
    } catch {
      // Replace a damaged marker only after successful delivery.
    }
  }
  await sendDiscord(env, watchdogAlertPayload(alert), fetchImpl);
  await markWatchdogOutage(env, { type, title: alert.title });
}

async function checkLastRun(env, run, fetchImpl, nowMs) {
  const conclusion = String(run?.conclusion || "").toLowerCase();
  if (run?.status === "completed" && conclusion && !["success", "skipped"].includes(conclusion)) {
    if (await maybeAlertFailedRun(env, run, { fetchImpl })) {
      await markWatchdogOutage(env, {
        type: "workflow_failure", title: "Falha na execução", run_id: run.id, conclusion,
      });
    }
  } else if (isRunStale(env, run, nowMs)) {
    if (await maybeAlertStaleRun(env, run, { nowMs, fetchImpl })) {
      await markWatchdogOutage(env, {
        type: "stale_run", title: "Coleta atrasada", run_id: run.id,
      });
    }
  } else if (isCompletedHealthyRun(run)) {
    return run;
  }
  return null;
}

export async function runScheduledCycle(
  env,
  { fetchImpl = fetch, nowMs = Date.now() } = {},
) {
  // A delivery or KV error must not be misreported as a GitHub lookup failure
  // or prevent the next scheduled collection.
  let lookupFailed = false;
  const run = await latestRun(env, fetchImpl).catch(() => {
    lookupFailed = true;
    return null;
  });
  let healthyRun;
  let notificationError;
  try {
    healthyRun = await checkLastRun(env, run, fetchImpl, nowMs);
  } catch (error) {
    notificationError = error;
  }

  if (env.FAILOVER_TEST_MODE === "skip_dispatch") {
    if (notificationError) throw notificationError;
    return { skipped_dispatch: true };
  }

  try {
    await dispatchMonitor(env, fetchImpl);
  } catch (error) {
    await reportServiceFailure(env, "dispatch_failure", {
      title: "⛔ Monitor · Falha ao iniciar a coleta",
      description: "Verifique o acesso do Cloudflare ao GitHub Actions. O agendamento reserva segue ativo.",
      color: 0xB32955,
    }, fetchImpl);
    throw error;
  }

  if (notificationError) throw notificationError;
  if (lookupFailed) {
    await reportServiceFailure(env, "github_lookup_failure", {
      title: "🔎 Monitor · Falha ao consultar o GitHub",
      description: "O Cloudflare solicitou a próxima coleta. Confira no GitHub Actions se ela foi executada.",
      color: 0xA76451,
    }, fetchImpl);
  }
  if (healthyRun) await maybeSendRecovery(env, healthyRun, { fetchImpl });
  return { skipped_dispatch: false };
}
