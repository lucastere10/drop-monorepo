export type ProtectionErrorCode =
  /** Not a CSV, Excel (.xlsx) or JSON file. */
  | "unsupported_format"
  /** Broken, protected by password, or not text. */
  | "unreadable_file"
  /** More than one way to read it. The message says what to fix. */
  | "ambiguous_file"
  | "empty_file"
  /** Personal data was still there after masking. Nothing was sent. */
  | "not_protected"
  | "upload_failed"

/** `message` is in Portuguese and ready to show. It may quote the file: never log it. */
export class ProtectionError extends Error {
  constructor(
    readonly code: ProtectionErrorCode,
    message: string,
    readonly file_name: string | null = null
  ) {
    super(message)
    this.name = "ProtectionError"
  }
}
