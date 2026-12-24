import assert from "node:assert/strict";
import test from "node:test";

import worker from "./worker.js";
import {
  controlledWatchdogTestPayload,
  maybeAlertFailedRun,
  maybeAlertStaleRun,
  maybeSendRecovery,
  runScheduledCycle,
  sendDiscord,
} from "./watchdog.js";

function jsonResponse(body, init = {}) {
  return new Response(JSON.stringify(body), {
    status: init.status || 200,
    headers: { "Content-Type": "application/json" },
  });
}

function makeEnv(overrides = {}) {
  return {
    GITHUB_TOKEN: "test-github-token",
    DISCORD_WEBHOOK_URL: "https://discord.example/webhook",
    GITHUB_REPOSITORY: "example/reset-monitor",
    GITHUB_WORKFLOW: "monitor.yml",
    GITHUB_REF: "main",
    WATCHDOG_STALE_MINUTES: "40",
    ...overrides,
  };
}

test("pede confirmação sem perder os parâmetros do webhook", async () => {
  const env = makeEnv({ DISCORD_WEBHOOK_URL: "https://discord.example/test?thread_id=123&wait=false" });
  let request;
  await sendDiscord(env, controlledWatchdogTestPayload(), async (url, options) => {
    request = { url: new URL(url), options };
    return jsonResponse({ id: "1234" });
  });
  assert.deepEqual(request.url.searchParams.getAll("wait"), ["true"]);
  assert.equal(request.url.searchParams.get("thread_id"), "123");
  assert.equal(request.options.redirect, "error");
  assert.ok(request.options.signal instanceof AbortSignal);
  assert.deepEqual(JSON.parse(request.options.body).allowed_mentions, { parse: [] });
});

test("resposta sem confirmação não consome deduplicação nem fecha o incidente", async () => {
  const key = "watchdog:outage-open";
  const store = new Map([[key, "{}"]]);
  const env = makeEnv({
    WATCHDOG_KV: {
      get: k => store.get(k),
      put: (k, v) => store.set(k, v),
      delete: k => store.delete(k),
    },
  });
  const failed = { id: 1, status: "completed", conclusion: "failure" };
  const healthy = { ...failed, conclusion: "success" };
  for (const fetchImpl of [
    async () => new Response(null, { status: 204 }),
    async () => new Response("not json"),
    async () => jsonResponse({}),
    async () => jsonResponse({ id: " " }),
    async () => { throw new Error(env.DISCORD_WEBHOOK_URL); },
  ]) {
    await assert.rejects(maybeAlertFailedRun(env, failed, { fetchImpl }), /Discord watchdog/);
    await assert.rejects(maybeSendRecovery(env, healthy, { fetchImpl }), /Discord watchdog/);
    assert.deepEqual([...store], [[key, "{}"]]);
  }
  const fetchImpl = async () => jsonResponse({ id: "1234" });
  assert.equal(await maybeAlertFailedRun(env, failed, { fetchImpl }), true);
  assert.equal(await maybeAlertFailedRun(env, failed, { fetchImpl }), false);
  assert.equal(await maybeSendRecovery(env, healthy, { fetchImpl }), true);
  assert.equal(store.has(key), false);
});

test("o endpoint de teste omite a URL do webhook em falhas de rede", async (t) => {
  const env = makeEnv({ WATCHDOG_TEST_TOKEN: "test" });
  t.mock.method(globalThis, "fetch", async () => { throw new Error(env.DISCORD_WEBHOOK_URL); });
  const result = await worker.fetch(new Request("https://worker.example/watchdog-test", {
    method: "POST",
    headers: { Authorization: "Bearer test" },
  }), env);
  assert.equal(result.status, 500);
  assert.doesNotMatch(await result.text(), /discord\.example/);
});

