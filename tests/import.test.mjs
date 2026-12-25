import test from "node:test";
import assert from "node:assert/strict";
import {applyJournalImport, exportJournal, previewJournal, readJournal} from "../src/personal/storage.mjs";
import {upcomingDates} from "../src/personal/insights.mjs";

const now = 1798200000;
const common = {product:"codex", manual:true, at:now-100};
const first = {...common, kind:"reading", period:"5h", used:0, reset:null};
const cost = {...common, kind:"cost", cents:123, currency:"BRL", product:"chatgpt"};
const offer = {...common, kind:"banked", at:now+3600};
const source = readJournal({getItem:() => JSON.stringify([first, cost, offer])});
const backup = exportJournal(source, now);

test("manual backup round-trips once, preserves zero and excludes other sources", () => {
  const raw = exportJournal({...source, tokens:"PRIVATE", shared:true, dates:[], session:"PRIVATE"}, now);
  assert.equal(raw, backup);
  assert.deepEqual(Object.keys(JSON.parse(raw)), ["format","version","exportedAt","entries"]);
  const store = {raw:null, getItem() {return this.raw;}, setItem(_, value) {this.raw = value;}};
  const empty = readJournal(store);
  const preview = previewJournal(raw, empty);
  assert.deepEqual(preview.additions, source.entries);
  assert.equal(store.raw, null);
  const saved = applyJournalImport(store, preview, new Map());
  assert.equal(saved.entries[0].used, 0);
  assert.equal(saved.entries[1].cents, 123);
  const again = previewJournal(raw, saved);
  assert.deepEqual(again.additions, []);
  assert.equal(again.repeated, 3);
  assert.deepEqual(again.conflicts, []);
});

test("matching IDs compare fields regardless of order and preview both versions without writing", () => {
  const local = readJournal({getItem:() => JSON.stringify([{...first,used:90}, cost])});
  const copy = JSON.parse(backup);
  copy.entries[1] = Object.fromEntries(Object.entries(copy.entries[1]).reverse());
  const result = previewJournal(JSON.stringify(copy), local);
  assert.deepEqual(result.conflicts, [{local:local.entries[0], incoming:source.entries[0]}]);
  assert.equal(result.repeated, 1);
  assert.deepEqual(result.additions, [source.entries[2]]);
  assert.equal(local.entries[0].used, 90);
});

test("a malformed document or a bad row rejects the whole preview", () => {
  const record = source.entries[0];
  const invalid = [
    {version:2}, {format:"other"}, {exportedAt:null}, {extra:"private"},
    {entries:[record, record]}, {entries:[record, null]}, {entries:[record, cost]},
    {entries:[{...record, path:"private"}]}, {entries:[{...record,used:105}]},
  ];
  for (const change of invalid) {
    const raw = JSON.stringify({...JSON.parse(backup), ...change});
    assert.throws(() => previewJournal(raw, source));
  }
  assert.throws(() => previewJournal("broken", source));
  assert.equal(exportJournal(source, now), backup);
});

function browser(entries) {
  return {
    raw:JSON.stringify(entries), writes:0,
    getItem() { return this.raw; },
    setItem(key, raw) {
      assert.equal(key, "reset-monitor:entries:v1");
      this.writes++;
      this.raw = raw;
    },
  };
}

test("mixed choices replace by ID in place and add new rows once in a single write", () => {
  const [reading, charge, deadline] = source.entries;
  const localCharge = {...charge, currency:"USD", cents:400};
  const other = {...charge, id:"local-" + "f".repeat(32)};
  const store = browser([localCharge, other, {...reading,used:90}]);
  const preview = previewJournal(backup, readJournal(store));
  assert.equal(preview.conflicts.length, 2);
  assert.equal(store.writes, 0);
  const choices = new Map([[charge.id,"local"], [reading.id,"incoming"]]);
  const saved = applyJournalImport(store, preview, choices);
  assert.deepEqual(saved.entries, [localCharge, other, reading, deadline]);
  assert.equal(saved.entries[2].used, 0);
  assert.equal(store.writes, 1);
  assert.deepEqual(readJournal(store), saved);
  const again = previewJournal(backup, saved);
  assert.equal(again.repeated, 2);
  assert.deepEqual(again.additions, []);
  assert.deepEqual(again.conflicts, [{local:localCharge,incoming:charge}]);
  assert.equal(applyJournalImport(store, again, new Map([[charge.id,"local"]])), saved);
  assert.equal(store.writes, 1);
});

test("unresolved, unknown and stale decisions or a denied write cannot partially import", () => {
  const store = browser([{...first,used:10}]);
  const local = readJournal(store);
  const plan = previewJournal(backup, local);
  const id = local.entries[0].id;
  const choices = new Map([[id,"incoming"]]);
  for (const wrong of [[], [[id,"both"]], [["wrong","incoming"]], [...choices,["wrong","local"]]]) {
    assert.throws(() => applyJournalImport(store, plan, new Map(wrong)));
  }
  assert.equal(store.raw, local.raw);
  store.raw = "[]";
  assert.throws(() => applyJournalImport(store, plan, choices));
  assert.equal(store.raw, "[]");
  assert.equal(store.writes, 0);
  store.raw = local.raw;
  store.setItem = () => {throw new Error("quota");};
  assert.throws(() => applyJournalImport(store, plan, choices), /quota/);
  assert.equal(store.raw, local.raw);
});

test("keeping all local rows leaves legacy bytes intact and an absent renewal matches null", () => {
  const store = browser([{...first,reset:undefined},{...cost,cents:200},offer]);
  const previous = readJournal(store);
  const preview = previewJournal(backup, previous);
  assert.equal(preview.repeated, 2);
  const choices = new Map([[previous.entries[1].id,"local"]]);
  assert.equal(applyJournalImport(store, preview, choices), previous);
  assert.equal(store.raw, previous.raw);
  assert.equal(store.writes, 0);
  store.raw = null;
  assert.throws(() => applyJournalImport(store, preview, choices));
});

test("a conflict only in the offer link moves the redemption to the chosen simultaneous offer", () => {
  const [a,b] = readJournal(browser([offer,offer])).entries;
  const used = {...common,kind:"redeemed",deadline:offer.at,offerId:a.id,id:"local-"+"c".repeat(32)};
  const store = browser([a,b,used]);
  const file = exportJournal({entries:[{...used,offerId:b.id}]}, now);
  const preview = previewJournal(file, readJournal(store));
  assert.equal(preview.conflicts.length, 1);
  const saved = applyJournalImport(store, preview, new Map([[used.id,"incoming"]]));
  assert.deepEqual(upcomingDates([],saved.entries,now).map(d => d.id), [a.id]);
  assert.equal(previewJournal(file,saved).repeated, 1);
});
