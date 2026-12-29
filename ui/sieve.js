const SVG = "http://www.w3.org/2000/svg";
const ROW = 0.866; // The rows of a perforated plate are half a hole apart
const roots = new WeakMap();

const LABEL = { kept: "Kept", dropped: "Left out by you", out: "Not a match" };

export default function ({ data, parentElement }) {
  let sieve = roots.get(parentElement);
  if (!sieve) {
    sieve = build(parentElement);
    roots.set(parentElement, sieve);
  }
  sieve.update(data);
  return () => {
    sieve.stop();
    roots.delete(parentElement);
  };
}

function build(parent) {
  const box = document.createElement("div");
  box.className = "sieve";
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("role", "img");
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  box.append(svg, tip);
  parent.append(box);

  let data = { titles: [], states: [] };
  let circles = [];
  let width = 0;

  function draw() {
    width = box.clientWidth;
    const count = data.states.length;
    if (!width || !count) return;
    const height = width < 600 ? 190 : 150;
    const pitch = Math.min(34, Math.max(9, Math.sqrt((width * height) / (count * ROW))));
    // The odd rows are shifted by half a hole, so that they fit one less
    const wide = Math.max(2, Math.floor(width / pitch));
    const step = width / wide;
    const pair = wide * 2 - 1;

    while (circles.length < count) {
      const circle = document.createElementNS(SVG, "circle");
      circle.dataset.n = circles.length;
      circles.push(svg.appendChild(circle));
    }
    while (circles.length > count) circles.pop().remove();

    let bottom = 0;
    circles.forEach((circle, n) => {
      const odd = n % pair >= wide;
      const row = Math.floor(n / pair) * 2 + (odd ? 1 : 0);
      const column = odd ? (n % pair) - wide + 0.5 : n % pair;
      const state = data.states[n];
      bottom = step * (row * ROW + 1);
      circle.setAttribute("cx", (step * (column + 0.5)).toFixed(1));
      circle.setAttribute("cy", (step * (row * ROW + 0.5)).toFixed(1));
      circle.setAttribute("class", state);
      circle.style.r = `${(step * (state === "kept" ? 0.42 : 0.27)).toFixed(1)}px`;
    });
    svg.setAttribute("height", bottom);
    const kept = data.states.filter((state) => state === "kept").length;
    svg.setAttribute("aria-label", `${kept} of ${count} videos are kept`);
  }

  function leave() {
    tip.hidden = true;
    svg.querySelector(".over")?.classList.remove("over");
  }

  svg.addEventListener("pointerover", (event) => {
    leave();
    const n = event.target.dataset?.n;
    if (n === undefined || !data.titles[n]) return;
    event.target.classList.add("over");
    tip.textContent = `${data.titles[n]} · ${LABEL[data.states[n]]}`;
    tip.hidden = false;
    const x = Number(event.target.getAttribute("cx"));
    const half = tip.offsetWidth / 2;
    tip.style.left = `${Math.min(width - half, Math.max(half, x))}px`;
    tip.style.top = `${event.target.getAttribute("cy")}px`;
  });
  svg.addEventListener("pointerleave", leave);

  const observer = new ResizeObserver(() => box.clientWidth !== width && draw());
  observer.observe(box);
  return {
    update(next) {
      data = next;
      leave();
      draw();
    },
    stop: () => observer.disconnect(),
  };
}