test("o teste do Worker recusa método, configuração e credencial inválidos antes de usar a rede", async (t) => {
  const network = t.mock.method(globalThis, "fetch", async () => assert.fail("unexpected fetch"));
  for (const [method, token, authorization, status] of [
    ["GET", "test", "Bearer test", 405],
    ["POST", undefined, "Bearer undefined", 404],
    ["POST", "", "Bearer", 404],
    ["POST", "test", "Basic test", 401],
    ["POST", "test", "Bearer wrong", 401],
  ]) {
    const result = await worker.fetch(new Request("https://worker.example/watchdog-test", {
      method, headers: { Authorization: authorization },
    }), makeEnv({ WATCHDOG_TEST_TOKEN: token }));
    assert.equal(result.status, status);
    if (status === 405) assert.equal(result.headers.get("Allow"), "POST");
    assert.equal((await result.json()).ok, false);
  }
  assert.equal(network.mock.callCount(), 0);
});

test("a consulta pública omite erros internos da API do GitHub", async (t) => {
  const env = makeEnv();
  t.mock.method(globalThis, "fetch", async () => { throw new Error(env.GITHUB_TOKEN); });
  const result = await worker.fetch(new Request("https://worker.example/"), env);
  assert.equal(result.status, 500);
  const body = await result.json();
  assert.equal(body.ok, false);
  assert.equal(JSON.stringify(body).includes(env.GITHUB_TOKEN), false);
});

test("consulta e disparo autenticados bloqueiam redirecionamentos e limitam a espera", async () => {
  const requests = [];
  await runScheduledCycle(makeEnv(), { fetchImpl: async (url, options) => {
    requests.push([url, options]);
    return options.method === "POST" ? new Response(null, { status: 204 }) : jsonResponse({ workflow_runs: [] });
  } });
  assert.equal(requests.length, 2);
  for (const [url, options] of requests) {
    assert.equal(new URL(url).origin, "https://api.github.com");
    assert.equal(options.redirect, "error");
    assert.ok(options.signal instanceof AbortSignal);
  }
});

test("consulta e dispara o workflow configurado para a instalação", async () => {
  const env = makeEnv({
    GITHUB_REPOSITORY: "equipe/fork",
    GITHUB_WORKFLOW: "coleta.yml",
    GITHUB_REF: "stable",
  });
  const requests = [];
  const fetchImpl = async (url, options) => {
    requests.push([url, options]);
    return options.method === "POST"
      ? new Response(null, { status: 204 })
      : jsonResponse({ workflow_runs: [] });
  };

  await runScheduledCycle(env, { fetchImpl });

  const base = "https://api.github.com/repos/equipe/fork/actions/workflows/coleta.yml";
  assert.deepEqual(requests.map(([url]) => url), [
    `${base}/runs?per_page=1`,
    `${base}/dispatches`,
  ]);
  assert.deepEqual(JSON.parse(requests[1][1].body), {
    ref: "stable",
    inputs: { send_test: false },
  });
});

test("one outage notification when both lookup and dispatch fail across multiple cycles", async () => {
  const store = new Map();
  const env = makeEnv({
    WATCHDOG_KV: { get: (key) => store.get(key), put: (key, value) => store.set(key, value) },
  });
  const messages = [];
  const fetchImpl = async (url, options) => {
    if (url === `${env.DISCORD_WEBHOOK_URL}?wait=true`) {
      messages.push(JSON.parse(options.body));
      return jsonResponse({ id: "123456789" });
    }
    return new Response("unavailable", { status: 503 });
  };
  for (let i = 0; i < 2; i++) {
    await assert.rejects(runScheduledCycle(env, { fetchImpl }), /dispatch failed/);
  }
  assert.equal(messages.length, 1);
  assert.match(messages[0].content, /iniciar a coleta/);
});

