const byId = id => document.getElementById(id);
const canvas = byId("map");
const ctx = canvas.getContext("2d");
const pause = byId("pause");
const roster = byId("characters");
const siteColors = {gold: "#c18332", food: "#4d7647", wood: "#92624d"};
let state, selected, lastDetails, lastEvents;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function circle(x, y, radius, fill, stroke) {
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, 2 * Math.PI);
  ctx.fillStyle = fill;
  ctx.fill();
  if (stroke) {
    ctx.lineWidth = 2;
    ctx.strokeStyle = stroke;
    ctx.stroke();
  }
}

function label(text, x, y, size = 13, color = "#243923") {
  ctx.fillStyle = color;
  ctx.font = `600 ${size}px system-ui`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, y);
}

function drawMap() {
  const scale = Math.min(window.devicePixelRatio || 1, 2);
  const width = state.width * scale;
  const height = state.height * scale;
  if (canvas.width !== Math.round(width) || canvas.height !== Math.round(height)) {
    canvas.width = Math.round(width);
    canvas.height = Math.round(height);
  }
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.fillStyle = "#dce6c9";
  ctx.fillRect(0, 0, state.width, state.height);
  for (let y = 18; y < state.height; y += 22) {
    for (let x = 16; x < state.width; x += 27) circle(x + (y % 5), y, 1, "#c4d6ae");
  }

  const trails = state.mode === "topdown"
    ? Object.keys(siteColors).map(kind => state.sites.filter(site => site.kind === kind))
    : [[...state.sites, state.sites[0]]];
  for (const [start, ...sites] of trails) {
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    for (const site of sites) ctx.lineTo(site.x, site.y);
    ctx.lineCap = "round";
    ctx.lineWidth = 16;
    ctx.strokeStyle = "#cbbd9a";
    ctx.stroke();
  }

  for (const site of state.sites) {
    const color = siteColors[site.kind] || "#617550";
    circle(site.x, site.y, 27, "#e9eddb", site.contested ? "#b6523b" : color);
    if (site.stock !== undefined) {
      const marks = Math.ceil(10 * site.stock / site.capacity);
      for (let i = 0; i < marks; i++) {
        circle(site.x - 16 + (i % 5) * 8, site.y - 4 + Math.floor(i / 5) * 9, 2.9, color);
      }
      label(`${site.label} · ${site.stock}`, site.x, site.y + 38);
    } else {
      label(site.label, site.x, site.y, 12);
    }
  }

  for (const person of state.characters) {
    circle(person.x, person.y + 2, 15, "#23392355");
    if (person.name === selected) circle(person.x, person.y, 17, "#f8faef", "#243923");
    circle(person.x, person.y, 12, person.color, "#f8faef");
    label(person.name[0], person.x, person.y, 12, "#151d15");
    const caption = person.busy ? `${person.name} …` : person.name;
    label(caption, person.x, Math.max(12, person.y - 25));
  }
}

function renderCharacters() {
  const names = state.characters.map(person => person.name);
  if (!names.includes(selected)) selected = names[0];
  if (roster.children.length !== names.length || names.some((name, i) => roster.children[i].dataset.name !== name)) {
    roster.replaceChildren(...state.characters.map(person => {
      const button = element("button", undefined, "character");
      button.type = "button";
      button.dataset.name = person.name;
      const swatch = element("span", undefined, "swatch");
      swatch.style.backgroundColor = person.color;
      button.append(swatch, person.name);
      button.addEventListener("click", () => select(person.name));
      return button;
    }));
  }
  for (const button of roster.children) button.setAttribute("aria-pressed", button.dataset.name === selected);
  const {name, details, equipment, meters, trust, speech} = state.characters.find(person => person.name === selected);
  const signature = JSON.stringify([name, details, equipment, meters, trust, speech]);
  if (signature === lastDetails) return;
  lastDetails = signature;
  const panel = byId("details");
  panel.replaceChildren(element("h3", name));
  for (const [key, value] of Object.entries(details)) {
    const row = element("p");
    row.append(element("strong", `${key}: `), String(value));
    panel.append(row);
  }
  if (speech) panel.append(element("p", speech));
  if (equipment) {
    const inventory = element("div", undefined, "inventory");
    inventory.append(...Object.entries(equipment).map(([key, value]) => element("span", `${key} ${value}`)));
    panel.append(inventory);
  }
  const bars = element("div", undefined, "meters");
  for (const [key, value] of Object.entries(meters)) {
    const row = element("label", undefined, "meter");
    const bar = element("meter");
    bar.max = 1;
    bar.value = value;
    row.append(element("span", key), bar, element("output", value.toFixed(2)));
    bars.append(row);
  }
  panel.append(bars);
  const relationships = Object.entries(trust).map(([other, value]) => `${other} ${value.toFixed(1)}`);
  if (relationships.length) panel.append(element("p", `Trust · ${relationships.join(" / ")}`));
}

function select(name) {
  selected = name;
  renderCharacters();
  worldControls.render(state, selected);
  drawMap();
}

function render() {
  document.title = state.title;
  byId("title").textContent = state.title;
  byId("mode").textContent = state.status;
  byId("clock").textContent = `Tick ${state.tick}`;
  byId("hormone-mode").textContent = state.hormones;
  pause.textContent = state.paused ? "Resume" : "Pause";
  pause.disabled = Boolean(state.error);
  byId("connection").hidden = !state.error;
  byId("connection").textContent = state.error || "";
  renderCharacters();
  worldControls.render(state, selected);
  drawMap();
  const signature = JSON.stringify(state.events);
  if (signature !== lastEvents) {
    lastEvents = signature;
    const lines = state.events.length ? [...state.events].reverse() : ["Waiting for the first encounter."];
    byId("events").replaceChildren(...lines.map(line => element("li", line)));
  }
}

function offline() {
  byId("connection").hidden = false;
  byId("connection").textContent = "Waiting for the local simulation server to respond.";
  pause.disabled = true;
}

async function refresh() {
  try {
    const response = await fetch("/api/state", {cache: "no-store"});
    if (!response.ok) throw new Error("State unavailable");
    state = await response.json();
    render();
  } catch {
    offline();
  }
  setTimeout(refresh, 130);
}

async function togglePause() {
  if (!state || pause.disabled) return;
  pause.disabled = true;
  try {
    const response = await fetch("/api/pause", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({paused: !state.paused}),
    });
    if (!response.ok) throw new Error("Pause unavailable");
    const result = await response.json();
    state.paused = result.paused;
    render();
  } catch {
    offline();
  }
}

pause.addEventListener("click", togglePause);

async function applySettings(settings) {
  const response = await fetch("/api/settings", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(settings),
  });
  const next = await response.json();
  if (!response.ok) throw new Error(next.error || "Could not apply settings.");
  state = next;
  render();
}

const worldControls = createWorldControls(byId, element, applySettings);
document.addEventListener("keydown", event => {
  if (event.code === "Space" && !event.repeat && !event.target.closest("button, input, textarea, select, [contenteditable]")) {
    event.preventDefault();
    togglePause();
  }
});
canvas.addEventListener("click", event => {
  if (!state) return;
  const bounds = canvas.getBoundingClientRect();
  const x = (event.clientX - bounds.left) * state.width / bounds.width;
  const y = (event.clientY - bounds.top) * state.height / bounds.height;
  let closest, distance = 22;
  for (const person of state.characters) {
    const current = Math.hypot(person.x - x, person.y - y);
    if (current < distance) {
      closest = person.name;
      distance = current;
    }
  }
  if (closest) select(closest);
});

refresh();
