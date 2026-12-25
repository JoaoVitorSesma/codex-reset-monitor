const $ = selector => document.querySelector(selector);
const data = JSON.parse($("#data").textContent);
const int = n => n.toLocaleString("pt-BR");
const pct = n => n.toLocaleString("pt-BR", {maximumFractionDigits:2}) + "%";
const names = {codex:"Codex", claude:"Claude", chatgpt:"ChatGPT"};
const dateFmt = new Intl.DateTimeFormat("pt-BR", {dateStyle:"short", timeStyle:"short", timeZone:"America/Sao_Paulo"});
const date = at => dateFmt.format(at * 1000);
const isoDay = at => new Date((at - 3 * hour) * 1000).toISOString().slice(0,10);
const seconds = () => Math.floor(Date.now() / 1000);
const money = (amount, currency) => (amount / 100).toLocaleString("pt-BR", {style:"currency", currency});
const productNote = {
  codex:"Limites informados pelo Codex. Em planos com franquia compartilhada, parte do uso do ChatGPT pode estar incluída.",
  claude:"Tokens do Claude Code neste computador. Para ver os limites, use a linha de status ou registre os percentuais exibidos em Uso.",
  chatgpt:"Use Configurações → Uso no ChatGPT para registrar a leitura. Não some uma franquia compartilhada com a do Codex.",
};
const labels = {
  likely:"Reset previsto", banked:"Prazo de resgate", promotion:"Fim da promoção",
  confirmed:"Reset confirmado", cycle:"Renovação normal", redeemed:"Resgate registrado",
  mixed:"Eventos simultâneos",
};
const colors = {likely:"#b98310", banked:"#773ec4", promotion:"#da2377", cycle:"#5365a4"};
const sharedKey = "reset-monitor:shared:v1";
let journal;
let product = "codex";
const form = $("#record"), fields = form.elements;
let selectedOffer;
try {
  journal = readJournal(localStorage);
  $("#shared").checked = localStorage.getItem(sharedKey) === "true";
} catch {
  $("#storageError").textContent = "Não foi possível ler os dados locais. A gravação de registros está bloqueada para preservar os dados. Confira o armazenamento e recarregue o painel.";
  journal = null;
  $("#shared").disabled = true;
}

function put(parent, tag, text, className = "") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = className;
  parent.append(el);
  return el;
}

function save(next) {
  try {
    journal = writeJournal(localStorage, journal, next);
  } catch {
    const target = $("dialog").open ? $("#formError") : $("#storageError");
    target.textContent = "Alteração não salva. Confira o armazenamento ou recarregue se editou em outra aba.";
    return false;
  }
  $("#storageError").textContent = "";
  $("#notice").dataset.success = "true";
  $("#notice").textContent = "Registros locais atualizados.";
  render();
  return true;
}

function downloadFile(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 3000);
}

function downloadDate(item) {
  // Single-event export contains only a label and clock times, never a balance.
  const stamp = at => new Date(at * 1000).toISOString().replace(/[-:]/g, "").slice(0,15) + "Z";
  const owner = item.product || product;
  const name = names[owner] + " · " + labels[item.kind] + (item.period ? " " + item.period : "");
  const lines = ["BEGIN:VCALENDAR","VERSION:2.0","PRODID:-//Reset Monitor//PT","BEGIN:VEVENT",
    "UID:" + (item.id || owner + "-" + item.kind + "-" + (item.period || "") + "-" + item.at) + "@reset-monitor.local",
    "SUMMARY:" + name, "DTSTAMP:" + stamp(seconds()), "DTSTART:" + stamp(item.at), "DTEND:" + stamp(item.at + 300),
    "TRANSP:TRANSPARENT", item.kind === "likely" ? "STATUS:TENTATIVE" : "STATUS:CONFIRMED"];
  const alarms = ["banked", "promotion"].includes(item.kind) ? [24,1] : [1];
  if (item.kind === "banked" && new Date((item.at - 3*hour)*1000).getUTCHours() < 8) alarms.splice(1, 0, 12);
  for (const h of alarms) {
    lines.push("BEGIN:VALARM","TRIGGER:-PT" + h + "H","ACTION:DISPLAY","DESCRIPTION:" + name,"END:VALARM");
  }
  lines.push("END:VEVENT","END:VCALENDAR","");
  downloadFile(new Blob([lines.join("\r\n")], {type:"text/calendar;charset=utf-8"}), owner + "-" + item.kind + ".ics");
}

