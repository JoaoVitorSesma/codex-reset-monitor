import assert from "node:assert/strict";
import test from "node:test";
import {siteTransaction} from "../src/personal/site-store.mjs";
import {readProfile, saveProfile} from "../src/personal/portability.mjs";
import {applyJournalImport, exportJournal, previewJournal, readJournal} from "../src/personal/storage.mjs";

// O navegador real cobre persistência entre abas. Aqui controlamos a ordem dos eventos.
function transaction(raw) {
  const request = {result:raw};
  const writes = [];
  const tx = {
    objectStore() {
      return {get:() => request, put:(value,key) => writes.push({value,key})};
    },
    abort() { this.onabort(); },
  };
  return {db:{transaction:() => tx}, request, tx, writes};
}

test("a site import waits for completion even after the write was requested", async () => {
  const key = "reset-monitor:entries:v1";
  const local = readJournal({getItem:() => null});
  const entry = {kind:"reading",product:"codex",manual:true,used:0,period:"5h",at:1798200000};
  const preview = previewJournal(exportJournal({entries:[entry]},entry.at),local);
  const {db, request, tx, writes} = transaction(undefined);
  const result = siteTransaction(db,key,"readwrite",store => applyJournalImport(store,preview,new Map()));
  request.onsuccess();
  assert.deepEqual(writes,[{key,value:JSON.stringify(preview.additions)}]);
  tx.onabort();
  await assert.rejects(result);
  assert.deepEqual(local.entries,[]);
});

test("an empty site ignores legacy keys and a stale profile cannot overwrite a newer one", async () => {
  const key = "reset-monitor:usage:v1";
  const empty = transaction(undefined);
  const first = siteTransaction(empty.db,key,"readonly",readProfile);
  empty.request.onsuccess();
  empty.tx.oncomplete();
  const profile = await first;
  assert.deepEqual(profile.preferences,{shared:false,days:7});
  assert.equal(profile.metrics,null);
  const changed = transaction("newer version");
  const pending = siteTransaction(changed.db,key,"readwrite",store => saveProfile(store,profile,profile));
  changed.request.onsuccess();
  await assert.rejects(pending);
  assert.deepEqual(changed.writes,[]);
});
