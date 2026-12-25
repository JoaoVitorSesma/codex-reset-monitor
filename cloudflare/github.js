const DEFAULTS = {
  repository: "JoaoVitorSesma/codex-reset-monitor",
  workflow: "monitor.yml",
  ref: "main",
};

export function githubRepository(env) {
  return env.GITHUB_REPOSITORY || DEFAULTS.repository;
}

function workflowUrl(env) {
  const workflow = env.GITHUB_WORKFLOW || DEFAULTS.workflow;
  return `https://api.github.com/repos/${githubRepository(env)}/actions/workflows/${workflow}`;
}

function githubOptions(env, headers = {}) {
  return {
    redirect: "error",
    signal: AbortSignal.timeout(15000),
    headers: {
      ...headers,
      "Accept": "application/vnd.github+json",
      "Authorization": `Bearer ${env.GITHUB_TOKEN}`,
      "X-GitHub-Api-Version": "2026-03-10",
      "User-Agent": "reset-monitor-cloudflare-scheduler/1.1",
    },
  };
}

export async function latestRun(env, fetchImpl = fetch) {
  const url = `${workflowUrl(env)}/runs?per_page=1`;
  const response = await fetchImpl(url, githubOptions(env));
  if (!response.ok) {
    throw new Error(`GitHub runs lookup failed: ${response.status}`);
  }
  const data = await response.json();
  return data.workflow_runs?.[0] || null;
}

export async function dispatchMonitor(env, fetchImpl = fetch) {
  const ref = env.GITHUB_REF || DEFAULTS.ref;
  const url = `${workflowUrl(env)}/dispatches`;

  const response = await fetchImpl(url, {
    method: "POST",
    ...githubOptions(env, { "Content-Type": "application/json" }),
    body: JSON.stringify({
      ref,
      inputs: {
        send_test: false,
      },
    }),
  });

  if (!response.ok) {
    throw new Error(`GitHub workflow dispatch failed: ${response.status}`);
  }
}