const maxBackupBytes = 5 * 1024 * 1024;
const backupStatus = $("#backupStatus");
$("#exportNotes").disabled = $("#chooseNotes").disabled = !journal;
if (!journal) backupStatus.textContent = "As anotações deste navegador não estão disponíveis.";

$("#exportNotes").onclick = () => {
  try {
    const current = readJournal(localStorage);
    if (!current.entries.length) {
      backupStatus.textContent = "Nenhuma anotação para exportar.";
      return;
    }
    const file = new Blob([exportJournal(current, seconds())], {type:"application/json"});
    if (file.size > maxBackupBytes) {
      backupStatus.textContent = "A cópia ultrapassa o limite de 5 MiB.";
      return;
    }
    downloadFile(file, "reset-monitor-anotacoes-" + isoDay(seconds()) + ".json");
    backupStatus.textContent = "Download solicitado. Registros na cópia: " + current.entries.length + ".";
  } catch {
    backupStatus.textContent = "Não foi possível gerar a cópia. Confira os registros e tente novamente.";
  }
};

function closePreview(message) {
  $("#preview").hidden = true;
  $("#applyNotes").onclick = null;
  backupStatus.textContent = message;
}

$("#cancelNotes").onclick = () => closePreview("Importação cancelada. Nenhum registro alterado.");
$("#chooseNotes").onclick = () => $("#notesFile").click();
$("#notesFile").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  closePreview("Conferindo a cópia…");
  $("#chooseNotes").disabled = true;
  try {
    if (file.size > maxBackupBytes) throw new Error();
    const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
    const previous = journal;
    const {additions, repeated, conflicts, exportedAt} = previewJournal(text, previous);
    backupStatus.textContent = "Cópia de " + date(exportedAt) + " BRT";
    $("#summary").textContent = "Novos: " + additions.length + " · Repetidos: " + repeated + " · Conflitos: " + conflicts;
    $("#breakdown").textContent = Object.entries(names).flatMap(([key, name]) => {
      const count = additions.filter(row => row.product === key).length;
      return count ? [name + " (" + count + ")"] : [];
    }).join(" · ");
    $("#conflict").hidden = !conflicts;
    $("#applyNotes").hidden = !additions.length;
    $("#cancelNotes").textContent = additions.length ? "Cancelar" : "Fechar";
    $("#preview").hidden = false;
    $("#applyNotes").onclick = () => {
      if (journal !== previous || !save([...previous.entries, ...additions])) {
        closePreview("Não foi possível importar. Confira o espaço disponível e recarregue o painel.");
        return;
      }
      closePreview("Importação concluída. Registros adicionados: " + additions.length + ".");
    };
  } catch {
    closePreview("Cópia inválida ou incompatível. Escolha um JSON do painel de até 5 MiB. Nenhuma alteração feita.");
  } finally {
    $("#chooseNotes").disabled = false;
  }
};

