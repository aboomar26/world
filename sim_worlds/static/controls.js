function createWorldControls(byId, element, apply) {
  const siteSelect = byId("resource-site");
  const resourceForm = byId("resource-form");
  const characterForm = byId("character-form");
  const pace = byId("pace");
  const editedResources = new Set();
  let state, selected, loadedCharacter, dialogueSignature;

  function feedback(id, text, error = false) {
    const node = byId(id);
    node.textContent = text;
    node.classList.toggle("error", error);
  }

  function loadResource() {
    const site = state.sites.find(item => String(item.id) === siteSelect.value);
    for (const key of ["stock", "capacity", "refill"]) {
      const input = resourceForm.elements.namedItem(key);
      if (!editedResources.has(key) && document.activeElement !== input) input.value = site[key];
    }
  }

  function loadCharacter() {
    const person = state.characters.find(item => item.name === selected);
    characterForm.elements.namedItem("prompt").value = person.prompt;
    byId("prompt-help").textContent = state.status === "Mock mode"
      ? "Mock mode uses fixed dialogue. A model reads this prompt in a live session."
      : "OpenRouter uses this prompt for the character's next contest.";
    byId("hormone-fields").hidden = person.baselines === null;
    byId("hormone-inputs").replaceChildren(...Object.entries(person.baselines || {}).map(([key, value]) => {
      const label = element("label", key[0].toUpperCase() + key.slice(1), "form-field");
      const input = element("input");
      Object.assign(input, {name: key, type: "number", min: "0", max: "1", step: "0.01", value, required: true});
      label.append(input);
      return label;
    }));
    loadedCharacter = selected;
    feedback("character-feedback", "");
  }

  function renderDialogue() {
    const latest = state.conversations.at(-1);
    if (!latest) return;
    const visible = latest.lines.filter(line => line.start <= state.tick);
    const signature = `${latest.id}:${visible.length}`;
    if (signature === dialogueSignature) return;
    dialogueSignature = signature;
    byId("dialogue-title").textContent = `Latest conversation · ${latest.resource}`;
    byId("dialogue").replaceChildren(...visible.map(({speaker, line}) => {
      const row = element("p");
      row.append(element("strong", `${speaker} `), line);
      return row;
    }));
  }

  function render(next, name) {
    state = next;
    selected = name;
    const active = state.mode === "topdown";
    for (const id of ["pace-control", "resource-controls", "character-controls", "conversation"]) {
      byId(id).hidden = !active;
    }
    if (!active) return;
    if (!pace.disabled) pace.value = String(state.speed);
    if (!siteSelect.options.length) {
      siteSelect.append(...state.sites.map(site => {
        const label = `${site.label} · ${site.y < state.height / 2 ? "North" : "South"}`;
        const option = element("option", label);
        option.value = site.id;
        return option;
      }));
    }
    loadResource();
    if (selected !== loadedCharacter) loadCharacter();
    renderDialogue();
  }

  siteSelect.addEventListener("change", () => {
    editedResources.clear();
    loadResource();
    feedback("resource-feedback", "");
  });
  resourceForm.addEventListener("input", event => {
    if (event.target.name) editedResources.add(event.target.name);
  });
  resourceForm.addEventListener("submit", async event => {
    event.preventDefault();
    const site = siteSelect.value;
    const values = Object.fromEntries(Array.from(editedResources, key => [key, resourceForm.elements.namedItem(key).valueAsNumber]));
    try {
      await apply({kind: "resource", site: Number(site), ...values});
      if (site === siteSelect.value) {
        editedResources.clear();
        loadResource();
        feedback("resource-feedback", "Resource settings applied.");
      }
    } catch (error) {
      if (site === siteSelect.value) feedback("resource-feedback", error.message, true);
    }
  });

  characterForm.addEventListener("submit", async event => {
    event.preventDefault();
    const name = selected;
    const prompt = characterForm.elements.namedItem("prompt").value;
    const inputs = byId("hormone-inputs").querySelectorAll("input");
    const hormones = inputs.length ? Object.fromEntries(Array.from(inputs, input => [input.name, input.valueAsNumber])) : null;
    try {
      await apply({kind: "character", name, prompt, hormones});
      if (name === selected) {
        loadCharacter();
        feedback("character-feedback", "Character settings applied.");
      }
    } catch (error) {
      if (name === selected) feedback("character-feedback", error.message, true);
    }
  });

  pace.addEventListener("change", async () => {
    pace.disabled = true;
    try {
      await apply({kind: "speed", speed: Number(pace.value)});
    } catch (error) {
      byId("connection").hidden = false;
      byId("connection").textContent = error.message;
    } finally {
      pace.disabled = false;
      pace.value = String(state.speed);
    }
  });

  return {render};
}
