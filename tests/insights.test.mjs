import test from "node:test";
import assert from "node:assert/strict";
import {dailyTotals, guidance, observedChanges, upcomingDates, windowStats} from "../src/personal/insights.mjs";

const now = 1798074000;
const reading = (at, used, reset = null, period = "5h") => ({at, used, reset, period});

test("usage, previous distinct measurement, remaining and stale values are separate", () => {
  const rows = [reading(now-100, 81), reading(now-40, 92), reading(now-20, 92, now+10),
                reading(now+60, 0), reading(now, 35, null, "7d")];
  const current = windowStats(rows, "5h", now);
  assert.equal(current.previous.used, 81);
  assert.equal(current.remaining, 8);
  assert.equal(current.stale, false);
  assert.equal(windowStats(rows, "5h", now + 10).stale, true);
  assert.equal(windowStats(rows, "7d", now + 86400).stale, true);
  assert.equal(windowStats([], "5h", now), null);
  assert.equal(windowStats(rows, "5h", now + 60).remaining, 100);
});

test("measures observed change in percentage points without misattributing overlapping events", () => {
  const rows = [reading(now-100, 92), reading(now, 5), reading(now, 19, null, "7d")];
  const marker = {kind:"redeemed", at:now-60};
  const [change] = observedChanges(rows, [marker], now);
  assert.equal(change.kind, "redeemed");
  assert.equal(change.delta, 87);
  assert.deepEqual(observedChanges(rows, [{...marker, kind:"likely"}], now), []);
  assert.deepEqual(observedChanges([reading(now-22000, 92), rows[1]], [marker], now), []);
  rows[0].reset = now-50;
  assert.equal(observedChanges(rows, [marker], now)[0].kind, "mixed");
  assert.equal(observedChanges(rows, [], now)[0].kind, "cycle");
});

test("skips cached readings after a normal renewal until the new window appears", () => {
  const rows = [reading(now-90, 39, now-60), reading(now-40, 39, now-60), reading(now, 1, now+17400)];
  assert.deepEqual(observedChanges(rows.slice(0,2), [], now), []);
  assert.equal(observedChanges(rows, [], now)[0].delta, 38);
});

test("recommendations respect uncertainty, renewal time and expiration", () => {
  const high = reading(now, 85, now + 7200);
  const low = reading(now, 70);
  const soon = {kind:"banked", at:now+900};
  assert.match(guidance([{...high, stale:true},null], [], now), /Registre/);
  assert.match(guidance([], [soon], now), /Confira o saldo/);
  assert.match(guidance([high,low], [], now), /Uso alto/);
  assert.match(guidance([low], [], now), /Guarde/);
  assert.match(guidance([low], [soon], now), /vence/);
  assert.match(guidance([high], [{kind:"likely", at:now+7000}], now), /confirmação/);
  high.reset = now+1800;
  assert.match(guidance([high], [], now), /renova em até uma hora/);
  assert.match(guidance([high], [soon], now), /Uso alto/);
});

test("marking a redemption only hides that deadline in the personal view", () => {
  const dates = [{kind:"banked",at:now+600}, {kind:"banked",at:now+600}, {kind:"promotion",at:now+600},
                 {kind:"banked",at:now+700}, {kind:"likely",at:now-1}];
  const windows = [null, reading(now, 20, now+800)];
  assert.equal(upcomingDates(windows, dates, now).length, 4);
  dates.push({kind:"redeemed", at:now, deadline:now+600});
  assert.deepEqual(upcomingDates(windows, dates, now).map(d => d.kind), ["promotion","banked","cycle"]);
});

test("a redemption follows one offer across deadline changes and does not cross products", () => {
  const offer = {id:"a", kind:"banked", product:"codex", at:now+600};
  const other = {...offer, id:"b", manual:true};
  const claude = {...offer, product:"claude"};
  const used = {kind:"redeemed", product:"codex", at:now, deadline:offer.at, offerId:"a"};
  const list = rows => upcomingDates([], rows, now).map(item => item.product + item.id);
  assert.deepEqual(list([offer, other, offer]), ["codexa","codexb"]);
  assert.deepEqual(list([offer, other, claude, used]), ["codexb","claudea"]);
  assert.deepEqual(list([{...offer, at:now+800}, used]), []);
  assert.deepEqual(list([offer, {...used, at:now+40}]), ["codexa"]);
});

test("an ambiguous legacy redemption leaves both choices visible without hiding promotions", () => {
  const offer = {id:"a", kind:"banked", product:"codex", at:now+600};
  const other = {...offer, id:"b"};
  const promo = {...offer, kind:"promotion"};
  const legacy = {kind:"redeemed", product:"codex", at:now, deadline:offer.at};
  const dates = upcomingDates([], [offer, other, legacy, promo], now);
  assert.deepEqual(dates.map(d => d.kind), ["banked","banked","promotion"]);
  assert.ok(dates[0].ambiguous && dates[1].ambiguous);
  assert.deepEqual(upcomingDates([], [offer, legacy], now), []);
  assert.equal(upcomingDates([], [offer, other, legacy, {...legacy,offerId:"a"}], now)[0].id, "b");
  assert.equal("ambiguous" in offer, false);
});

test("day range includes today's readings and excludes older data across a year boundary", () => {
  const result = dailyTotals({"2026-12-29":[500,0,0], "2026-12-31":[4,1,2], "2027-01-01":[2,0,2]},
                             "2027-01-01", 3);
  assert.equal(result.days[0].total, 0);
  assert.deepEqual(result.sums, [6,1,4]);
  assert.equal(result.total, 11);
});