test("unavailable Discord does not block dispatch or generate a false GitHub alert", async () => {
  const env = makeEnv();
  const calls = [];
  const fetchImpl = async (url, options) => {
    if (url.endsWith("/dispatches")) {
      calls.push("dispatch");
      return new Response(null, { status: 204 });
    }
    if (url === `${env.DISCORD_WEBHOOK_URL}?wait=true`) {
      calls.push(JSON.parse(options.body).content);
      return new Response("unavailable", { status: 503 });
    }
    return jsonResponse({ workflow_runs: [{ id: 1, status: "completed", conclusion: "failure" }] });
  };
  await assert.rejects(runScheduledCycle(env, { fetchImpl }), /Discord watchdog/);
  assert.deepEqual(calls, ["🛑 Monitor · Falha na execução", "dispatch"]);
});

test("fresh run dispatches GitHub without Discord watchdog alert", async () => {
  const nowMs = Date.parse("2026-09-28T12:00:00Z");
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 1,
          created_at: "2026-09-28T11:50:00Z",
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(makeEnv(), { fetchImpl, nowMs });

  assert.equal(calls.filter((c) => c.url.startsWith("https://discord.example/")).length, 0);
  assert.equal(calls.filter((c) => c.url.includes("/dispatches")).length, 1);
});

test("stale run alerts Discord and still dispatches GitHub", async () => {
  const nowMs = Date.parse("2026-09-28T12:00:00Z");
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 2,
          created_at: "2026-09-28T11:15:00Z",
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(makeEnv(), { fetchImpl, nowMs });

  const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Coleta atrasada/);
  assert.equal(calls.filter((c) => c.url.includes("/dispatches")).length, 1);
});

test("GitHub lookup failure alerts Discord and still attempts dispatch", async () => {
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return new Response("upstream unavailable", { status: 503 });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(makeEnv(), { fetchImpl, nowMs: Date.now() });

  const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Falha ao consultar o GitHub/);
  assert.equal(calls.filter((c) => c.url.includes("/dispatches")).length, 1);
});

test("dispatch failure alerts Discord when lookup was healthy", async () => {
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 3,
          created_at: new Date().toISOString(),
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response("forbidden", { status: 403 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await assert.rejects(
    () => runScheduledCycle(makeEnv(), { fetchImpl, nowMs: Date.now() }),
    /workflow dispatch failed/,
  );

  const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Falha ao iniciar a coleta/);
});

test("controlled watchdog payload is clearly marked as a test", () => {
  const payload = controlledWatchdogTestPayload();
  assert.match(payload.content, /Teste do Cloudflare/);
  assert.deepEqual(payload.allowed_mentions, { parse: [] });
  assert.equal(payload.embeds[0].color, 0x94A3B8);
  assert.match(payload.embeds[0].description, /Nenhuma falha real foi detectada/);
});

test("watchdog-test endpoint requires token and sends direct Discord test", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  try {
    const env = makeEnv({ WATCHDOG_TEST_TOKEN: "secret-test-token" });

    const unauthorized = await worker.fetch(
      new Request("https://worker.example/watchdog-test", { method: "POST" }),
      env,
    );
    assert.equal(unauthorized.status, 401);

    const authorized = await worker.fetch(
      new Request("https://worker.example/watchdog-test", {
        method: "POST",
        headers: { Authorization: "Bearer secret-test-token" },
      }),
      env,
    );
    assert.equal(authorized.status, 200);
    const body = await authorized.json();
    assert.equal(body.ok, true);
    assert.equal(body.state_changed, false);

    const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
    assert.equal(discordCalls.length, 1);
    assert.match(discordCalls[0].body, /Teste do Cloudflare/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("stale helper returns false outside the stale window", async () => {
  const sent = await maybeAlertStaleRun(
    makeEnv(),
    {
      id: 10,
      created_at: "2026-09-28T11:50:00Z",
      status: "completed",
      conclusion: "success",
    },
    {
      nowMs: Date.parse("2026-09-28T12:00:00Z"),
      fetchImpl: async () => {
        throw new Error("Discord must not be called");
      },
    },
  );
  assert.equal(sent, false);
});


test("controlled failover mode skips Cloudflare dispatch without sending a false alert", async () => {
  const nowMs = Date.parse("2026-09-28T12:00:00Z");
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 20,
          created_at: "2026-09-28T11:50:00Z",
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  const result = await runScheduledCycle(
    makeEnv({ FAILOVER_TEST_MODE: "skip_dispatch" }),
    { fetchImpl, nowMs },
  );

  assert.equal(result.skipped_dispatch, true);
  assert.equal(calls.filter((c) => c.url.includes("/dispatches")).length, 0);
  assert.equal(calls.filter((c) => c.url.startsWith("https://discord.example/")).length, 0);
});


test("failed completed run alerts Discord and still dispatches next monitor", async () => {
  const nowMs = Date.parse("2026-09-28T12:00:00Z");
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 30,
          run_number: 300,
          html_url: "https://github.com/example/actions/runs/30",
          created_at: "2026-09-28T11:50:00Z",
          status: "completed",
          conclusion: "failure",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(makeEnv(), { fetchImpl, nowMs });

  const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Falha na execução/);
  assert.match(discordCalls[0].body, /failure/);
  assert.equal(calls.filter((c) => c.url.includes("/dispatches")).length, 1);
});

test("successful or in-progress run does not trigger failed-run alert", async () => {
  const fetchImpl = async () => {
    throw new Error("Discord must not be called");
  };

  assert.equal(
    await maybeAlertFailedRun(
      makeEnv(),
      { id: 31, status: "completed", conclusion: "success" },
      { fetchImpl },
    ),
    false,
  );
  assert.equal(
    await maybeAlertFailedRun(
      makeEnv(),
      { id: 32, status: "in_progress", conclusion: null },
      { fetchImpl },
    ),
    false,
  );
});

test("failed-run alert is deduplicated by KV", async () => {
  const store = new Map();
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) { store.set(key, value); },
  };
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), body: options.body });
    return jsonResponse({ id: "123456789" });
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 33,
    run_number: 303,
    status: "completed",
    conclusion: "failure",
    created_at: "2026-09-28T11:50:00Z",
  };

  assert.equal(await maybeAlertFailedRun(env, run, { fetchImpl }), true);
  assert.equal(await maybeAlertFailedRun(env, run, { fetchImpl }), false);
  assert.equal(calls.length, 1);
});

