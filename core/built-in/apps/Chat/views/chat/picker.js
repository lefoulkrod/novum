import { markdown } from "./markdown.js";
import { menu } from "./menu.js";
import { el, first, press } from "./parts.js";

// Which model answers in the open chat, also in its side questions. It gives back a function that is told what answers now. Only providers that are connected are there. Each provider lists its own models, so one that cannot does not hold up the others.
export function picker(root, main) {
  const find = Object.assign(el("input"), { type: "search", placeholder: "Find a model", ariaLabel: "Find a model" });
  const { all, under, name, row, show, shown } = menu(root, main, { above: find, draw, opened });
  let now = null, known = null, found = {};      // known: the providers that are connected, and found: the models of each. Both are nothing while it is still looking
  under.append(press("quiet", "", "Model providers", () => { show(false, null); novum.show("Providers/main"); }));
  const note = text => { const d = markdown(text); d.classList.add("none"); return d; };

  function draw() {
    name(now.model || "Pick a model", now.model ? `${now.model} answers. Pick another one` : "Pick a model");
    if (!shown()) return;
    const words = find.value.toLowerCase().split(/\s+/), place = all.scrollTop, had = all.contains(document.activeElement) && document.activeElement.dataset.key;
    if (!known) { const wait = el("div", "tool", "Looking for your models"); wait.append(el("i", "spin")); all.replaceChildren(wait); return; }
    all.replaceChildren(...known.flatMap(({ id: provider, name: title }) => {
      const got = found[provider], listed = got?.models ?? [], missing = provider === now.provider && now.model && !listed.includes(now.model), head = el("div", "tool", title);
      const models = [...(missing ? [now.model] : []), ...listed].filter(m => words.every(w => `${title} ${m}`.toLowerCase().includes(w)));
      if (!got) head.append(el("i", "spin"));
      const rows = models.map(model => {
        const b = row(model, provider === now.provider && model === now.model, () => pick(provider, model));
        b.dataset.key = `${provider} ${model}`; b.title = model;
        return b;
      });
      const why = got && (got.problem || !got.models.length && "It has no models.");
      return find.value && !rows.length ? [] : [head, ...rows, why ? note(first(why)) : ""];
    }));
    if (!all.childElementCount) all.append(el("p", "none", known.length ? "No model has that name." : "No provider is connected."));
    all.scrollTop = place;
    if (had) [...all.querySelectorAll("button")].find(b => b.dataset.key === had)?.focus();
  }
  function opened() {
    const asked = found = {};
    known = null; find.value = "";
    draw(); find.focus();
    chats.providers().catch(() => ({ providers: now.provider ? [{ id: now.provider, name: now.provider, ready: true }] : [] })).then(({ providers }) => {
      if (!shown() || asked !== found) return;
      known = providers.filter(p => p.ready || p.id === now.provider); draw();
      for (const { id } of known) look(id, asked);
    });
  }
  function look(provider, asked) {
    chats.models(provider).catch(e => ({ models: [], problem: e.message })).then(got => { asked[provider] = got; if (shown() && asked === found) draw(); });
  }
  async function pick(provider, model) {
    const effort = provider === now.provider && model === now.model ? now.effort : "";      // each model has levels of its own
    await chats.pick(provider, model, undefined, effort);
    now = { ...now, provider, model, effort };
  }
  find.oninput = () => { all.scrollTop = 0; draw(); };
  find.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); if (find.value) all.querySelector("button")?.click(); } };      // it is in the form, and must not send the message
  return value => {
    if (!now && !value.model) { main.box.value = ""; main.fit(); chats.open(""); }      // nobody could write to a model yet. What is there is of another novum, which was at this address before
    if (!value.model && (!now || now.model)) novum.show("Providers/main", { fill: true });       // nothing else works without one
    now = value;
    draw();
  };
}
