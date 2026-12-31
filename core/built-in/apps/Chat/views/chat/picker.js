import { markdown } from "./markdown.js";
import { el, first, icon, press } from "./parts.js";

// Which model answers in the open chat, also in its side questions. Only providers that are connected are there. Each provider lists its own models, so one that cannot does not hold up the others.
export function picker(root, main) {
  const button = press("quiet", "", "", () => show(!shown)), list = el("div", "menu picker"), find = el("input"), all = el("div", "all"), hint = el("div", "hint"), under = el("div", "under");
  let now = null, shown = false, known = null, found = {};      // known: the providers that are connected, and found: the models of each. Both are nothing while it is still looking
  find.placeholder = find.ariaLabel = "Find a model"; find.type = "search"; under.append(hint, press("quiet", "", "Model providers", () => { show(false, null); novum.setup(); }));
  list.append(find, all, under);
  button.ariaHasPopup = "true";
  const note = text => { const d = markdown(text); d.classList.add("none"); return d; };

  function draw() {
    button.innerHTML = `<span></span>${icon("arrow")}`;
    button.firstChild.textContent = now.model || "Pick a model";
    button.title = now.model ? `${now.model} answers. Pick another one` : "Pick a model";
    button.classList.toggle("on", shown); button.ariaExpanded = shown;
    if (!shown) return;
    const words = find.value.toLowerCase().split(/\s+/), place = all.scrollTop, had = all.contains(document.activeElement) && document.activeElement.dataset.key;
    if (!known) { const wait = el("div", "tool", "Looking for your models"); wait.append(el("i", "spin")); all.replaceChildren(wait); return; }
    all.replaceChildren(...known.flatMap(({ id: provider, name: title }) => {
      const got = found[provider], listed = got?.models ?? [], missing = provider === now.provider && now.model && !listed.includes(now.model), head = el("div", "tool", title);
      const names = [...(missing ? [now.model] : []), ...listed].filter(n => words.every(w => `${title} ${n}`.toLowerCase().includes(w)));
      if (!got) head.append(el("i", "spin"));
      const rows = names.map(name => {
        const on = provider === now.provider && name === now.model, text = el("span", "text");
        text.append(el("span", "", name));
        const b = press(on ? "on" : "", "", text, () => pick(provider, name));
        if (on) { b.ariaCurrent = "true"; b.insertAdjacentHTML("beforeend", icon("check")); }
        b.dataset.key = `${provider} ${name}`; b.title = name;
        return b;
      });
      const why = got && (got.problem || !got.models.length && "It has no models.");
      return find.value && !rows.length ? [] : [head, ...rows, why ? note(first(why)) : ""];
    }));
    if (!all.childElementCount) all.append(el("p", "none", known.length ? "No model has that name." : "No provider is connected."));
    all.scrollTop = place;
    if (had) [...all.querySelectorAll("button")].find(b => b.dataset.key === had)?.focus();
  }
  function show(yes, back = button) {
    if (shown === yes) return;
    shown = yes;
    if (!yes) { list.remove(); draw(); back?.focus(); return; }
    found = {}; known = null; find.value = "";
    hint.textContent = "For this chat and new ones"; hint.classList.remove("wrong");
    root.parentElement.append(list); draw(); find.focus();
    const asked = found;
    chats.providers().catch(() => now.providers.map(id => ({ id, name: id, ready: true }))).then(got => {
      if (!shown || asked !== found) return;
      known = got.filter(p => p.ready || p.id === now.provider); draw();
      for (const { id } of known) look(id, asked);
    });
  }
  function look(provider, asked) {
    chats.models(provider).catch(e => ({ models: [], problem: e.message })).then(got => { asked[provider] = got; if (shown && asked === found) draw(); });
  }
  async function pick(provider, model) {
    const effort = provider === now.provider && model === now.model ? now.effort : "";      // each model has levels of its own
    try { await chats.pick(provider, model, undefined, effort); } catch { hint.textContent = "That was not saved. Try again."; hint.classList.add("wrong"); return; }
    now = { ...now, provider, model, effort };
    show(false, main.box);
  }
  find.oninput = () => { all.scrollTop = 0; draw(); };
  list.addEventListener("keydown", e => {
    const rows = [...all.querySelectorAll("button")], at = rows.indexOf(document.activeElement), to = { ArrowDown: at + 1, ArrowUp: at - 1 }[e.key];
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); show(false); }
    else if (e.key === "Enter" && e.target === find) { e.preventDefault(); if (find.value) rows[0]?.click(); }      // it is in the form, and must not send the message
    else if (to !== undefined) { e.preventDefault(); (to < 0 ? find : rows[Math.min(to, rows.length - 1)])?.focus(); }
  });
  addEventListener("pointerdown", e => { if (shown && !list.contains(e.target) && !button.contains(e.target)) show(false, null); });
  addEventListener("blur", () => { if (shown) show(false, null); });      // the user went to another view
  chats.model(value => {
    if (!now && !value.model) { main.box.value = ""; main.fit(); }      // nobody could write to a model yet. What is there is of another novum, which was at this address before
    now = value;
    if (!button.isConnected) root.append(button);
    draw();
  });
}
