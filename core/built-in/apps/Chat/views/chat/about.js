import { el, icon } from "./parts.js";

// What the model of the open chat can do, beside its name. Its provider says that, and what it does not know is left out.
// use(now, can) is called with each change: what answers, and what that can do. It gives back a function that is told what answers now, and one that asks again if it is not known
// yet how much the model reads.
const NOTHING = { limit: 0, sees: null, efforts: [] };
const short = n => n >= 1e6 ? `${+(n / 1e6).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}K` : String(n);

export function about(root, use) {
  let now = {}, of = "", can = NOTHING;        // of: the model that can do this

  function draw() {
    const eye = el("span"), size = el("span", "", short(can.limit));
    eye.innerHTML = icon(can.sees ? "eye" : "no-eye"); eye.role = "img";
    eye.title = eye.ariaLabel = can.sees ? "Sees pictures" : "Does not see pictures";
    size.title = `Reads up to ${can.limit.toLocaleString()} tokens at once`;
    root.replaceChildren(...can.sees === null ? [] : [eye], ...can.limit ? [size] : []);
    use(now, can);
  }
  async function ask() {
    const mine = of;
    if (!now.model || can.limit) return;
    const got = await chats.about(now.provider, now.model).catch(() => NOTHING);
    if (mine === of) { can = got; draw(); }        // or another one was picked meanwhile
  }
  const show = value => {
    const model = JSON.stringify([value.provider, value.model]), other = model !== of;
    now = value;
    if (other) { of = model; can = NOTHING; }
    draw();
    if (other) ask();
  };
  return [show, ask];
}
