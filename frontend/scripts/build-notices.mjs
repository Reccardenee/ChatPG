import { readdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const { packages } = JSON.parse(await readFile(join(root, "package-lock.json"), "utf8"));
const notices = new Map();
for (const [location, entry] of Object.entries(packages)) {
  if (!location || entry.dev) continue;
  const directory = join(root, location);
  let files;
  try {
    files = await readdir(directory, { withFileTypes: true });
  } catch (error) {
    if (error.code === "ENOENT" && entry.optional) continue;
    throw error;
  }
  const manifest = JSON.parse(await readFile(join(directory, "package.json"), "utf8"));
  const id = `${manifest.name}@${manifest.version}`;
  if (notices.has(id)) continue;
  const filenames = files
    .filter((file) => file.isFile() && /^(licen[cs]e|copying|notice|ofl)(?:$|[.-])/i.test(file.name))
    .map((file) => file.name).sort();
  const texts = await Promise.all(filenames.map(async (name) =>
    `--- ${name} ---\n${(await readFile(join(directory, name), "utf8")).trim()}`));
  if (!texts.length && manifest.license) {
    throw new Error(`No license text found for ${id} (${manifest.license})`);
  }
  notices.set(id, [id, ...texts].join("\n\n"));
}
await writeFile(process.argv[2], [...notices.values()].join("\n\n========================================\n\n") + "\n");
