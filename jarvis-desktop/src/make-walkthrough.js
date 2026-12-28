/**
 * make-walkthrough.js - the walkthrough's three "Make Atlas yours" examples.
 * A tap shows how that one is built, from the same make-your-own.json the
 * "Make your own" page reads. No command is called: nothing leaves this page.
 */
import { drawPlan, plan } from "./make-match.js";

const out = document.getElementById("make-plan");
const chips = [...document.querySelectorAll(".make-chip")];

fetch("make-your-own.json")
  .then((response) => response.json())
  .then((data) => {
    for (const chip of chips) {
      chip.setAttribute("aria-expanded", "false");
      chip.addEventListener("click", () => {
        const example = data.examples[Number(chip.dataset.nExample)];
        drawPlan(out, data, plan(data, example));
        const said = document.createElement("p");
        said.textContent = `“${example}”`;
        out.insertBefore(said, out.children[1] ?? null);
        out.hidden = false;
        for (const other of chips) other.setAttribute("aria-expanded", String(other === chip));
        out.scrollIntoView({ block: "nearest" });
      });
    }
  })
  .catch((error) => console.error("[onboarding] could not read the examples:", error));
