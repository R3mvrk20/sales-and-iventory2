// Copies Bootstrap from node_modules into the Django static folder so the app works offline.
const fs = require("fs");
const path = require("path");

const dist = path.join(__dirname, "node_modules", "bootstrap", "dist");
const target = path.join(__dirname, "..", "static", "vendor", "bootstrap");
const files = [
  ["css/bootstrap.min.css", "css/bootstrap.min.css"],
  ["js/bootstrap.bundle.min.js", "js/bootstrap.bundle.min.js"],
];

if (!fs.existsSync(dist)) {
  console.error("Bootstrap is not installed yet. Run: npm install --save-dev bootstrap");
  process.exit(1);
}
for (const [from, to] of files) {
  const destination = path.join(target, to);
  fs.mkdirSync(path.dirname(destination), { recursive: true });
  fs.copyFileSync(path.join(dist, from), destination);
  console.log("copied", to);
}
console.log("Done. Restart the Django server so it picks up the local files.");
