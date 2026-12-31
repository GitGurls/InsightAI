const fs = require("node:fs");
fs.mkdirSync("static/vendor", { recursive: true });
for (const [name, path] of Object.entries({
  "lucide.js": "lucide/dist/umd/lucide.min.js",
  "plotly.js": "plotly.js-dist-min/plotly.min.js",
  "inter.woff2":
    "@fontsource-variable/inter/files/inter-latin-wght-normal.woff2",
  "marked.js": "marked/marked.min.js",
  "purify.js": "dompurify/dist/purify.min.js",
}))
  fs.copyFileSync("node_modules/" + path, "static/vendor/" + name);
