/**
 * Settings: this computer's floating progress box switches (progress_box.rs)
 * and the model servers' windows switch (model_windows.rs).
 */
const invoke = globalThis.__TAURI__?.core?.invoke;

function wire(id, statusId, getCmd, setCmd, argName, saidLine) {
  const box = document.getElementById(id);
  const line = document.getElementById(statusId);
  if (!box || typeof invoke !== "function") return;
  invoke(getCmd).then((on) => { box.checked = on === true; }).catch(() => {});
  box.addEventListener("change", async () => {
    const wanted = box.checked;
    box.disabled = true;
    try {
      const said = await invoke(setCmd, { [argName]: wanted });
      if (line) line.textContent = saidLine && typeof said === "string" ? said : "";
    } catch (e) {
      box.checked = !wanted;
      if (line) line.textContent = `Not saved: ${e && e.message ? e.message : e}`;
    } finally {
      box.disabled = false;
    }
  });
}

wire("progress-box-show", "progress-box-status", "get_progress_box", "set_progress_box", "on", false);
wire("progress-box-always", "progress-box-status", "get_progress_box_always", "set_progress_box_always", "always", false);
// The model windows switch answers in a sentence (what it did, or that it
// takes effect at the next backend update), shown under the row.
wire("model-windows-show", "model-windows-status", "get_model_windows", "set_model_windows", "show", true);
