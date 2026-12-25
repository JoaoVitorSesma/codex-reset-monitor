import test from "node:test";
import assert from "node:assert/strict";
import {readJournal, writeJournal} from "../src/personal/storage.mjs";

const base = {product:"codex", at:1798200000, manual:true};
const reading = {...base, kind:"reading", period:"5h", used:0, reset:null};
const offer = {...base, kind:"banked", at:base.at+3600};

function browser(raw) {
  const values = new Map([["reset-monitor:entries:v1", raw]]);
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
  };
}

test("v1 loads without changing the original and preserves zero and separate offers on save", () => {
  const raw = JSON.stringify([reading, offer, offer, {...base,kind:"redeemed",deadline:offer.at}]);
  const store = browser(raw);
  const journal = readJournal(store);
  assert.equal(store.getItem("reset-monitor:entries:v1"), raw);
  assert.equal(journal.entries[0].used, 0);
  assert.notEqual(journal.entries[1].id, journal.entries[2].id);
  const saved = writeJournal(store, journal, journal.entries.slice(1));
  assert.deepEqual(readJournal(store).entries, journal.entries.slice(1));
  assert.deepEqual(saved.entries, journal.entries.slice(1));
});

test("rejects malformed data instead of resetting the journal", () => {
  for (const raw of ["", "oops", "null", "{}", "[null]", ...[
    {...reading,used:101}, {...reading, at:1e20}, {...reading, reset:1},
    {...base,kind:"cost",currency:"ABC",cents:22}, {...offer,id:"bad\nUID:other"},
    {...base,kind:"redeemed",offerId:"unexpected"}, {...reading, private:"unrelated"},
  ].map(row => JSON.stringify([row]))]) {
    const store = browser(raw);
    assert.throws(() => readJournal(store));
    assert.equal(store.getItem("reset-monitor:entries:v1"), raw);
  }
});

test("a stale tab, an invalid entry or a denied write leaves the prior version intact", () => {
  const store = browser(null);
  const before = readJournal(store);
  const saved = writeJournal(store, before, [reading]);
  assert.throws(() => writeJournal(store, before, []));
  assert.throws(() => writeJournal(store, saved, [offer, null]));
  store.setItem = () => { throw new Error("quota"); };
  assert.throws(() => writeJournal(store, saved, []));
  assert.deepEqual(readJournal(store), saved);
});
