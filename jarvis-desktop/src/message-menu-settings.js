/** Settings -> Appearance -> "Darken behind the message menu" (this PC only). */
import { DIM_KEY, darkenOn } from "./message-menu.js";

const box = document.getElementById("menu-dim");
if (box) {
  box.checked = darkenOn();
  box.addEventListener("change", () => {
    try {
      localStorage.setItem(DIM_KEY, box.checked ? "1" : "0");
    } catch { /* no storage: it stays off */ }
  });
}
