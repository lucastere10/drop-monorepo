import type { ProtectionProgress, ProtectionResult } from "@/lib/contracts"

import { ProtectionError, type ProtectionErrorCode } from "./errors"
import { protect } from "./protect"

export type WorkerMessage =
  | { type: "progress"; progress: ProtectionProgress }
  | { type: "done"; result: ProtectionResult }
  | {
      type: "error"
      code: ProtectionErrorCode
      message: string
      file_name: string | null
    }

const send = (message: WorkerMessage) => self.postMessage(message)

self.onmessage = async ({ data }: MessageEvent<File[]>) => {
  try {
    const result = await protect(data, (progress) =>
      send({ type: "progress", progress })
    )
    send({ type: "done", result })
  } catch (error) {
    const known = error instanceof ProtectionError
    send({
      type: "error",
      code: known ? error.code : "unreadable_file",
      message: known ? error.message : "Não consegui ler os arquivos.",
      file_name: known ? error.file_name : null,
    })
  }
}
