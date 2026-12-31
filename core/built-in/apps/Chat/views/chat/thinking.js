import { menu } from "./menu.js";
import { el } from "./parts.js";

// How much the model of the open chat thinks. Its provider says which levels there are. Without a choice, there is no button.
const NAMES = { "": "Default", on: "On", off: "Off", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Max" };       // in the order of the menu. One that is not here comes last
const nameOf = effort => NAMES[effort] ?? effort, place = effort => (Object.keys(NAMES).indexOf(effort) + 1) || Infinity;

export function thinking(root, main) {
  const { button, list, all, name, row, show } = menu(root, main, { cls: "thinks", draw, opened });
  let now = {}, of = "", efforts = [];        // of: the model that has these efforts
  list.prepend(el("div", "tool", "How much it thinks"));

  function draw() {
    if (efforts.length < 2) { show(false, null); button.remove(); return; }
    name(`Thinking: ${nameOf(now.effort).toLowerCase()}`, "Pick how much it thinks");
    all.replaceChildren(...["", ...efforts].map(effort => row(nameOf(effort), effort === now.effort, async () => {
      await chats.pick(now.provider, now.model, undefined, effort);
      now = { ...now, effort };
    })));
  }
  function opened() {
    draw();
    list.style.left = `${Math.max(0, Math.min(root.offsetLeft, root.parentElement.clientWidth - list.offsetWidth))}px`;
    (all.querySelector(".on") ?? all.firstChild).focus();
  }
  chats.model(async value => {
    const model = JSON.stringify([value.provider, value.model]);
    now = value;
    if (model !== of) {
      of = model; efforts = []; draw();
      const got = value.model ? await chats.efforts(value.provider, value.model).catch(() => []) : [];
      if (model !== of) return;        // another one was picked meanwhile
      efforts = got.sort((a, b) => place(a) - place(b));
    }
    draw();
  });
}
