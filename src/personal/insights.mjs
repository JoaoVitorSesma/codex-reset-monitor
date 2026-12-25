// All times supplied by the collectors and by the form are Unix seconds.
const hour = 3600;
const day = 24 * hour;
const periods = {"5h": "5 horas", "7d": "Semanal"};

export function windowStats(readings, period, now) {
  const list = readings.filter(r => r.period === period && r.at <= now).sort((a,b) => a.at - b.at);
  const latest = list.at(-1);
  if (!latest) return null;
  const previous = list.findLast(r => r.at < latest.at && r.used !== latest.used);
  const elapsed = now - latest.at;
  const stale = latest.reset && latest.reset <= now || elapsed >= (period === "5h" ? 5 * hour : day);
  return {...latest, previous, stale, remaining: 100 - latest.used};
}

export function observedChanges(readings, markers, now) {
  const changes = [];
  for (const period of Object.keys(periods)) {
    // The first updates after renewal can still describe the previous window.
    const rows = readings.filter(r => r.period === period && r.at <= now && (!r.reset || r.reset > r.at))
      .sort((a,b) => a.at - b.at);
    for (let i = 1; i < rows.length; i++) {
      const before = rows[i-1], after = rows[i];
      const near = at => at > before.at && at <= after.at && at - before.at <= 6 * hour && after.at - at <= 6 * hour;
      const matches = markers.filter(m => near(m.at) && ["redeemed","confirmed"].includes(m.kind));
      if (near(before.reset)) matches.push({kind:"cycle", at:before.reset});
      if (!matches.length) continue;
      changes.push({period, before, after, kind:matches.length > 1 ? "mixed" : matches[0].kind,
                    at:matches[0].at, delta:before.used - after.used});
    }
  }
  return changes.sort((a,b) => b.at - a.at);
}

export function upcomingDates(windows, markers, now) {
  const key = (item, value) => (item.product ?? "codex") + ":" + value;
  const redeemed = new Set();
  const legacy = new Set();
  const groups = new Map();
  for (const item of markers) {
    if (item.kind === "redeemed" && item.at <= now) {
      if (item.offerId) redeemed.add(key(item, item.offerId));
      else if (item.deadline) legacy.add(key(item, item.deadline));
    }
    if (item.kind !== "banked" || item.at <= now) continue;
    const deadline = key(item, item.at);
    if (!groups.has(deadline)) groups.set(deadline, new Map());
    const offers = groups.get(deadline);
    if (!offers.has(item.id)) offers.set(item.id, offers.size + 1);
  }
  const dates = [];
  const seen = new Set();
  for (const item of markers) {
    if (item.at <= now || !["banked","promotion","likely"].includes(item.kind)) continue;
    if (item.kind !== "banked") {
      dates.push(item);
      continue;
    }
    const id = key(item, item.id ?? item.at);
    if (redeemed.has(id) || seen.has(id)) continue;
    seen.add(id);
    const deadline = key(item, item.at);
    const offers = groups.get(deadline);
    // Conte todas as opções antes de filtrar. Um vínculo novo não resolve um resgate antigo.
    if (offers.size === 1) {
      if (!legacy.has(deadline)) dates.push(item);
    } else {
      dates.push({...item, position:offers.get(item.id), count:offers.size, ambiguous:legacy.has(deadline)});
    }
  }
  for (const w of windows) {
    if (w && !w.stale && w.reset > now) dates.push({kind:"cycle", period:w.period, at:w.reset});
  }
  return dates.sort((a,b) => a.at-b.at);
}

export function guidance(windows, dates, now) {
  const available = windows.filter(w => w && !w.stale);
  const expiring = dates.find(d => d.kind === "banked" && d.at > now && d.at - now <= day);
  const predicted = dates.find(d => d.kind === "likely" && d.at > now && d.at - now <= 2 * hour);
  if (!available.length) {
    return expiring ? "O prazo de resgate está próximo. Confira o saldo e a validade na conta antes de decidir."
                    : "Registre o uso atual para avaliar o melhor momento de resgatar.";
  }
  const highest = available.reduce((a,b) => a.used >= b.used ? a : b);
  if (highest.reset > now && highest.reset - now <= hour && (!expiring || highest.reset <= expiring.at)) {
    return "A janela mais usada renova em até uma hora. Priorize tarefas pendentes e guarde o resgate se puder esperar.";
  }
  if (predicted && (!expiring || predicted.at < expiring.at)) {
    return "Há previsão de reset nas próximas duas horas. Aproveite o saldo se precisar e espere a confirmação antes de resgatar.";
  }
  if (highest.used >= 85) {
    return "Uso alto na janela de " + (highest.period === "5h" ? "5 horas" : "7 dias") +
      ". Se precisar continuar agora, considere um resgate disponível que cubra essa janela. Confira a validade antes.";
  }
  if (expiring) return "O resgate vence em até 24 horas. Use primeiro o saldo disponível e só resgate se precisar de mais antes da renovação.";
  return "Ainda há saldo nas janelas medidas. Guarde o resgate e reavalie ao atingir 85% ou perto do vencimento.";
}

export function dailyTotals(tokens, today, count) {
  const from = Date.parse(today + "T00:00:00Z") - (count - 1) * day * 1000;
  const days = Array.from({length:count}, (_,i) => {
    const date = new Date(from + i * day * 1000).toISOString().slice(0,10);
    const values = tokens[date] || [0,0,0];
    return {date, values, total:values.reduce((a,b) => a+b,0)};
  });
  const sums = [0,1,2].map(i => days.reduce((n,d) => n+d.values[i],0));
  return {days, sums, total:sums.reduce((a,b) => a+b,0)};
}
