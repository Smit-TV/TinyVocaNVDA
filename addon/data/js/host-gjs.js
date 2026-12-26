// Tiny Voca Fast: as host-node.js, for gjs. The languages' scripts share one global object, as they do in a browser.
const { Gio, GLib } = imports.gi;
const GioUnix = imports.gi.GioUnix;
const folder = ARGV[0], loaded = {};
const input = new Gio.DataInputStream({ base_stream: new GioUnix.InputStream({ fd: 0, close_fd: false }) });
function load(language) {
  if (loaded[language]) return;
  for (const file of [language + "/normalize.js", language + "/g2p.js", "tvf.js"])
    (0, eval)(new TextDecoder().decode(GLib.file_get_contents(folder + "/" + file)[1]));
  loaded[language] = true;
}
print("ready");
for (;;) {
  const [line] = input.read_line_utf8(null);
  if (line === null) break;
  let answer;
  try {
    const [language, text] = JSON.parse(line);
    if (!["ko", "ja", "be", "zh_po"].includes(language)) throw new Error("language");
    load(language);
    answer = { result: globalThis.tvfRead(language, text) };
  } catch (e) {
    answer = { error: String(e) };
  }
  print(JSON.stringify(answer));
}
