// Uma diferença de segundos, de renovação ou de vínculo pode ser o único conflito.
const noteClock = new Intl.DateTimeFormat("pt-BR", {
  dateStyle:"short", timeStyle:"medium", timeZone:"America/Sao_Paulo",
});

function describeNote(row) {
  const time = at => noteClock.format(at * 1000);
  const lines = [names[row.product] + " · " + time(row.at)];
  if (row.kind === "cost") {
    lines.push("Cobrança · " + money(row.cents, row.currency));
  } else if (row.kind === "reading") {
    lines.push(periods[row.period] + " · " + String(row.used).replace(".", ",") + "% usados");
    lines.push(row.reset ? "Renovação em " + time(row.reset) : "Sem renovação informada");
  } else {
    lines.push(labels[row.kind]);
    if (row.deadline) lines.push("Prazo em " + time(row.deadline));
    if (row.offerId) lines.push("Oferta " + row.offerId);
  }
  return lines.join("\n");
}

function setupNotes() {
  const backupStatus = $("#backupStatus");
  $("#exportNotes").disabled = $("#chooseNotes").disabled = !journal;
  if (!journal) backupStatus.textContent = "As anotações deste navegador não estão disponíveis.";

  $("#saveBefore").onclick = $("#exportNotes").onclick = async () => {
    try {
      const current = await accessStorage(journalKey, "readonly", readJournal);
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

  const apply = $("#applyNotes");
  const radios = document.querySelectorAll("#conflict input");
  const choices = new Map();
  let preview;
  let index;

  function closePreview(message) {
    preview = null;
    choices.clear();
    $("#preview").hidden = true;
    $("#localNote").textContent = $("#incomingNote").textContent = "";
    backupStatus.textContent = message;
  }

  function showConflict(position) {
    index = position;
    const {conflicts} = preview;
    const {local, incoming} = conflicts[index];
    $("#conflictNumber").textContent = "Conflito " + (index + 1) + " de " + conflicts.length;
    $("#localNote").textContent = describeNote(local);
    $("#incomingNote").textContent = describeNote(incoming);
    for (const radio of radios) radio.checked = choices.get(local.id) === radio.value;
    $("#previousNote").disabled = !index;
    $("#nextNote").disabled = index === conflicts.length - 1;
  }

  function countReplacements() {
    return [...choices.values()].filter(choice => choice === "incoming").length;
  }

  function updateChoices() {
    const remaining = preview.conflicts.length - choices.size;
    const replaced = countReplacements();
    apply.disabled = remaining > 0;
    apply.textContent = !remaining && !replaced && !preview.additions.length ? "Concluir sem alterar" : "Aplicar escolhas";
    const added = preview.additions.length;
    $("#noteProgress").textContent = [
      remaining ? (remaining === 1 ? "1 escolha pendente" : remaining + " escolhas pendentes") : "Revisão completa",
      replaced === 1 ? "1 substituição" : replaced + " substituições",
      added === 1 ? "1 inclusão" : added + " inclusões",
    ].join(" · ");
    $("#replaceNotes").hidden = !replaced;
  }

  // Exiba um par de cada vez, mesmo em arquivos com muitos conflitos.
  function showPreview(result) {
    preview = result;
    const {additions, repeated, conflicts, exportedAt} = preview;
    backupStatus.textContent = "Cópia de " + date(exportedAt) + " BRT";
    $("#summary").textContent = "Novos: " + additions.length + " · Repetidos: " + repeated + " · Conflitos: " + conflicts.length;
    $("#newNotes").hidden = !additions.length;
    $("#breakdown").textContent = Object.entries(names).flatMap(([key, name]) => {
      const count = additions.filter(row => row.product === key).length;
      return count ? [name + " (" + count + ")"] : [];
    }).join(" · ");
    $("#conflict").hidden = !conflicts.length;
    apply.hidden = !additions.length && !conflicts.length;
    apply.disabled = false;
    apply.textContent = "Adicionar novos registros";
    $("#cancelNotes").textContent = apply.hidden ? "Fechar" : "Cancelar";
    if (conflicts.length) {
      $("#conflictNav").hidden = conflicts.length === 1;
      showConflict(0);
      updateChoices();
    }
    $("#preview").hidden = false;
    if (data.site) $("#preview").scrollIntoView({block:"nearest"});
  }

  $("#previousNote").onclick = () => showConflict(index-1);
  $("#nextNote").onclick = () => showConflict(index+1);
  for (const radio of radios) radio.onchange = () => {
    choices.set(preview.conflicts[index].local.id, radio.value);
    updateChoices();
  };
  apply.onclick = async () => {
    const added = preview.additions.length;
    const replaced = countReplacements();
    $("#backup").inert = true;
    try {
      journal = await accessStorage(journalKey, "readwrite", store => applyJournalImport(store, preview, choices));
    } catch {
      closePreview("Não foi possível importar. Confira o espaço disponível e recarregue se editou em outra aba.");
      return;
    } finally {
      $("#backup").inert = false;
    }
    closePreview(added || replaced ? "Importação concluída. Inclusões: " + added + " · Substituições: " + replaced + "." :
      "Versões locais mantidas. Nenhum registro alterado.");
    $("#storageError").textContent = "";
    render();
  };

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
      showPreview(previewJournal(text, journal));
    } catch {
      closePreview("Cópia inválida ou incompatível. Escolha um JSON do painel de até 5 MiB. Nenhuma alteração feita.");
    } finally {
      $("#chooseNotes").disabled = false;
    }
  };
}
