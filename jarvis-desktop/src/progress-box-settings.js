/** Settings: this computer's floating progress box switch (progress_box.rs). */
const box = document.getElementById("progress-box-show");
const line = document.getElementById("progress-box-status");
const invoke = globalThis.__TAURI__?.core?.invoke;

if (box && typeof invoke === "function") {
  invoke("get_progress_box").then((on) => { box.checked = on === true; }).catch(() => {});
  box.addEventListener("change", async () => {
    const wanted = box.checked;
    try {
      await invoke("set_progress_box", { on: wanted });
      line.textContent = "";
    } catch (e) {
      box.checked = !wanted;
      line.textContent = `Not saved: ${e && e.message ? e.message : e}`;
    }
  });
}
