import { el, icon, press } from "./parts.js";

// How much the model of the open chat thinks. Its provider says which levels there are. Without a choice, there is no button.
const NAMES = { "": "Default", on: "On", off: "Off", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max" };       // in the order of the menu. One that is not here comes last
const nameOf = effort => NAMES[effort] ?? effort, place = effort => (Object.keys(NAMES).indexOf(effort) + 1) || Infinity;

export function thinking(root, main) {
  const button = press("quiet", "", "", () => show(!shown)), list = el("div", "menu picker thinks"), all = el("div", "all"), hint = el("div", "hint"), under = el("div", "under");
  let now = {}, of = "", efforts = [], shown = false;        // of: the model that has these efforts
  under.append(hint); list.append(el("div", "tool", "How much it thinks"), all, under);
  button.ariaHasPopup = "true";

  function draw() {
    if (efforts.length < 2) { show(false, null); button.remove(); return; }
    button.innerHTML = `<span></span>${icon("arrow")}`;
    button.firstChild.textContent = `Thinking: ${nameOf(now.effort).toLowerCase()}`;
    button.title = "Pick how much it thinks";
    button.classList.toggle("on", shown); button.ariaExpanded = shown;
    if (!button.isConnected) root.append(button);
    all.replaceChildren(...["", ...efforts].map(effort => {
      const on = effort === now.effort, text = el("span", "text");
      text.append(el("span", "", nameOf(effort)));
      const b = press(on ? "on" : "", "", text, () => pick(effort));
      if (on) { b.ariaCurrent = "true"; b.insertAdjacentHTML("beforeend", icon("check")); }
      return b;
    }));
  }
  function show(yes, back = button) {
    if (shown === yes) return;
    shown = yes;
    if (!yes) { list.remove(); draw(); back?.focus(); return; }
    hint.textContent = "For this chat and new ones"; hint.classList.remove("wrong");
    root.parentElement.append(list); draw();
    list.style.left = `${Math.max(0, Math.min(root.offsetLeft, root.parentElement.clientWidth - list.offsetWidth))}px`;
    (all.querySelector(".on") ?? all.firstChild).focus();
  }
  async function pick(effort) {
    try { await chats.pick(now.provider, now.model, undefined, effort); } catch { hint.textContent = "That was not saved. Try again."; hint.classList.add("wrong"); return; }
    now = { ...now, effort };
    show(false, main.box);
  }
  list.addEventListener("keydown", e => {
    const rows = [...all.children], to = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); show(false); }
    else if (to) { e.preventDefault(); rows[Math.max(0, Math.min(rows.indexOf(document.activeElement) + to, rows.length - 1))].focus(); }
  });
  addEventListener("pointerdown", e => { if (shown && !list.contains(e.target) && !button.contains(e.target)) show(false, null); });
  addEventListener("blur", () => { if (shown) show(false, null); });      // the user went to another view
  chats.model(async value => {
    const name = JSON.stringify([value.provider, value.model]);
    now = value;
    if (name !== of) {
      of = name; efforts = []; draw();
      const got = value.model ? await chats.efforts(value.provider, value.model).catch(() => []) : [];
      if (name !== of) return;        // another one was picked meanwhile
      efforts = got.sort((a, b) => place(a) - place(b));
    }
    draw();
  });
}