test("failed stale run emits failure alert instead of duplicate stale alert", async () => {
  const nowMs = Date.parse("2026-09-28T12:00:00Z");
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 34,
          run_number: 304,
          created_at: "2026-09-28T11:00:00Z",
          status: "completed",
          conclusion: "failure",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(makeEnv(), { fetchImpl, nowMs });

  const discordCalls = calls.filter((c) => c.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Falha na execução/);
  assert.doesNotMatch(discordCalls[0].body, /Coleta atrasada/);
});


test("failed-run KV marker is written only after Discord confirms delivery", async () => {
  const events = [];
  const store = new Map();
  const kv = {
    async get(key) {
      events.push(`kv.get:${key}`);
      return store.get(key) || null;
    },
    async put(key, value, options) {
      events.push(`kv.put:${key}`);
      assert.equal(options.expirationTtl, 21600);
      store.set(key, value);
    },
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 40,
    run_number: 340,
    status: "completed",
    conclusion: "failure",
    created_at: "2026-09-28T11:50:00Z",
  };
  const fetchImpl = async (url) => {
    assert.ok(String(url).startsWith("https://discord.example/"));
    events.push("discord");
    return jsonResponse({ id: "123456789" });
  };

  assert.equal(await maybeAlertFailedRun(env, run, { fetchImpl }), true);
  assert.deepEqual(events, [
    "kv.get:failed-run:40:failure",
    "discord",
    "kv.put:failed-run:40:failure",
  ]);

  events.length = 0;
  assert.equal(await maybeAlertFailedRun(env, run, { fetchImpl }), false);
  assert.deepEqual(events, ["kv.get:failed-run:40:failure"]);
});

