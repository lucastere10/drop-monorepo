/** Builds small .xlsx files for the tests, so each test shows what is in the sheet. */
import { crc32 } from "node:zlib"

type Styled = { value: number; format: string }
type Sheet = {
  rows: (string | number | boolean | null | Styled)[][]
  merged?: string[]
}

const escape = (text: string) =>
  text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;")
const HEAD = '<?xml version="1.0" encoding="UTF-8"?>'
const MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
const DOC =
  "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
const PACKAGE = "http://schemas.openxmlformats.org/package/2006"

export function xlsx(name: string, sheets: Record<string, Sheet>): File {
  const formats: string[] = []
  const cellXml = (cell: Sheet["rows"][number][number], ref: string) => {
    if (cell === null) return ""
    if (typeof cell === "string") {
      return `<c r="${ref}" t="inlineStr"><is><t>${escape(cell)}</t></is></c>`
    }
    if (typeof cell === "boolean")
      return `<c r="${ref}" t="b"><v>${+cell}</v></c>`
    if (typeof cell === "number") return `<c r="${ref}"><v>${cell}</v></c>`
    if (!formats.includes(cell.format)) formats.push(cell.format)
    const style = formats.indexOf(cell.format) + 1
    return `<c r="${ref}" s="${style}"><v>${cell.value}</v></c>`
  }
  const bodies = Object.values(sheets).map(({ rows, merged = [] }) => {
    const data = rows.map((row, r) => {
      const cells = row.map((cell, c) =>
        cellXml(cell, String.fromCharCode(65 + c) + (r + 1))
      )
      return `<row r="${r + 1}">${cells.join("")}</row>`
    })
    const ranges = merged.map((ref) => `<mergeCell ref="${ref}"/>`).join("")
    return (
      `${HEAD}<worksheet xmlns="${MAIN}"><sheetData>${data.join("")}</sheetData>` +
      (ranges && `<mergeCells>${ranges}</mergeCells>`) +
      "</worksheet>"
    )
  })
  const names = Object.keys(sheets)
  const files: Record<string, string> = {
    "[Content_Types].xml": `${HEAD}<Types xmlns="${PACKAGE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/></Types>`,
    "_rels/.rels": `${HEAD}<Relationships xmlns="${PACKAGE}/relationships"><Relationship Id="rId1" Type="${DOC}/officeDocument" Target="xl/workbook.xml"/></Relationships>`,
    "xl/workbook.xml": `${HEAD}<workbook xmlns="${MAIN}" xmlns:r="${DOC}"><sheets>${names
      .map(
        (n, i) =>
          `<sheet name="${escape(n)}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`
      )
      .join("")}</sheets></workbook>`,
    "xl/_rels/workbook.xml.rels": `${HEAD}<Relationships xmlns="${PACKAGE}/relationships">${names
      .map(
        (_, i) =>
          `<Relationship Id="rId${i + 1}" Type="${DOC}/worksheet" Target="worksheets/sheet${i + 1}.xml"/>`
      )
      .join(
        ""
      )}<Relationship Id="rId99" Type="${DOC}/styles" Target="styles.xml"/></Relationships>`,
    "xl/styles.xml": `${HEAD}<styleSheet xmlns="${MAIN}"><numFmts>${formats
      .map(
        (f, i) => `<numFmt numFmtId="${200 + i}" formatCode="${escape(f)}"/>`
      )
      .join("")}</numFmts><cellXfs><xf numFmtId="0"/>${formats
      .map((_, i) => `<xf numFmtId="${200 + i}" applyNumberFormat="1"/>`)
      .join("")}</cellXfs></styleSheet>`,
  }
  bodies.forEach((body, i) => (files[`xl/worksheets/sheet${i + 1}.xml`] = body))
  return new File([new Uint8Array(zip(files))], name)
}

/** A zip without compression. */
function zip(files: Record<string, string>): Buffer {
  const locals: Buffer[] = []
  const central: Buffer[] = []
  let offset = 0
  for (const [name, text] of Object.entries(files)) {
    const data = Buffer.from(text)
    const sizes = Buffer.alloc(16)
    sizes.writeUInt32LE(crc32(data), 0)
    sizes.writeUInt32LE(data.length, 4)
    sizes.writeUInt32LE(data.length, 8)
    sizes.writeUInt16LE(name.length, 12)
    const version = Buffer.from([20, 0, 0, 8, 0, 0, 0, 0, 0, 0])
    const local = Buffer.concat([
      ...[Buffer.from("PK\x03\x04"), version, sizes, Buffer.from(name), data],
    ])
    const tail = Buffer.alloc(14)
    tail.writeUInt32LE(offset, 10)
    central.push(
      Buffer.concat([
        ...[Buffer.from("PK\x01\x02"), Buffer.from([20, 0]), version, sizes],
        ...[tail.subarray(0, 14), Buffer.from(name)],
      ])
    )
    locals.push(local)
    offset += local.length
  }
  const directory = Buffer.concat(central)
  const end = Buffer.alloc(18)
  end.writeUInt16LE(central.length, 4)
  end.writeUInt16LE(central.length, 6)
  end.writeUInt32LE(directory.length, 8)
  end.writeUInt32LE(offset, 12)
  return Buffer.concat([...locals, directory, Buffer.from("PK\x05\x06"), end])
}
