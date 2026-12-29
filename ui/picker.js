const roots = new WeakMap();
const TICK = `<svg viewBox="0 0 16 16" fill="none" stroke="#fff" stroke-width="2.6"
  stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5 6.5 12 13 4.5"/></svg>`;

export default function ({ data, parentElement, setStateValue }) {
  let picker = roots.get(parentElement);
  if (!picker) {
    picker = build(parentElement, new Set(data.dropped));
    roots.set(parentElement, picker);
  }
  picker.update(data.cards, setStateValue);
  return () => roots.delete(parentElement);
}

function element(tag, className, ...children) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.append(...children);
  return node;
}

/** The text with the word found marked. Always text, never markup: it comes from YouTube. */
function marked([before, hit, after]) {
  return hit ? [before, element("mark", "", hit), after] : [before];
}

function build(parent, dropped) {
  const keepAll = element("button", "", "Keep all");
  const dropAll = element("button", "", "Leave all out");
  keepAll.type = dropAll.type = "button";
  const list = element("ul");
  parent.append(element("div", "all", keepAll, dropAll), list);

  let cards = [];
  let send = () => {};
  let shown = "";

  // The browser holds the choice, so that quick clicks never wait for Python
  function changed() {
    keepAll.disabled = cards.every((card) => !dropped.has(card.id));
    dropAll.disabled = cards.every((card) => dropped.has(card.id));
  }
  function setAll(keep) {
    for (const card of cards) keep ? dropped.delete(card.id) : dropped.add(card.id);
    for (const input of list.querySelectorAll("input")) input.checked = keep;
    changed();
    send("dropped", [...dropped]);
  }
  keepAll.onclick = () => setAll(true);
  dropAll.onclick = () => setAll(false);

  function draw(card) {
    const input = element("input");
    input.type = "checkbox";
    input.checked = !dropped.has(card.id);
    input.onchange = () => {
      input.checked ? dropped.delete(card.id) : dropped.add(card.id);
      changed();
      send("dropped", [...dropped]);
    };
    const tick = element("span", "tick");
    tick.innerHTML = TICK;
    const image = element("span", "image");
    if (card.image) {
      const img = element("img");
      img.loading = "lazy";
      img.alt = "";
      img.onerror = () => img.replaceWith(landscape(card.id));
      img.src = card.image;
      image.append(img);
    } else {
      image.append(landscape(card.id));
    }
    image.append(tick, element("span", "length", card.length));

    const facts = element("p", "facts", card.tag ? `${card.date}, tagged “${card.tag}”` : card.date);
    if (card.url) {
      const link = element("a", "", "Watch");
      link.href = card.url;
      link.target = "_blank";
      link.rel = "noopener";
      facts.append(". ", link);
    }
    const more = element("div", "more", facts);
    if (card.excerpt) more.prepend(element("p", "", ...marked(card.excerpt)));
    return element(
      "li",
      "",
      element("label", "", input, image, element("span", "title", ...marked(card.title))),
      more,
    );
  }

  return {
    update(next, setStateValue) {
      cards = next;
      send = setStateValue;
      const text = JSON.stringify(cards);
      if (text !== shown) {
        shown = text;
        list.replaceChildren(...cards.map(draw));
      }
      changed();
    },
  };
}

/** A small landscape in place of the thumbnail, always the same for the same video. */
function landscape(id) {
  let seed = 7;
  for (const char of id) seed = Math.imul(seed ^ char.charCodeAt(0), 2654435761) >>> 0;
  const next = (from, to) => {
    seed = (Math.imul(seed ^ (seed >>> 15), 2246822519) + 1013904223) >>> 0;
    return from + (seed / 2 ** 32) * (to - from);
  };
  const skies = [
    ["#f7b8a0", "#fbe3c0", "#a8434a", "#5e2238"],
    ["#8fc4dc", "#e4f1ee", "#3f7f8c", "#1f4a5c"],
    ["#f3c969", "#fbeec4", "#c26a3a", "#6f3427"],
    ["#4a4f86", "#d58fa0", "#383463", "#1d1b3c"],
    ["#b9d7c0", "#f4f1d8", "#5d8a63", "#2b5143"],
  ];
  const [top, low, far, near] = skies[Math.floor(next(0, skies.length))];
  const hill = (y, rise) => {
    const points = [0, 80, 160, 240, 320].map((x) => [x, y - next(0, rise)]);
    let path = `M0 180V${points[0][1]}`;
    for (let i = 1; i < points.length; i++) {
      const middle = points[i][0] - 40;
      path += `C${middle} ${points[i - 1][1]} ${middle} ${points[i][1]} ${points[i][0]} ${points[i][1]}`;
    }
    return `${path}V180Z`;
  };
  const holder = document.createElement("div");
  holder.innerHTML = `<svg viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <defs><linearGradient id="s" x2="0" y2="1"><stop stop-color="${top}"/><stop offset=".8" stop-color="${low}"/></linearGradient></defs>
    <rect width="320" height="180" fill="url(#s)"/>
    <circle cx="${next(110, 280)}" cy="${next(40, 90)}" r="${next(14, 30)}" fill="#fff" opacity=".85"/>
    <path d="${hill(130, 60)}" fill="${far}"/><path d="${hill(160, 40)}" fill="${near}"/></svg>`;
  const svg = holder.firstElementChild;
  // Ids are shared by the whole page, so each sky needs its own
  svg.querySelector("linearGradient").id = `sky-${id}`;
  svg.querySelector("rect").setAttribute("fill", `url(#sky-${id})`);
  return svg;
}