test("failed-run Discord failure does not consume KV deduplication", async () => {
  const store = new Map();
  let putCount = 0;
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) {
      putCount += 1;
      store.set(key, value);
    },
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 41,
    run_number: 341,
    status: "completed",
    conclusion: "failure",
    created_at: "2026-09-28T11:50:00Z",
  };

  await assert.rejects(
    () => maybeAlertFailedRun(env, run, {
      fetchImpl: async () => new Response("discord unavailable", { status: 503 }),
    }),
    /Discord watchdog alert failed/,
  );
  assert.equal(putCount, 0);
  assert.equal(store.size, 0);

  assert.equal(
    await maybeAlertFailedRun(env, run, {
      fetchImpl: async () => jsonResponse({ id: "123456789" }),
    }),
    true,
  );
  assert.equal(putCount, 1);
  assert.equal(store.get("failed-run:41:failure"), "1");
});

test("stale-run KV marker is written only after Discord confirms delivery", async () => {
  const events = [];
  const store = new Map();
  const kv = {
    async get(key) {
      events.push(`kv.get:${key}`);
      return store.get(key) || null;
    },
    async put(key, value, options) {
      events.push(`kv.put:${key}`);
      assert.equal(options.expirationTtl, 21600);
      store.set(key, value);
    },
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 42,
    created_at: "2026-09-28T11:00:00Z",
    status: "completed",
    conclusion: "success",
  };
  const fetchImpl = async (url) => {
    assert.ok(String(url).startsWith("https://discord.example/"));
    events.push("discord");
    return jsonResponse({ id: "123456789" });
  };

  assert.equal(
    await maybeAlertStaleRun(env, run, {
      nowMs: Date.parse("2026-09-28T12:00:00Z"),
      fetchImpl,
    }),
    true,
  );
  assert.deepEqual(events, [
    "kv.get:stale-run:42",
    "discord",
    "kv.put:stale-run:42",
  ]);

  events.length = 0;
  assert.equal(
    await maybeAlertStaleRun(env, run, {
      nowMs: Date.parse("2026-09-28T12:00:00Z"),
      fetchImpl,
    }),
    false,
  );
  assert.deepEqual(events, ["kv.get:stale-run:42"]);
});

test("stale-run Discord failure does not consume KV deduplication", async () => {
  const store = new Map();
  let putCount = 0;
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) {
      putCount += 1;
      store.set(key, value);
    },
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 43,
    created_at: "2026-09-28T11:00:00Z",
    status: "completed",
    conclusion: "success",
  };
  const options = { nowMs: Date.parse("2026-09-28T12:00:00Z") };

  await assert.rejects(
    () => maybeAlertStaleRun(env, run, {
      ...options,
      fetchImpl: async () => new Response("discord unavailable", { status: 503 }),
    }),
    /Discord watchdog alert failed/,
  );
  assert.equal(putCount, 0);
  assert.equal(store.size, 0);

  assert.equal(
    await maybeAlertStaleRun(env, run, {
      ...options,
      fetchImpl: async () => jsonResponse({ id: "123456789" }),
    }),
    true,
  );
  assert.equal(putCount, 1);
  assert.equal(store.get("stale-run:43"), "1");
});


test("healthy cycles do not send recovery unless an earlier watchdog error was recorded", async () => {
  const store = new Map();
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) { store.set(key, value); },
    async delete(key) { store.delete(key); },
  };
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 50,
          run_number: 350,
          created_at: "2026-09-29T12:50:00Z",
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  await runScheduledCycle(
    makeEnv({ WATCHDOG_KV: kv }),
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:00:00Z") },
  );

  assert.equal(calls.filter((call) => call.url.startsWith("https://discord.example/")).length, 0);
  assert.equal(store.has("watchdog:outage-open"), false);
});

