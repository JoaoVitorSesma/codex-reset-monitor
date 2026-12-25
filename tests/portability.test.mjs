import test from "node:test";
import assert from "node:assert/strict";
import {dailyTotals, windowStats} from "../src/personal/insights.mjs";
import {
  exportUsage, previewUsage, readProfile, saveProfile, selectMetrics, withImport,
} from "../src/personal/portability.mjs";

const now = 1798200000;
const today = "2026-12-25";
const prefs = {shared:true, days:30};
const reading = {product:"codex", period:"5h", at:now-60, used:0, reset:now+300};
const local = {
  generated:now, skipped:0, tokens:{codex:{[today]:[12,5,8]}, claude:{}},
  readings:[reading, {...reading, product:"claude",period:"7d",used:90,reset:null}],
};
const makeStorage = () => {
  const values = new Map([["reset-monitor:shared:v1","true"], ["reset-monitor:entries:v1","PRIVATE"]]);
  return {getItem:key => values.get(key) ?? null, setItem:(key,value) => values.set(key,value)};
};
const text = exportUsage(local, prefs, now);

test("the export projects numeric fields, not notes, browser data, names or identifiers", () => {
  const more = {...local, path:"PRIVATE", skipped:2, dates:["PRIVATE"], tokens:{...local.tokens, name:"PRIVATE"},
    readings:local.readings.map(row => ({...row,session:"PRIVATE",text:"PRIVATE"}))};
  const json = exportUsage(more, {...prefs,secret:"PRIVATE"}, now);
  assert.doesNotMatch(json, /PRIVATE|session|dates|path|secret|skipped/);
  assert.equal(JSON.parse(json).metrics.partial, true);
  assert.equal(JSON.parse(exportUsage({...local,partial:true},null,now)).metrics.partial, false);
  assert.equal(JSON.parse(exportUsage(JSON.parse(json).metrics,null,now)).metrics.partial, true);
  assert.equal(JSON.parse(exportUsage(null,prefs,now)).metrics, null);
  assert.equal(JSON.parse(exportUsage(local,null,now)).preferences, null);
  assert.throws(() => exportUsage(null,null,now));
});

test("a copy replaces the imported snapshot without summing local or overlapping days", () => {
  const store = makeStorage();
  const initial = readProfile(store);
  assert.deepEqual(initial.preferences, {shared:true,days:7});
  const file = previewUsage(text);
  const next = withImport(initial, file, {metrics:true, preferences:true});
  assert.deepEqual(readProfile(store), initial);
  const saved = saveProfile(store, initial, next);
  assert.deepEqual(saved, readProfile(store));
  assert.equal(store.getItem("reset-monitor:entries:v1"), "PRIVATE");
  assert.deepEqual(saved.preferences, prefs);
  assert.deepEqual(withImport(saved, file, {metrics:true,preferences:true}), saved);
  const active = selectMetrics(local, saved);
  assert.equal(dailyTotals(active.tokens.codex, today, 7).total, 25);
  assert.deepEqual(dailyTotals(active.tokens.codex, today, 7).sums,[12,5,8]);
  assert.equal(windowStats(active.readings,"5h",now).remaining,100);
  assert.equal(windowStats(active.readings,"5h",now+400).stale,true);
  const changed = previewUsage(exportUsage({...local,tokens:{codex:{[today]:[8,0,9]},claude:{}}},null,now));
  const updated = withImport(saved, changed, {metrics:true,preferences:false});
  assert.equal(dailyTotals(selectMetrics(local,updated).tokens.codex,today,7).total,17);
  assert.deepEqual(updated.preferences,prefs);
  assert.equal(selectMetrics(local,{...updated,useCopy:false}),local);
  const cleared = saveProfile(store,saved,{...saved,metrics:null,useCopy:false});
  assert.equal(cleared.metrics,null);
  assert.deepEqual(cleared.preferences,prefs);
});

test("preview and selective import keep unselected data and the previous profile after an error", () => {
  const store = makeStorage();
  const initial = readProfile(store);
  const file = previewUsage(text);
  const usageOnly = withImport(initial,file,{metrics:true,preferences:false});
  assert.deepEqual(usageOnly.preferences,initial.preferences);
  const settings = withImport(initial,file,{metrics:false,preferences:true});
  assert.equal(settings.metrics,null);
  const saved = saveProfile(store,initial,settings);
  assert.throws(() => saveProfile(store,initial,usageOnly));
  store.setItem = () => { throw new Error("quota"); };
  assert.throws(() => saveProfile(store,saved,usageOnly));
  assert.deepEqual(readProfile(store),saved);
  assert.throws(() => readProfile({getItem:()=>"[]"}));
});

test("one invalid field or duplicate rejects the entire file", () => {
  const {metrics} = JSON.parse(text);
  const bad = [{version:99},{format:"other"},{exportedAt:null},{session:"private"},
    {preferences:{...prefs,days:0}},{preferences:{...prefs,shared:1}},{preferences:{...prefs,extra:true}},
    {preferences:null,metrics:null}];
  for (const change of [
    {generated:now+1},{readings:[reading,reading]},{unknown:true},
    {readings:[{...reading,used:-1}]},{readings:[{...reading,period:"30d"}]},
    {readings:[{...reading,at:now+1}]},{readings:[{...reading,session:"private"}]},
    {readings:[{...reading,product:"chatgpt"}]},{readings:[{...reading,reset:"never"}]},
    {tokens:{codex:{"2026-02-31":[1,2,3]},claude:{}}},
    {tokens:{codex:{[today]:[1,-1,0]},claude:{}}},
    {tokens:{codex:{[today]:[1,0,Number.MAX_SAFE_INTEGER]},claude:{}}},
    {tokens:{codex:{},claude:{},private:{}}},
  ]) bad.push({metrics:{...metrics,...change}});
  for (const change of bad) assert.throws(() => previewUsage(JSON.stringify({...JSON.parse(text),...change})));
});

test("a snapshot includes exactly the last 30 Brasília dates even across midnight UTC", () => {
  const generated = Date.parse("2026-12-26T02:59:59Z") / 1000;
  const first = Date.parse("2026-11-26T03:00:00Z") / 1000;
  const row = {...reading,at:first,reset:null};
  const tokens = {codex:{"2026-11-26":[0,0,0],[today]:[1,2,3]}, claude:{}};
  const source = {...local,generated,tokens,readings:[row]};
  const copy = previewUsage(exportUsage(source,null,generated));
  assert.deepEqual(copy.metrics.tokens,tokens);
  assert.throws(() => exportUsage({...source,generated:generated+1},null,generated+1));
  assert.throws(() => exportUsage({...source,readings:[{...row,at:first-1}]},null,generated));
});
