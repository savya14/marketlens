// Files as GitHub Pages serves them: below /marketlens/, a folder is its index.html, and 404.html is the answer for
// everything else. usage: node tests/showcase/serve.mjs FOLDER PORT
import { readFile, stat } from "node:fs/promises";
import { createServer } from "node:http";
import path from "node:path";

const [folder = "showcase/out", port = "8097"] = process.argv.slice(2);
const BASE = "/marketlens";
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".txt": "text/plain; charset=utf-8",
  ".xml": "application/xml",
  ".woff2": "font/woff2",
  ".avif": "image/avif",
  ".jpg": "image/jpeg",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".mp4": "video/mp4",
};
const root = path.resolve(folder);

createServer(async (request, response) => {
  const { pathname } = new URL(request.url ?? "/", "http://localhost");
  let file = path.join(root, decodeURIComponent(pathname.slice(BASE.length)));
  const known = pathname.startsWith(`${BASE}/`) && file.startsWith(root) ? await stat(file).catch(() => null) : null;
  if (known?.isDirectory() && !pathname.endsWith("/")) {
    response.writeHead(301, { location: `${pathname}/` }).end();
    return;
  }
  if (known?.isDirectory()) file = path.join(file, "index.html");
  const body = known ? await readFile(file).catch(() => null) : null;
  const type = body ? (TYPES[path.extname(file)] ?? "application/octet-stream") : TYPES[".html"];
  response.writeHead(body ? 200 : 404, { "content-type": type, "cache-control": "max-age=600" });
  response.end(body ?? (await readFile(path.join(root, "404.html"))));
}).listen(Number(port));
