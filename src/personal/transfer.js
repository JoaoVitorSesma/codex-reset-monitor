// O módulo é incorporado ao HTML junto com a tela e as funções de portabilidade.
let profile = {preferences:{shared:false, days:7}, metrics:null, useCopy:false};

function syncProfileControls() {
  $("#range").value = String(profile.preferences.days);
  $("#shared").checked = profile.preferences.shared;
  $("#metricOrigin").hidden = !profile.metrics;
  $("#metricSource").value = profile.useCopy ? "copy" : "local";
  if (data.site) {
    $("#metricSource").closest("label").hidden = true;
    const send = $("#sendMetrics");
    if (send.disabled && profile.metrics) send.checked = true;
    send.disabled = !profile.metrics;
    if (!profile.metrics) {
      send.checked = false;
      $("#tokensTitle").textContent = "Tokens importados";
      $("#exportOrigin").textContent = "Nenhuma métrica importada neste navegador.";
      $("#stamp").textContent = "Neste navegador · Sem métricas importadas";
      return;
    }
  }
  if (profile.metrics) {
    $("#metricSource").options[1].textContent = "Cópia de " + date(profile.metrics.generated) + " BRT";
  }
  const metrics = selectMetrics(data, profile);
  const source = profile.useCopy ? "Cópia importada" : "Este computador";
  $("#tokensTitle").textContent = profile.useCopy ? "Tokens na cópia importada" : "Tokens nos registros locais";
  $("#exportOrigin").textContent = source + " · " + date(metrics.generated) +
    " BRT. Tokens por dia e leituras de limite de até 30 dias.";
  $("#stamp").textContent = (data.site ? "Neste navegador · " : "Painel privado · ") + source + " · " + date(metrics.generated) + " BRT" +
    (incompleteUsage(metrics) ? " · Leitura parcial" : "");
}

async function updateProfile(next) {
  try {
    const previous = profile;
    profile = await accessStorage(usageKey, "readwrite", store => saveProfile(store, previous, next));
  } catch {
    syncProfileControls();
    $("#profileError").textContent = "Alteração não salva. Confira o espaço disponível ou recarregue se editou em outra aba.";
    return false;
  }
  $("#profileError").textContent = "";
  if (!$("#usagePreview").hidden) closeUsagePreview("A prévia foi fechada porque o perfil mudou.");
  syncProfileControls();
  render();
  return true;
}

function transferMessage(text, error = false) {
  $("#transferStatus").dataset.error = String(error);
  $("#transferStatus").textContent = text;
}

function closeUsagePreview(message, error = false) {
  $("#usagePreview").hidden = true;
  $("#applyUsage").onclick = null;
  $("#keepPrevious").onclick = null;
  $("#takeMetrics").onchange = $("#takePreferences").onchange = null;
  transferMessage(message, error);
}

function downloadUsage(metrics, preferences) {
  try {
    const file = new Blob([exportUsage(metrics, preferences, seconds())], {type:"application/json"});
    if (file.size > maxBackupBytes) {
      transferMessage("O arquivo ultrapassa o limite de 5 MiB.", true);
      return;
    }
    downloadFile(file, "reset-monitor-uso-" + isoDay(seconds()) + ".json");
    transferMessage("Download solicitado. Guarde o arquivo em um local seguro.");
  } catch {
    transferMessage("Não foi possível exportar a seleção. Confira as métricas e tente novamente.", true);
  }
}

