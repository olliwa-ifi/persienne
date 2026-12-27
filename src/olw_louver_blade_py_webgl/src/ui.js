const FIELD_NAMES = [
  "origin_x",
  "origin_y",
  "origin_z",
  "max_height",
  "blade_length",
  "blade_thickness",
  "blade_angle",
  "overlap",
  "stile_depth",
  "rail_height",
];

export function readFormValues(form) {
  const values = {};

  for (const name of FIELD_NAMES) {
    const input = form.elements.namedItem(name);
    values[name] = input.value;
  }

  values.integrate_blades =
    form.elements.namedItem("integrate_blades").checked;

  return values;
}

export function setStatus(message) {
  document.querySelector("#status").textContent = message;
}

export function setError(message) {
  const element = document.querySelector("#error");
  element.textContent = message;
  element.hidden = !message;
}

export function setGenerateEnabled(enabled) {
  document.querySelector("#generate-button").disabled = !enabled;
}

export function addHistoryEntry(message, parameters = null) {
  const history = document.querySelector("#action-history");
  if (!history) return;

  history.querySelector(".history-empty")?.remove();

  const entry = document.createElement("li");
  const time = document.createElement("time");
  const now = new Date();

  time.dateTime = now.toISOString();
  time.textContent = now.toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  const text = document.createElement("span");
  text.textContent = message;
  entry.append(time, text);

  if (parameters) {
    const parameterList = document.createElement("ul");
    parameterList.className = "history-parameters";

    if (parameters.length === 0) {
      const item = document.createElement("li");
      item.textContent = "Aucun paramètre modifié.";
      parameterList.append(item);
    } else {
      for (const parameter of parameters) {
        const item = document.createElement("li");
        item.textContent = `${parameter.label} : ${parameter.value}`;
        parameterList.append(item);
      }
    }

    entry.append(parameterList);
  }

  history.prepend(entry);
}

export function clearResults() {
  const list = document.querySelector("#results-list");
  list.replaceChildren();

  const row = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");

  term.textContent = "État";
  description.textContent = "Remplissez le formulaire et générez l’aperçu.";

  row.append(term, description);
  list.append(row);
}

export function showResults(result) {
  const calc = result.calculations;

  const rows = [
    [
      "Angle utilisé",
      `${toFixed(
        (Math.atan2(calc.sin_a, calc.cos_a) * 180) / Math.PI,
        3
      )}°`,
    ],
    ["Biseau d'une lame", `${toFixed(calc.blade_bevel, 2)} cm`],
    ["Profondeur inclinée", `${toFixed(calc.sloped_depth, 2)} cm`],
    ["Biseau de traverse", `${toFixed(calc.rail_bevel, 2)} cm`],
    ["Espacement vertical", `${toFixed(calc.vertical_spacing, 2)} cm`],
    ["Lames prévues", String(calc.num_blades)],
    ["Lames à générer", String(result.real_blade_count)],
  ];

  const list = document.querySelector("#results-list");
  list.replaceChildren();

  for (const [label, value] of rows) {
    const row = document.createElement("div");
    const term = document.createElement("dt");
    const description = document.createElement("dd");

    term.textContent = label;
    description.textContent = value;

    row.append(term, description);
    list.append(row);
  }
}

function toFixed(value, digits) {
  return Number(value).toFixed(digits);
}
