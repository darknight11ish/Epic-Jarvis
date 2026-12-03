// The Settings card "Hang and crash notes" can show the newest backend lines
// (2026-12-03, field test: instant answers failed on the owner's PC and the
// only way to read why was to hunt for backend.log). This pins the wiring: the
// button, the read-only block, the handler, the allowed read and the Rust
// command being registered. Nothing here runs the command.
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../src/settings.html", import.meta.url), "utf8");
const js = readFileSync(new URL("../src/settings.js", import.meta.url), "utf8");
const lib = readFileSync(new URL("../src-tauri/src/lib.rs", import.meta.url), "utf8");
const log = readFileSync(new URL("../src-tauri/src/logfile.rs", import.meta.url), "utf8");

let failed = 0;
function check(name, ok) {
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}`);
  if (!ok) failed += 1;
}

check("the button is inside the crash-notes card", /id="crash-notes"[\s\S]*id="show-backend-log"[\s\S]*<\/section>/.test(html));
check("the log block is hidden until asked for", /id="backend-log"[^>]*hidden/.test(html));
check("the note says secrets are taken out and nothing changes", /taken out first[\s\S]*Nothing here changes anything/.test(html));
check("the handler reads through the command, read only", js.includes('invoke("backend_log_tail")'));
check("the read is on the bounded-read list", /OPEN_READS[\s\S]*"backend_log_tail"/.test(js));
check("the command is registered", lib.includes("logfile::backend_log_tail"));
check("the command scrubs every line twice", /crash_notes::scrub[\s\S]*log_scrub::scrub_log_line/.test(log));
check("the tail is capped in lines and bytes", log.includes("BACKEND_TAIL_LINES") && log.includes("BACKEND_TAIL_BYTES"));
check("the card text never writes to the log", !/backend_log_tail[\s\S]{0,400}(write|append|remove_file)/.test(log.slice(log.indexOf("pub fn backend_log_tail"), log.indexOf("pub fn backend_log_tail") + 900)));

if (failed) {
  console.log(`\n${failed} failed`);
  process.exit(1);
}
console.log("\nall passed");