function previewTransfer(file) {
  const previous = profile;
  const {metrics, preferences} = file;
  $("#fileDate").textContent = "Arquivo gerado em " + date(file.exportedAt) + " BRT";
  $("#metricsChoice").hidden = !metrics;
  $("#prefsChoice").hidden = !preferences;
  $("#fileTotals").textContent = "";
  if (metrics) {
    $("#metricsChoice span").textContent = "Usar métricas de " + date(metrics.generated) + " BRT" +
      (metrics.partial ? " (leitura parcial)" : "");
    $("#fileTotals").textContent = ["codex","claude"].map(key => {
      const days = Object.keys(metrics.tokens[key]).length;
      const readings = metrics.readings.filter(row => row.product === key).length;
      return names[key] + " · Dias com tokens: " + days + " · Leituras: " + readings;
    }).join(" / ");
  }
  if (preferences) {
    $("#prefsChoice span").textContent = "Aplicar preferências · Franquia compartilhada " +
      (preferences.shared ? "ativada" : "desativada") + " · " +
      (preferences.days === 1 ? "Hoje" : "Últimos " + preferences.days + " dias");
  }
  const takeMetrics = $("#takeMetrics"), takePreferences = $("#takePreferences");
  takeMetrics.checked = takePreferences.checked = false;
  function selectionChanged() {
    const replace = takeMetrics.checked && previous.metrics;
    $("#applyUsage").disabled = !takeMetrics.checked && !takePreferences.checked;
    $("#replaceWarning").hidden = !replace;
    $("#keepPrevious").hidden = !replace && !takePreferences.checked;
    if (replace) {
      $("#replaceWarning").textContent = "A seleção substitui toda a cópia de " + date(previous.metrics.generated) +
        " BRT, inclusive os dias ausentes no novo arquivo." +
        (data.site ? "" : " As métricas deste computador serão preservadas.");
    }
  }
  takeMetrics.onchange = takePreferences.onchange = selectionChanged;
  $("#keepPrevious").onclick = () => downloadUsage(
    takeMetrics.checked ? previous.metrics : null,
    takePreferences.checked ? previous.preferences : null,
  );
  selectionChanged();
  $("#usagePreview").hidden = false;
  transferMessage("");
  if (data.site) $("#usagePreview").scrollIntoView({block:"nearest"});
  $("#applyUsage").onclick = async () => {
    const next = withImport(previous, file, {metrics:takeMetrics.checked, preferences:takePreferences.checked});
    $("#transfer").inert = true;
    const saved = await updateProfile(next);
    $("#transfer").inert = false;
    if (saved) closeUsagePreview("Seleção aplicada neste navegador.");
    else closeUsagePreview("Não foi possível salvar. Os dados anteriores foram preservados.", true);
  };
}

async function setupTransfers() {
  try {
    profile = await accessStorage(usageKey, "readonly", readProfile);
  } catch {
    $("#profileError").textContent = "Não foi possível ler as métricas importadas ou preferências. Recarregue antes de gravar.";
    for (const el of document.querySelectorAll("#transfer button, #shared, #range")) el.disabled = true;
    syncProfileControls();
    return;
  }
  syncProfileControls();
  $("#range").onchange = $("#shared").onchange = () => {
    updateProfile({...profile, preferences:{shared:$("#shared").checked, days:Number($("#range").value)}});
  };
  $("#metricSource").onchange = () => updateProfile({...profile, useCopy:$("#metricSource").value === "copy"});
  $("#removeUsage").onclick = () => {
    if (confirm("Excluir as métricas importadas deste navegador? As preferências e anotações ficam salvas.")) {
      updateProfile({...profile, useCopy:false, metrics:null});
    }
  };
  $("#downloadUsage").onclick = () => {
    const metrics = $("#sendMetrics").checked ? selectMetrics(data, profile) : null;
    const settings = $("#sendPreferences").checked ? profile.preferences : null;
    if (!metrics && !settings) return transferMessage("Selecione o que deseja baixar.", true);
    downloadUsage(metrics, settings);
  };
  $("#cancelUsage").onclick = () => closeUsagePreview("Importação cancelada. Nenhuma alteração feita.");
  $("#chooseUsage").onclick = () => $("#usageFile").click();
  $("#usageFile").onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = "";
    closeUsagePreview("Conferindo o arquivo…");
    $("#chooseUsage").disabled = true;
    try {
      if (file.size > maxBackupBytes) throw new Error();
      const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
      previewTransfer(previewUsage(text));
    } catch {
      closeUsagePreview("Arquivo inválido. Escolha um JSON de métricas ou preferências de até 5 MiB.", true);
    } finally {
      $("#chooseUsage").disabled = false;
    }
  };
}
