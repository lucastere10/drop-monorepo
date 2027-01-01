// The Docker image only gets apps/web, so the example report also lives here. This refreshes the
// copy from /contracts before each build; inside Docker there is no /contracts and the copy stays.
import { copyFileSync, existsSync } from "node:fs"

const source = new URL("../../../contracts/examples/report.json", import.meta.url)
const copy = new URL("../app/exemplo/report.json", import.meta.url)

if (existsSync(source)) copyFileSync(source, copy)
