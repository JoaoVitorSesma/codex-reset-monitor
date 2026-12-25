// A cópia é uma fotografia de um único computador. Nunca some duas origens.
const usageKey = "reset-monitor:usage:v1";
const legacyShared = "reset-monitor:shared:v1";
const usageFormat = "reset-monitor:usage";

function requireUsage(condition) {
  if (!condition) throw new Error("Dados de uso inválidos.");
}

function usageFields(value, keys) {
  requireUsage(value && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key)));
}

function usageTime(at) {
  return Number.isSafeInteger(at) && at > 0 && at < 10_000_000_000;
}

function checkPreferences(value) {
  usageFields(value, ["shared", "days"]);
  requireUsage(typeof value.shared === "boolean" && [1,7,30].includes(value.days));
}

function checkMetrics(metrics) {
  usageFields(metrics, ["generated", "partial", "tokens", "readings"]);
  const {generated, partial, tokens, readings} = metrics;
  requireUsage(usageTime(generated) && typeof partial === "boolean" && Array.isArray(readings));
  usageFields(tokens, ["codex", "claude"]);
  // Mesmo intervalo de 30 dias em Brasília usado pelo coletor Python.
  const dayOf = at => new Date((at - 10800) * 1000).toISOString().slice(0,10);
  const first = dayOf(generated - 29 * 86400);
  const last = dayOf(generated);
  for (const days of Object.values(tokens)) {
    requireUsage(days && typeof days === "object" && !Array.isArray(days));
    let total = 0;
    for (const [day, counts] of Object.entries(days)) {
      requireUsage(day >= first && day <= last && /^\d{4}-\d{2}-\d{2}$/.test(day) &&
        new Date(day + "T00:00:00Z").toISOString().slice(0,10) === day);
      requireUsage(Array.isArray(counts) && counts.length === 3);
      for (const n of counts) {
        requireUsage(Number.isSafeInteger(n) && n >= 0);
        total += n;
      }
    }
    requireUsage(Number.isSafeInteger(total));
  }
  const seen = new Set();
  for (const row of readings) {
    usageFields(row, ["product", "period", "at", "used", "reset"]);
    requireUsage(["codex","claude"].includes(row.product) && ["5h","7d"].includes(row.period));
    requireUsage(usageTime(row.at) && row.at <= generated && dayOf(row.at) >= first);
    requireUsage(Number.isFinite(row.used) && row.used >= 0 && row.used <= 100);
    requireUsage(row.reset === null || (Number.isFinite(row.reset) && row.reset > 0 && row.reset < 10_000_000_000));
    const key = row.product + ":" + row.period + ":" + row.at;
    requireUsage(!seen.has(key));
    seen.add(key);
  }
}

// No HTML local, "partial" se refere à agenda pública. Só "skipped" mede falhas de leitura.
export function incompleteUsage(source) {
  return Object.hasOwn(source, "skipped") ? source.skipped > 0 : source.partial;
}

export function exportUsage(source, settings, now) {
  const metrics = source && {
    generated:source.generated, partial:incompleteUsage(source),
    tokens:{codex:source.tokens.codex, claude:source.tokens.claude},
    readings:source.readings.map(({product, period, at, used, reset}) => ({product, period, at, used, reset})),
  };
  const preferences = settings && {shared:settings.shared, days:settings.days};
  const file = {format:usageFormat, version:1, exportedAt:now, metrics, preferences};
  validateUsage(file);
  return JSON.stringify(file);
}

function validateUsage(file) {
  usageFields(file, ["format", "version", "exportedAt", "metrics", "preferences"]);
  requireUsage(file.format === usageFormat && file.version === 1 && usageTime(file.exportedAt));
  requireUsage(file.metrics || file.preferences);
  if (file.preferences !== null) checkPreferences(file.preferences);
  if (file.metrics !== null) {
    checkMetrics(file.metrics);
    requireUsage(file.metrics.generated <= file.exportedAt);
  }
}

export function previewUsage(text) {
  const file = JSON.parse(text);
  validateUsage(file);
  return file;
}

export function selectMetrics(local, profile) {
  return profile.useCopy ? profile.metrics : local;
}

export function withImport(profile, file, selected) {
  requireUsage(selected.metrics || selected.preferences);
  requireUsage(!selected.metrics || file.metrics);
  requireUsage(!selected.preferences || file.preferences);
  return {
    ...profile,
    preferences:selected.preferences ? file.preferences : profile.preferences,
    metrics:selected.metrics ? file.metrics : profile.metrics,
    useCopy:selected.metrics || profile.useCopy,
  };
}

function checkProfile(profile) {
  usageFields(profile, ["preferences","metrics","useCopy"]);
  checkPreferences(profile.preferences);
  if (profile.metrics !== null) checkMetrics(profile.metrics);
  requireUsage(typeof profile.useCopy === "boolean" && (!profile.useCopy || profile.metrics));
}

export function readProfile(storage) {
  const raw = storage.getItem(usageKey);
  if (raw === null) {
    const shared = storage.getItem(legacyShared) === "true";
    return {raw, preferences:{shared,days:7}, metrics:null, useCopy:false};
  }
  const profile = JSON.parse(raw);
  checkProfile(profile);
  return {...profile, raw};
}

// A preferência e a cópia mudam em uma única gravação. A chave das anotações é independente.
export function saveProfile(storage, previous, next) {
  const {preferences, metrics, useCopy} = next;
  const profile = {preferences, metrics, useCopy};
  checkProfile(profile);
  const raw = JSON.stringify(profile);
  requireUsage(storage.getItem(usageKey) === previous.raw);
  storage.setItem(usageKey, raw);
  return {...profile, raw};
}
