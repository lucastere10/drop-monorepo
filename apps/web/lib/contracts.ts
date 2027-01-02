/**
 * Formats shared with the API and the finding engine. The rule is in /contracts:
 * change the schema, the example and these types together.
 */

export type PersonalDataKind = "name" | "cpf" | "cnpj" | "email" | "phone"
export type ColumnType = "text" | "integer" | "decimal" | "date" | "datetime" | "boolean"

export type ProtectedTable = {
  /** Also the multipart field name of its CSV. */
  id: string
  source: { file_name: string; sheet: string | null }
  n_rows: number
  columns: {
    name: string
    type: ColumnType
    protection: { kind: PersonalDataKind; masked_values: number } | null
  }[]
  dropped_columns: {
    name: string
    /** `personal_data`: personal, but of a kind that has no token, such as an address. */
    reason: "free_text" | "personal_data" | "empty"
  }[]
}

export type ProtectedUpload = { version: 1; tables: ProtectedTable[] }

/** One column with personal data, as the animation shows it. Never sent: it has real values. */
export type ProtectedColumnPreview = {
  table: string
  name: string
  kind: PersonalDataKind
  /** A few rows, for the before and after. */
  samples: { original: string; masked: string }[]
}

/** What the protection reports while it runs. The screen only listens to this. */
export type ProtectionProgress =
  | { step: "reading"; file_name: string }
  | { step: "searching" }
  | { step: "found"; columns: ProtectedColumnPreview[] }
  | { step: "protected"; columns: ProtectedColumnPreview[] }

export type ProtectionResult = {
  manifest: ProtectedUpload
  /** One normalized, masked CSV per table, by table id. */
  files: Map<string, Blob>
  /** Token to original value. Stays in this browser. */
  originals: Map<string, string>
}

export type ProtectFiles = (
  files: File[],
  onProgress: (progress: ProtectionProgress) => void
) => Promise<ProtectionResult>

export type FindingKind =
  | "threshold"
  | "relation"
  | "category_cross"
  | "change_over_time"
  | "concentration"
  | "before_after"
  | "group_difference"
  /** A chart that a person asked for in the chat. */
  | "requested"

export type ChartType =
  | "strip"
  | "scatter"
  | "heatmap"
  | "line"
  | "pareto"
  | "dumbbell"
  | "interval"
  | "bar"
export type ValueFormat = "integer" | "decimal" | "percent" | "currency" | "date" | "text"

export type Fact = { id: string; label: string; value: number | string; format: ValueFormat }
export type ChartAxis = { label: string; format: ValueFormat }

export type FindingChart = {
  type: ChartType
  x: ChartAxis
  y: ChartAxis
  /** heatmap: what the value of a cell is. Percent when absent. */
  cell?: ChartAxis
  /**
   * `value`: rows (strip, scatter, interval), cell (heatmap), running share (pareto), after
   * (dumbbell). `low` and `high`: where the middle half of the rows is (interval).
   */
  data: {
    x: number | string
    y: number | string
    value?: number
    low?: number
    high?: number
    highlight?: boolean
  }[]
  marks: { axis: "x" | "y"; at: number | string; label: string }[]
}

export type Finding = {
  version: 1
  id: string
  kind: FindingKind
  columns: {
    table: string
    name: string
    role: "measure" | "group" | "time" | "place" | "identifier"
  }[]
  strength: number
  /** Null when a person asked for the chart: nothing was tested. */
  p_value: number | null
  n: number
  /** Only part of the rows was used, such as one region. */
  scope?: { label: string; value: string }
  facts: Fact[]
  chart: FindingChart
  caveats: (
    | "small_sample"
    | "many_empty_values"
    | "not_a_cause"
    | "depends_on_quality_issue"
    /** One of the periods of the chart has less data than the others. */
    | "incomplete_period"
  )[]
}

export type CheckCode =
  | "missing_match"
  | "duplicate"
  | "value_mismatch"
  | "impossible_value"
  | "empty_values"
  | "different_spelling"
  | "extreme_value"

export type QualityIssue = {
  code: CheckCode
  columns: string[]
  count: number
  total: number
  message: string
  /**
   * total: it can change a sum or a count. gap: something is missing or written in two ways.
   * look: it may be right, and it does not change the grade.
   */
  effect?: "total" | "gap" | "look"
  /** The first ones, at most 20. Never in the public link. */
  rows?: { label: string; values: string[] }
}

/** What was checked in the data. Written by code. */
export type Health = {
  /** Follows the worst problem, not an average. */
  grade: "A" | "B" | "C" | "D" | "E"
  reason: string
  /** The most useful to trust the report come first. */
  passed: { code: CheckCode; message: string }[]
  not_checked: { code: CheckCode; message: string }[]
  /** Problems found that are not in `quality`, which lists the worst ones. */
  hidden: number
}

/** The size of things, from all the rows. */
export type Overview = {
  figures: { label: string; value: number; format: "integer" | "decimal" | "percent" | "currency" }[]
  period?: { from: string; to: string }
  /** A line by whole months or weeks: the first figure or, without a date, how many rows. */
  chart?: FindingChart
}

/** Numbers in `headline`, `summary`, `title` and `text` come as {{finding_id#fact_id}}. */
export type Report = {
  version: 1
  headline: string
  summary: string
  blocks: { id: string; finding_id: string; title: string; text: string }[]
  /** Reports made before these two parts do not have them. */
  overview?: Overview
  health?: Health
  quality: QualityIssue[]
  next_steps: string[]
  findings: Finding[]
}
