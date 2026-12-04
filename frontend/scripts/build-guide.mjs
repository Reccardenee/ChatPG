// Build a self-contained HTML copy of docs/USER_GUIDE.md for the release ZIP.
// Images are inlined as data URIs, so the HTML works on its own without the
// docs/ tree. The PDF is produced from this HTML by scripts/build-guide.ps1.
//
// Usage: node scripts/build-guide.mjs [output-dir]
import { mkdir, readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { marked } from "marked"

const here = path.dirname(fileURLToPath(import.meta.url))
const repo = path.resolve(here, "..", "..")
const docsDir = path.join(repo, "docs")
const outDir = path.resolve(process.argv[2] ?? path.join(repo, "build", "guide"))

const MIME = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".svg": "image/svg+xml",
  ".gif": "image/gif",
}

const markdown = await readFile(path.join(docsDir, "USER_GUIDE.md"), "utf-8")

// Inline every local image so the HTML is a single portable file.
const imagePattern = /!\[([^\]]*)\]\(([^)\s]+)\)/g
const images = [...markdown.matchAll(imagePattern)]
let inlined = markdown
for (const [whole, alt, src] of images) {
  if (/^(https?:|data:)/i.test(src)) continue
  const file = path.resolve(docsDir, src)
  const ext = path.extname(file).toLowerCase()
  const mime = MIME[ext] ?? "application/octet-stream"
  const data = await readFile(file)
  inlined = inlined.replace(whole, `![${alt}](data:${mime};base64,${data.toString("base64")})`)
}

function slug(text) {
  return text
    .toLowerCase()
    .replace(/<[^>]+>/g, "")
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .trim()
    .replace(/\s+/g, "-")
}

let body = marked.parse(inlined, { gfm: true })
body = body.replace(/<h([1-6])>(.*?)<\/h\1>/g, (_m, level, text) => {
  return `<h${level} id="${slug(text)}">${text}</h${level}>`
})

const built = new Date().toISOString().slice(0, 10)

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ChatPG — Player's Guide</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body {
    margin: 0 auto;
    max-width: 900px;
    padding: 48px 32px 96px;
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    font-size: 15.5px;
    line-height: 1.65;
    color: #1c1c22;
    background: #fff;
  }
  h1, h2, h3, h4 { line-height: 1.25; color: #111; }
  h1 { font-size: 2.1em; margin: 0 0 0.4em; letter-spacing: -0.01em; }
  h2 {
    font-size: 1.5em;
    margin: 2.2em 0 0.7em;
    padding-bottom: 0.25em;
    border-bottom: 1px solid #dcdce4;
    break-after: avoid;
  }
  h3 { font-size: 1.15em; margin: 1.6em 0 0.5em; break-after: avoid; }
  p, li { orphans: 3; widows: 3; }
  a { color: #7a3d0c; text-decoration: none; }
  a:hover { text-decoration: underline; }
  code {
    font-family: "Cascadia Mono", Consolas, "Courier New", monospace;
    font-size: 0.88em;
    background: #f2f2f5;
    border: 1px solid #e2e2e8;
    border-radius: 4px;
    padding: 0.1em 0.35em;
  }
  pre {
    background: #f7f7fa;
    border: 1px solid #e2e2e8;
    border-radius: 8px;
    padding: 14px 16px;
    overflow-x: auto;
    break-inside: avoid;
  }
  pre code { background: none; border: 0; padding: 0; font-size: 0.86em; }
  blockquote {
    margin: 1.2em 0;
    padding: 0.4em 1em;
    border-left: 4px solid #c9a227;
    background: #fbf7ea;
    color: #3d3524;
  }
  img {
    display: block;
    width: 100%;
    height: auto;
    margin: 1em 0 1.4em;
    border: 1px solid #d8d8e0;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
    break-inside: avoid;
  }
  table {
    width: 100%;
    border-collapse: collapse;
    margin: 1.2em 0;
    font-size: 0.94em;
    break-inside: avoid;
  }
  th, td { border: 1px solid #dcdce4; padding: 7px 10px; text-align: left; vertical-align: top; }
  th { background: #f4f4f8; font-weight: 600; }
  tbody tr:nth-child(even) { background: #fafafc; }
  hr { border: 0; border-top: 1px solid #e2e2e8; margin: 2.4em 0; }
  ul, ol { padding-left: 1.4em; }
  li { margin: 0.25em 0; }
  .footer-note { margin-top: 3em; color: #6b6b78; font-size: 0.85em; }
  @media print {
    @page { margin: 16mm 14mm; }
    body { max-width: none; padding: 0; font-size: 11pt; }
    a { color: inherit; }
    h2 { break-before: auto; }
    img { box-shadow: none; }
  }
</style>
</head>
<body>
${body}
<p class="footer-note">ChatPG test build · guide generated ${built} from docs/USER_GUIDE.md</p>
</body>
</html>
`

await mkdir(outDir, { recursive: true })
const outFile = path.join(outDir, "USER_GUIDE.html")
await writeFile(outFile, html, "utf-8")
console.log(`Wrote ${outFile} (${images.length} images inlined)`)
