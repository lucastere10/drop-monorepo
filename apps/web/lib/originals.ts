/**
 * The real values behind the tokens of each report. They live only here, in the IndexedDB of this
 * browser, so the person can read names that the server never had.
 */
const DATABASE = "drop-originals"
const STORE = "reports"
const KEEP_DAYS = 30

type Saved = { originals: Map<string, string>; savedAt: number }

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(STORE)
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function run<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>
): Promise<T | undefined> {
  try {
    const database = await open()
    try {
      return await new Promise((resolve, reject) => {
        const request = action(database.transaction(STORE, mode).objectStore(STORE))
        request.onsuccess = () => resolve(request.result)
        request.onerror = () => reject(request.error)
      })
    } finally {
      database.close()
    }
  } catch (error) {
    // A private window may refuse it. The report still works, with the codes.
    console.warn("Could not reach the names saved in this browser", error)
    return undefined
  }
}

export async function saveOriginals(reportId: string, originals: Map<string, string>) {
  await dropOld()
  if (originals.size === 0) return
  const saved: Saved = { originals, savedAt: Date.now() }
  await run("readwrite", (store) => store.put(saved, reportId))
}

export async function loadOriginals(reportId: string): Promise<Map<string, string>> {
  const saved = await run<Saved | undefined>("readonly", (store) => store.get(reportId))
  return saved?.originals ?? new Map()
}

export async function deleteOriginals(reportId: string) {
  await run("readwrite", (store) => store.delete(reportId))
}

async function dropOld() {
  const oldest = Date.now() - KEEP_DAYS * 86_400_000
  const keys = (await run<IDBValidKey[]>("readonly", (store) => store.getAllKeys())) ?? []
  for (const key of keys) {
    const saved = await run<Saved | undefined>("readonly", (store) => store.get(key))
    if (saved && saved.savedAt < oldest) await run("readwrite", (store) => store.delete(key))
  }
}