function showWindows(windows, now) {
  const panel = $("#windows");
  panel.replaceChildren();
  windows.forEach((w,i) => {
    const row = put(panel,"div","","window");
    const header = put(row,"div","","pair");
    const period = Object.keys(periods)[i];
    put(header,"strong",periods[period]);
    if (!w) {
      const add = put(header,"button","Registrar percentual","link");
      add.onclick = () => openForm("reading", period);
      put(row,"p","Sem leitura para esta janela.","muted");
      return;
    }
    put(header,"strong",w.stale ? "Última leitura · " + pct(w.used) + " usados" :
      pct(w.used) + " usados · " + pct(w.remaining) + " livres");
    const progress = put(row,"progress","");
    progress.max = 100;
    progress.value = w.used;
    progress.setAttribute("aria-label", "Consumo · " + periods[period]);
    progress.style.setProperty("--bar", w.stale ? "#8792a7" : w.used >= 85 ? "#c55322" : "#5136df");
    const when = w.stale ? "Leitura antiga · atualize antes de decidir" :
      w.reset > now ? "Renova em " + date(w.reset) : "Renovação sem horário informado";
    put(row,"p",when);
    const origin = product === "chatgpt" && w.product === "codex" ? " do Codex · franquia compartilhada" : "";
    put(row,"p","Leitura " + (w.kind ? "manual" : "local") + origin + " de " + date(w.at) +
      (w.previous ? " · Antes " + pct(w.previous.used) + " em " + date(w.previous.at) : ""),"muted");
  });
}

function offerLabel(item) {
  if (!item.position) return "";
  const origin = item.manual ? "manual" : "pública";
  return " · Oferta " + item.position + " de " + item.count + " (" + origin + ")";
}

function showDates(upcoming, now) {
  const panel = $("#dates");
  panel.replaceChildren();
  $("#coverage").textContent = (data.updated ? "Fontes públicas em " + date(data.updated) : "Sem atualização pública") +
    (data.partial ? " · Coleta parcial" : "");
  if (!upcoming.length) put(panel,"p","Nenhum prazo futuro com horário conhecido.","item");
  for (const item of upcoming) {
    const line = put(panel,"div","","item");
    const content = put(line,"div","","date");
    content.style.setProperty("--tag", colors[item.kind]);
    const head = put(content,"div","","pair");
    put(head,"strong", labels[item.kind] + (item.period ? " · " + periods[item.period] : "") + offerLabel(item));
    const hours = (item.at - now) / hour;
    const remaining = hours >= 48 ? Math.floor(hours/24) + " dias" : hours >= 1 ? Math.floor(hours) + "h " + Math.floor(hours%1 * 60) + "min" : Math.ceil(hours*60) + "min";
    put(content,"p",date(item.at) + " · em " + remaining);
    if (item.kind === "banked" && !item.manual) put(content,"p","Confira se o resgate aparece na sua conta.","muted");
    if (item.ambiguous) {
      put(content,"p","Há um resgate antigo sem oferta identificada neste horário. Confira seus registros antes de marcar outro.","muted");
    }
    const actions = put(content,"div","","actions");
    put(actions,"button","Adicionar ao calendário").onclick = () => downloadDate(item);
    if (item.kind === "banked") {
      put(actions,"button","Já resgatei").onclick = () => openForm("redeemed", "5h", item);
    }
  }
}

function showActivity(manual, now) {
  const count = Number($("#range").value);
  const {days, total, sums} = dailyTotals(data.tokens[product] || {}, isoDay(now), count);
  $("#total").textContent = total ? int(total) : "Sem dados";
  const chart = $("#chart");
  chart.replaceChildren();
  chart.hidden = !total;
  $("#parts").replaceChildren();
  if (total) {
    const peak = Math.max(...days.map(d => d.total));
    for (const d of days) {
      const text = d.date.split("-").reverse().join("/") + " · " + (d.total ? int(d.total) + " tokens" : "sem registros");
      const bar = put(chart,"button","");
      bar.setAttribute("aria-label", text);
      bar.title = text;
      bar.dataset.empty = !d.total;
      bar.style.setProperty("--value", Math.max(4,100 * d.total / peak) + "%");
      bar.onclick = () => {
        for (const el of chart.children) el.setAttribute("aria-pressed", String(bar === el));
        $("#chartLegend").textContent = text;
      };
    }
    chart.lastElementChild.click();
    ["Entrada nova","Cache lido","Saída"].forEach((text,i) => {
      const part = put($("#parts"),"div",text,"muted");
      put(part,"span",int(sums[i]));
    });
  } else {
    $("#chartLegend").textContent = product === "chatgpt" ? "As conversas do ChatGPT não são lidas." : "Nenhuma resposta local encontrada no período.";
  }
  const totals = {};
  for (const item of manual.filter(r => r.kind === "cost" && isoDay(r.at) >= days[0].date && r.at <= now)) {
    totals[item.currency] = (totals[item.currency] || 0) + item.cents;
  }
  $("#charges").textContent = Object.entries(totals).map(([code,n]) => money(n,code)).join(" · ") || "Sem lançamentos";
}