test("watchdog sends one recovery message after a failed run returns to normal", async () => {
  const store = new Map();
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) { store.set(key, value); },
    async delete(key) { store.delete(key); },
  };
  const calls = [];
  let phase = "failed";

  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      if (phase === "failed") {
        return jsonResponse({
          workflow_runs: [{
            id: 51,
            run_number: 351,
            html_url: "https://github.com/example/actions/runs/51",
            created_at: "2026-09-29T12:50:00Z",
            status: "completed",
            conclusion: "failure",
          }],
        });
      }
      return jsonResponse({
        workflow_runs: [{
          id: 52,
          run_number: 352,
          html_url: "https://github.com/example/actions/runs/52",
          created_at: "2026-09-29T13:05:00Z",
          status: "completed",
          conclusion: "success",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };

  const env = makeEnv({ WATCHDOG_KV: kv });

  await runScheduledCycle(
    env,
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:00:00Z") },
  );
  assert.equal(store.has("watchdog:outage-open"), true);

  phase = "healthy";
  await runScheduledCycle(
    env,
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:15:00Z") },
  );
  assert.equal(store.has("watchdog:outage-open"), false);

  await runScheduledCycle(
    env,
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:30:00Z") },
  );

  const discordCalls = calls.filter((call) => call.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 2);
  assert.match(discordCalls[0].body, /Falha na execução/);
  const failure = JSON.parse(discordCalls[0].body);
  const recovery = JSON.parse(discordCalls[1].body);
  assert.match(recovery.content, /Agendamento restabelecido/);
  assert.notEqual(failure.embeds[0].color, recovery.embeds[0].color);
  assert.equal(recovery.embeds[0].color, 0x14B8C8);
});

test("watchdog does not claim recovery while the same failure is still active", async () => {
  const store = new Map();
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) { store.set(key, value); },
    async delete(key) { store.delete(key); },
  };
  const calls = [];
  const fetchImpl = async (url, options = {}) => {
    calls.push({ url: String(url), method: options.method || "GET", body: options.body });
    if (String(url).includes("/runs?per_page=1")) {
      return jsonResponse({
        workflow_runs: [{
          id: 53,
          run_number: 353,
          created_at: "2026-09-29T12:50:00Z",
          status: "completed",
          conclusion: "failure",
        }],
      });
    }
    if (String(url).includes("/dispatches")) {
      return new Response(null, { status: 204 });
    }
    if (String(url).startsWith("https://discord.example/")) {
      return jsonResponse({ id: "123456789" });
    }
    throw new Error(`unexpected URL: ${url}`);
  };
  const env = makeEnv({ WATCHDOG_KV: kv });

  await runScheduledCycle(
    env,
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:00:00Z") },
  );
  await runScheduledCycle(
    env,
    { fetchImpl, nowMs: Date.parse("2026-09-29T13:15:00Z") },
  );

  const discordCalls = calls.filter((call) => call.url.startsWith("https://discord.example/"));
  assert.equal(discordCalls.length, 1);
  assert.match(discordCalls[0].body, /Falha na execução/);
  assert.equal(store.has("watchdog:outage-open"), true);
});

test("failed recovery delivery keeps the outage marker for a later retry", async () => {
  const store = new Map([
    ["watchdog:outage-open", JSON.stringify({
      type: "workflow_failure",
      title: "CODEX MONITOR — Falha na execução",
    })],
  ]);
  const kv = {
    async get(key) { return store.get(key) || null; },
    async put(key, value) { store.set(key, value); },
    async delete(key) { store.delete(key); },
  };
  const env = makeEnv({ WATCHDOG_KV: kv });
  const run = {
    id: 54,
    run_number: 354,
    status: "completed",
    conclusion: "success",
  };

  await assert.rejects(
    () => maybeSendRecovery(env, run, {
      fetchImpl: async () => new Response("discord unavailable", { status: 503 }),
    }),
    /Discord watchdog alert failed/,
  );
  assert.equal(store.has("watchdog:outage-open"), true);

  assert.equal(
    await maybeSendRecovery(env, run, {
      fetchImpl: async () => jsonResponse({ id: "123456789" }),
    }),
    true,
  );
  assert.equal(store.has("watchdog:outage-open"), false);
});
