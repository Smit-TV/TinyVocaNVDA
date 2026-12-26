// Tiny Voca Fast: reads [language, text] in JSON, a line each, and answers with tvfRead's result (jsfront.py).
"use strict";
const fs = require("fs"), path = require("path"), vm = require("vm"), readline = require("readline");
const contexts = {};
function context(language) {
  if (!contexts[language]) {
    const box = vm.createContext({}, { codeGeneration: { strings: false, wasm: false } });
    for (const file of [language + "/normalize.js", language + "/g2p.js", "tvf.js"])
      vm.runInContext(fs.readFileSync(path.join(__dirname, file), "utf8"), box);
    contexts[language] = box;
  }
  return contexts[language];
}
readline.createInterface({ input: process.stdin, terminal: false }).on("line", (line) => {
  let answer;
  try {
    const [language, text] = JSON.parse(line);
    if (!["ko", "ja", "be", "zh_po"].includes(language)) throw new Error("language");
    answer = { result: vm.runInContext("tvfRead", context(language))(language, text) };
  } catch (e) {
    answer = { error: String(e) };
  }
  process.stdout.write(JSON.stringify(answer) + "\n");
}).on("close", () => process.exit(0));
process.stdout.write("ready\n");
