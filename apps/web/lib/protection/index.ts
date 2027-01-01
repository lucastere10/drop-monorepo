import type { ProtectFiles } from "@/lib/contracts"

import { ProtectionError } from "./errors"
import type { WorkerMessage } from "./worker"

export { ProtectionError, type ProtectionErrorCode } from "./errors"
export { sendProtected, type StoredUpload } from "./send"

/** Reads and masks the files in a Web Worker, so the page does not freeze. Sends nothing. */
export const protectFiles: ProtectFiles = (files, onProgress) =>
  new Promise((resolve, reject) => {
    const worker = new Worker(new URL("./worker.ts", import.meta.url), {
      type: "module",
    })
    const finish = (end: () => void) => {
      worker.terminate()
      end()
    }
    worker.onmessage = ({ data }: MessageEvent<WorkerMessage>) => {
      if (data.type === "progress") onProgress(data.progress)
      else if (data.type === "done") finish(() => resolve(data.result))
      else {
        const { code, message, file_name } = data
        finish(() => reject(new ProtectionError(code, message, file_name)))
      }
    }
    worker.onerror = () =>
      finish(() =>
        reject(
          new ProtectionError(
            "unreadable_file",
            "Não consegui ler os arquivos."
          )
        )
      )
    worker.postMessage(files)
  })