function showChanges(readings, markers, now) {
  const panel = $("#changes");
  panel.replaceChildren();
  const changes = observedChanges(readings, markers, now);
  if (!changes.length) put(panel,"p","Sem par de leituras próximo a um reset. Registre o uso antes e depois e marque o horário se resgatar manualmente.","item");
  for (const c of changes.slice(0,10)) {
    const row = put(panel,"div","","item");
    const head = put(row,"div","","pair");
    put(head,"strong",labels[c.kind] + " · " + periods[c.period] + " · " + date(c.at));
    put(head,"strong",pct(c.before.used) + " → " + pct(c.after.used) + " usados");
    put(row,"p","Saldo " + (c.delta > 0 ? "+" : "") + int(Number(c.delta.toFixed(2))) + " p.p. · Leituras de " +
      date(c.before.at) + " e " + date(c.after.at),"muted");
  }
}

function render(clockOnly = false) {
  const now = seconds();
  const entries = journal?.entries ?? [];
  const manual = entries.filter(e => e.product === product).sort((a,b) => b.at - a.at);
  $("#sharedOption").hidden = product !== "chatgpt";
  const shared = product === "chatgpt" && $("#shared").checked;
  const sameQuota = r => r.product === product || (shared && r.product === "codex");
  const readings = [...data.readings.filter(sameQuota), ...entries.filter(r => sameQuota(r) && r.kind === "reading")];
  const windows = Object.keys(periods).map(p => windowStats(readings, p, now));
  const markers = [...data.dates.filter(d => d.product === product), ...manual.filter(e => ["banked","redeemed"].includes(e.kind))];
  if (shared) {
    markers.push(...data.dates.filter(d => d.product === "codex" && ["confirmed","likely"].includes(d.kind)));
  }
  const upcoming = upcomingDates(windows, markers, now);
  $("#source").textContent = shared ? "Limite conjunto de ChatGPT e Codex. A leitura não separa o consumo de cada aplicativo. As previsões de reset são do Codex." : productNote[product];
  $("#tip").textContent = guidance(windows, upcoming, now);
  showWindows(windows, now);
  showDates(upcoming, now);
  if (clockOnly) return;
  showActivity(manual, now);
  showChanges(readings, markers, now);
  const list = $("#entries");
  list.replaceChildren();
  if (!journal) put(list,"p","Registros locais indisponíveis.");
  else if (!manual.length) put(list,"p","Nenhum registro manual para " + names[product] + ".");
  for (const e of manual) {
    const desc = e.kind === "cost" ? money(e.cents, e.currency) : e.kind === "reading" ?
      periods[e.period] + " · " + pct(e.used) + " usados" : labels[e.kind];
    const item = put(list,"div","","item pair");
    put(item,"span",date(e.at) + " · " + desc);
    put(item,"button","Excluir").onclick = () => {
      if (confirm("Excluir este registro manual?")) save(entries.filter(entry => entry !== e));
    };
  }
}

