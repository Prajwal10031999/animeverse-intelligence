// Alternative production build with esbuild (no Vite needed). Produces the same layout as `vite build`:
//   dist/index.html, dist/assets/app.js, dist/assets/app.css, plus everything in public/.
// Used (a) in environments without npm registry access and (b) as a fallback by scripts\setup.ps1.
// esbuild and react are taken from ./node_modules, or from ANIMEVERSE_NODE_PATH (a node_modules folder).
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const extra = process.env.ANIMEVERSE_NODE_PATH ? resolve(process.env.ANIMEVERSE_NODE_PATH) : null;
const searchDirs = [join(root, "node_modules"), ...(extra ? [extra] : [])].filter((d) => existsSync(d));

function load(name) {
  for (const dir of searchDirs) {
    try {
      return createRequire(join(dir, "noop.js"))(name);
    } catch {
      /* try next */
    }
  }
  throw new Error(`Cannot find "${name}". Run "npm install" in frontend/ or set ANIMEVERSE_NODE_PATH.`);
}

const esbuild = load("esbuild");
const dist = join(root, "dist");
rmSync(dist, { recursive: true, force: true });
mkdirSync(join(dist, "assets"), { recursive: true });

const result = await esbuild.build({
  entryPoints: { app: join(root, "src", "main.tsx") },
  bundle: true,
  outdir: join(dist, "assets"),
  format: "esm",
  target: ["es2022", "chrome110", "firefox110", "safari16"],
  jsx: "automatic",
  minify: true,
  sourcemap: false,
  legalComments: "none",
  nodePaths: searchDirs,
  define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".svg": "file" },
  metafile: true,
  logLevel: "warning",
});

cpSync(join(root, "public"), dist, { recursive: true });

let html = readFileSync(join(root, "index.html"), "utf8");
html = html
  .replace(/<script type="module" src="\/src\/main\.tsx"><\/script>/, '<script type="module" src="/assets/app.js"></script>')
  .replace("</head>", '    <link rel="stylesheet" href="/assets/app.css" />\n  </head>');
if (!html.includes("/assets/app.js")) throw new Error("index.html entry script tag not found");
writeFileSync(join(dist, "index.html"), html);

const out = Object.entries(result.metafile.outputs).map(([f, o]) => `${f.replace(root + "/", "")} ${(o.bytes / 1024).toFixed(1)} kB`);
console.log(`esbuild build complete:\n  ${out.join("\n  ")}`);
