const timers = new WeakMap();

export default function ({ data, parentElement }) {
  const box = document.createElement("div");
  // Read out by screen readers when a button changes to "Copied"
  box.className = "take";
  box.setAttribute("aria-live", "polite");
  data.groups.forEach((links, n) => {
    const count = links.split("\n").length;
    const what = `${count} ${count === 1 ? "link" : "links"}`;
    const text = data.groups.length === 1 ? `Copy ${what}` : `Notebook ${n + 1}: copy ${what}`;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.onclick = async () => {
      const done = await copy(links);
      button.textContent = done ? `Copied ${what}` : "The browser refused. The links are in More options";
      button.classList.toggle("done", done);
      clearTimeout(timers.get(button));
      timers.set(
        button,
        setTimeout(() => {
          button.textContent = text;
          button.classList.remove("done");
        }, 2500),
      );
    };
    box.append(button);
  });
  if (data.csv) {
    const save = document.createElement("button");
    save.type = "button";
    save.className = "save";
    save.textContent = "Download as CSV";
    save.onclick = () => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([data.csv], { type: "text/csv" }));
      link.download = "tubesift.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    box.append(save);
  }
  parentElement.querySelector(".take")?.remove();
  parentElement.append(box);
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}
