// Settings -> Permissions -> "Atlas's access at a glance": it shows what the
// PC sends, a refusal stays on screen, and its buttons look like the app's.
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const view = {
  lockdown: { on: false },
  permissions: { recent: [{ at: 1, what: "Web search", how: "Ran", times: 2 }],
    unused: [{ action: "email_read", title: "Read your email" }], unused_days: 9 },
};
function mock(d) {
  const core = window.__TAURI__.core;
  const invoke = core.invoke;
  core.invoke = async (cmd, args) => {
    if (cmd === "get_asks_first") return JSON.parse(JSON.stringify(d));
    if (cmd === "set_asks_first") throw "The connection is stale, so nothing was sent.";
    return invoke(cmd, args);
  };
}
const page = await K.open(browser, base, "settings.html", {}, { width: 900, height: 900 });
await page.addInitScript(mock, view);
await page.reload();
await page.waitForSelector("#perm-unused button", { state: "attached" });

assert.match(await page.textContent("#perm-recent"), /Web search \(2 times\)/);
for (const sel of ["#perm-pause", "#permissions [data-perm-windows]", "#perm-unused button"]) {
  const classes = await page.locator(sel).evaluateAll((els) => els.map((e) => e.className));
  assert.ok(classes.length && classes.every((c) => c.split(" ").includes("btn")), `${sel}: ${classes}`);
}
for (const sel of ["#perm-pause", "#perm-unused button"]) {
  await page.locator(sel).first().evaluate((b) => b.click());
  await page.waitForTimeout(300);
  assert.equal(await page.textContent("#perm-pause-said"),
    "The connection is stale, so nothing was sent.", `${sel}: the refusal is still shown`);
}
assert.deepEqual(page.__errors, []);
await browser.close();
close();
console.log("permissions-card: ok");