function updateForm() {
  const kind = fields.kind.value;
  for (const [id, selected] of [["#costFields","cost"],["#readingFields","reading"]]) {
    $(id).hidden = $(id).disabled = kind !== selected;
  }
  $("#dateLabel").textContent = (kind === "banked" ? "Vencimento" : "Data e hora") + " em Brasília";
  fields.moment.value = kind === "banked" ? "" : new Date((seconds()-3*hour)*1000).toISOString().slice(0,19);
  fields.moment.setCustomValidity("");
  $("#formHint").textContent = kind === "redeemed" ?
    (selectedOffer ? "Somente esta oferta será ocultada (" + date(selectedOffer.at) + offerLabel(selectedOffer) + "). " : "") +
    "Apenas registra o horário para comparar leituras. Nenhum resgate será feito." :
    "Fica salvo somente neste navegador.";
}

function openForm(kind, period = "5h", offer = null) {
  if (!journal) {
    $("#storageError").scrollIntoView({block:"center"});
    return;
  }
  form.reset();
  $("#formError").textContent = "";
  selectedOffer = offer;
  fields.kind.value = kind;
  fields.period.value = period;
  $("#dialogTitle").textContent = "Registrar · " + names[product];
  updateForm();
  $("dialog").showModal();
}
form.oninput = () => fields.moment.setCustomValidity("");
fields.kind.onchange = updateForm;
form.onsubmit = event => {
  event.preventDefault();
  const raw = Object.fromEntries(new FormData(form));
  const at = Date.parse(raw.moment + "-03:00") / 1000;
  const item = {kind:raw.kind, at, product, manual:true, id:"local-" + crypto.randomUUID().replaceAll("-", "")};
  const invalid = message => {fields.moment.setCustomValidity(message); fields.moment.reportValidity();};
  if (item.kind === "banked" ? at <= seconds() : at > seconds()) {
    return invalid(item.kind === "banked" ? "Informe um prazo futuro." : "Informe o horário atual ou passado.");
  }
  if (raw.kind === "reading") {
    item.period = raw.period;
    item.used = raw.measure === "used" ? Number(raw.percentage) : Number((100 - Number(raw.percentage)).toFixed(2));
    item.reset = raw.renewal ? Date.parse(raw.renewal + "-03:00") / 1000 : null;
    if (item.reset && item.reset <= at) return invalid("A renovação deve ser posterior à leitura.");
  } else if (raw.kind === "cost") {
    item.cents = Math.round(Number(raw.amount)*100);
    item.currency = raw.currency;
  } else if (raw.kind === "redeemed" && selectedOffer) {
    item.deadline = selectedOffer.at;
    if (selectedOffer.id) item.offerId = selectedOffer.id;
  }
  if (save([...journal.entries,item])) $("dialog").close();
};
$("#add").onclick = () => openForm("reading");
$("#addCost").onclick = () => openForm("cost");
$("#close").onclick = () => $("dialog").close();
$("#range").onchange = () => render();
$("#shared").onchange = () => {
  try {
    localStorage.setItem(sharedKey, String($("#shared").checked));
  } catch {
    $("#notice").dataset.success = "false";
    $("#notice").textContent = "Preferência válida somente até fechar ou recarregar a página.";
  }
  render();
};
const buttons = document.querySelectorAll("nav button");
for (const button of buttons) button.onclick = () => {
  product = button.value;
  buttons.forEach(b => b.setAttribute("aria-pressed", String(b === button)));
  $("#notice").textContent = "";
  render();
};
$("#stamp").textContent = "Painel privado · Gerado em " + date(data.generated) + " BRT";
if (data.skipped) $("#notice").textContent = "Arquivos locais sem leitura completa · " + data.skipped;
render();
let displayedDay = isoDay(seconds());
setInterval(() => {
  if ($("dialog").open || document.activeElement.closest("#windows, #dates")) return;
  const today = isoDay(seconds());
  render(today === displayedDay);
  displayedDay = today;
}, 60000);
