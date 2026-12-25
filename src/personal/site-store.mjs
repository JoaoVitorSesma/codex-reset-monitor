// Uma origem dedicada ao site. O HTML privado continua usando suas chaves originais.
export function openSiteStore(factory) {
  return new Promise((resolve, reject) => {
    const request = factory.open("reset-monitor", 1);
    let blocked = false;
    request.onblocked = () => {
      blocked = true;
      reject(new Error("Feche as outras abas do painel e recarregue."));
    };
    request.onerror = () => reject(request.error);
    request.onupgradeneeded = () => request.result.createObjectStore("records");
    request.onsuccess = () => {
      const db = request.result;
      if (blocked) return db.close();
      db.onversionchange = () => db.close();
      resolve(db);
    };
  });
}

// A leitura, a comparação com a prévia e a gravação usam a mesma transação.
// Os validadores síncronos recebem acesso apenas à chave sendo manipulada.
export function siteTransaction(db, key, mode, operation) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction("records", mode);
    const store = tx.objectStore("records");
    const request = store.get(key);
    let result;
    tx.oncomplete = () => resolve(result);
    tx.onabort = () => reject(tx.error || new Error("Alteração cancelada."));
    request.onsuccess = () => {
      try {
        const raw = request.result;
        if (raw !== undefined && typeof raw !== "string") throw new Error("Dados locais inválidos.");
        result = operation({
          getItem: name => name === key ? (raw ?? null) : null,
          setItem(name, value) {
            if (name !== key) throw new Error("Chave inesperada.");
            store.put(value, key);
          },
        });
      } catch (error) {
        tx.abort();
        reject(error);
      }
    };
  });
}
