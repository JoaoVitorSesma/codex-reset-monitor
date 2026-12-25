import test from "node:test";
import assert from "node:assert/strict";
import {exportJournal, previewJournal, readJournal, writeJournal} from "../src/personal/storage.mjs";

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
  const saved = writeJournal(store, empty, preview.additions);
  assert.equal(saved.entries[0].used, 0);
  assert.equal(saved.entries[1].cents, 123);
  const again = previewJournal(raw, saved);
  assert.deepEqual(again.additions, []);
  assert.equal(again.repeated, 3);
  assert.equal(again.conflicts, 0);
});

test("matching IDs compare fields regardless of order and never replace a different record", () => {
  const local = readJournal({getItem:() => JSON.stringify([{...first,used:90}, cost])});
  const copy = JSON.parse(backup);
  copy.entries[1] = Object.fromEntries(Object.entries(copy.entries[1]).reverse());
  const result = previewJournal(JSON.stringify(copy), local);
  assert.equal(result.conflicts, 1);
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
