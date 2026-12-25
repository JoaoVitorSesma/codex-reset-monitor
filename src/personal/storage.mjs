// Só o painel privado lê e grava esta chave. A versão v1 guarda um array.
const journalKey = "reset-monitor:entries:v1";
const entryFields = {
  reading: ["period", "used", "reset"],
  cost: ["currency", "cents"],
  banked: [],
  redeemed: ["deadline", "offerId"],
};

function validInstant(value) {
  return Number.isSafeInteger(value) && value > 0 && value <= 253402300799;
}

function validLocalId(value) {
  return typeof value === "string" && /^(?:local-[a-f0-9]{32}|legacy-\d{1,12}-\d{1,12})$/.test(value);
}

function validEntry(row) {
  if (!row || typeof row.kind !== "string" || !Object.hasOwn(entryFields, row.kind)) return false;
  const allowed = ["kind", "at", "product", "manual", "id", ...entryFields[row.kind]];
  if (Object.keys(row).some(key => !allowed.includes(key))) return false;
  if (!validInstant(row.at) || row.manual !== true || !["codex", "claude", "chatgpt"].includes(row.product)) return false;
  if (row.kind === "reading") {
    return ["5h", "7d"].includes(row.period) && Number.isFinite(row.used) && row.used >= 0 && row.used <= 100 &&
      (row.reset == null || (validInstant(row.reset) && row.reset > row.at));
  }
  if (row.kind === "cost") {
    return ["BRL", "USD"].includes(row.currency) && Number.isSafeInteger(row.cents) &&
      row.cents > 0 && row.cents <= 1_000_000_000;
  }
  if (row.kind === "redeemed") {
    if (row.deadline !== undefined && !validInstant(row.deadline)) return false;
    if (row.offerId !== undefined) {
      return validInstant(row.deadline) && typeof row.offerId === "string" &&
        (validLocalId(row.offerId) || /^[a-f0-9]{24}$/.test(row.offerId));
    }
  }
  return true;
}

function journalEntries(rows) {
  if (!Array.isArray(rows)) throw new Error("Formato de registros inválido.");
  const ids = new Set();
  return rows.map((row, index) => {
    if (!validEntry(row)) throw new Error("Registro inválido.");
    // Registros v1 sem ID recebem uma chave estável até a primeira gravação.
    const id = row.id === undefined ? "legacy-" + row.at + "-" + index : row.id;
    if (!validLocalId(id) || ids.has(id)) throw new Error("Identificador inválido ou repetido.");
    ids.add(id);
    return {...row, id};
  });
}

export function readJournal(storage) {
  const raw = storage.getItem(journalKey);
  return {raw, entries:journalEntries(raw === null ? [] : JSON.parse(raw))};
}

export function writeJournal(storage, previous, rows) {
  const entries = journalEntries(rows);
  const raw = JSON.stringify(entries);
  if (!previous || storage.getItem(journalKey) !== previous.raw) {
    throw new Error("Recarregue o painel antes de alterar os registros.");
  }
  storage.setItem(journalKey, raw);
  return {raw, entries};
}

const backupFormat = "reset-monitor:manual";

export function exportJournal(journal, now) {
  return JSON.stringify({
    format:backupFormat, version:1, exportedAt:now, entries:journalEntries(journal.entries),
  });
}

// A prévia não grava. Somente IDs ausentes podem ser acrescentados após confirmação.
export function previewJournal(text, journal) {
  const file = JSON.parse(text);
  if (file?.format !== backupFormat || file.version !== 1 || !validInstant(file.exportedAt) ||
      Object.keys(file).length !== 4 || !Array.isArray(file.entries) ||
      file.entries.some(row => !validLocalId(row?.id))) {
    throw new Error("Cópia de anotações inválida.");
  }
  const existing = new Map(journal.entries.map(row => [row.id, row]));
  const additions = [];
  let repeated = 0, conflicts = 0;
  for (const row of journalEntries(file.entries)) {
    const current = existing.get(row.id);
    if (!current) additions.push(row);
    else if (Object.keys(row).length === Object.keys(current).length &&
             Object.keys(row).every(key => row[key] === current[key])) repeated++;
    else conflicts++;
  }
  return {exportedAt:file.exportedAt, additions, repeated, conflicts};
}
