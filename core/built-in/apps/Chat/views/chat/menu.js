import { el, icon, press } from "./parts.js";

// A button under the field, and the list it opens, to pick something for the open chat. draw is called when the list opens or closes, and opened when it has just opened.
// above: what is over the rows, if the user can go there with the arrows.
export function menu(root, main, { cls = "", above, draw, opened }) {
  const button = press("quiet", "", "", () => show(!shown)), list = el("div", `menu picker ${cls}`), all = el("div", "all"), hint = el("div", "hint"), under = el("div", "under");
  let shown = false;
  under.append(hint); list.append(...above ? [above] : [], all, under);
  button.ariaHasPopup = "true";

  function show(yes, back = button) {
    if (shown === yes) return;
    shown = yes;
    if (!yes) { list.remove(); draw(); back?.focus(); return; }
    hint.textContent = "For this chat and new ones"; hint.classList.remove("wrong");
    root.parentElement.append(list); opened();
  }
  function name(text, title) {
    button.innerHTML = `<span></span>${icon("arrow")}`;
    button.firstChild.textContent = text; button.title = title;
    button.classList.toggle("on", shown); button.ariaExpanded = shown;
    if (!button.isConnected) root.append(button);
  }
  function row(text, on, pick) {        // pick keeps what the user wants, and fails if that does not work
    const words = el("span", "text");
    words.append(el("span", "", text));
    const b = press(on ? "on" : "", "", words, async () => {
      try { await pick(); } catch { hint.textContent = "That was not saved. Try again."; hint.classList.add("wrong"); return; }
      show(false, main.box);
    });
    if (on) { b.ariaCurrent = "true"; b.insertAdjacentHTML("beforeend", icon("check")); }
    return b;
  }
  list.addEventListener("keydown", e => {
    const rows = [...all.querySelectorAll("button")], at = rows.indexOf(document.activeElement), to = { ArrowDown: at + 1, ArrowUp: at - 1 }[e.key];
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); show(false); }
    else if (to !== undefined) { e.preventDefault(); (to < 0 && above || rows[Math.max(0, Math.min(to, rows.length - 1))])?.focus(); }
  });
  addEventListener("pointerdown", e => { if (shown && !list.contains(e.target) && !button.contains(e.target)) show(false, null); });
  addEventListener("blur", () => { if (shown) show(false, null); });      // the user went to another view
  return { button, list, all, under, name, row, show, shown: () => shown };
}
