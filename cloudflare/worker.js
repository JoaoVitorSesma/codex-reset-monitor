import { githubRepository, latestRun } from "./github.js";
import { controlledWatchdogTestPayload, runScheduledCycle, sendDiscord } from "./watchdog.js";

function bearerToken(request) {
  const value = request.headers.get("Authorization") || "";
  return value.startsWith("Bearer ") ? value.slice(7) : "";
}

export default {
  async scheduled(_controller, env, ctx) {
    ctx.waitUntil(runScheduledCycle(env));
  },

  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/watchdog-test") {
      if (request.method !== "POST") {
        return Response.json(
          { ok: false, error: "method_not_allowed" },
          { status: 405, headers: { Allow: "POST" } },
        );
      }

      if (!env.WATCHDOG_TEST_TOKEN) {
        return Response.json(
          { ok: false, error: "watchdog_test_disabled" },
          { status: 404 },
        );
      }

      if (bearerToken(request) !== env.WATCHDOG_TEST_TOKEN) {
        return Response.json(
          { ok: false, error: "unauthorized" },
          { status: 401 },
        );
      }

      try {
        await sendDiscord(env, controlledWatchdogTestPayload());
        return Response.json({
          ok: true,
          test: "watchdog_direct_discord",
          state_changed: false,
        });
      } catch {
        return Response.json(
          { ok: false, error: "Não foi possível confirmar o teste no Discord." },
          { status: 500 },
        );
      }
    }

    // Lightweight manual health endpoint. It never exposes secrets.
    try {
      const run = await latestRun(env);
      return Response.json({
        ok: true,
        scheduler: "cloudflare",
        repository: githubRepository(env),
        latest_run: run
          ? {
              id: run.id,
              status: run.status,
              conclusion: run.conclusion,
              created_at: run.created_at,
            }
          : null,
      });
    } catch {
      return Response.json(
        { ok: false, error: "Não foi possível consultar a execução no GitHub." },
        { status: 500 },
      );
    }
  },
};
