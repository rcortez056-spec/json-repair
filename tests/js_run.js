// Reads a JSON file of [{text, indent}] and writes the JavaScript repair results as JSON.
const fs = require("fs");
const { repair } = require("../docs/jsonrepair.js");
const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const out = cases.map((c) => {
  try {
    return repair(c.text, c.indent === undefined ? null : c.indent);
  } catch (exc) {
    return { threw: String(exc) };
  }
});
fs.writeFileSync(process.argv[3], JSON.stringify(out));
