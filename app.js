"use strict";

const modelNames = { baseline: "Shortcut baseline", balanced: "Balanced model" };
const modelDescriptions = {
  baseline: "Trained with a strong link between object class and background color.",
  balanced: "Trained with both backgrounds represented evenly for each object class.",
};
const objectNames = { bottle: "Bottle", can: "Can" };
const backgroundNames = { blue: "Blue", sand: "Sand" };
const modelKeys = Object.keys(modelNames);
const imageKeys = ["original", "swapped"];
const metricKeys = ["original_accuracy", "swapped_accuracy", "flip_rate"];
const percent = new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: 1 });
const score = new Intl.NumberFormat(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat();

const caseSelect = document.querySelector("#case-select");
const modelControl = document.querySelector(".model");
const exportButton = document.querySelector("#export-button");
const exportStatus = document.querySelector("#export-status");
const loadStatus = document.querySelector("#load-status");

function isRate(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1;
}

function isImage(image) {
  return Object.hasOwn(backgroundNames, image?.background)
    && typeof image.image === "string"
    && /^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(image.image);
}

function isPrediction(prediction) {
  return Object.hasOwn(objectNames, prediction?.label) && isRate(prediction.confidence);
}

function isExperiment(data) {
  return data?.schema_version === 1
    && Number.isInteger(data.seed)
    && Number.isInteger(data.size?.train) && data.size.train > 0
    && Array.isArray(data.pairs) && data.size.test_pairs === data.pairs.length
    && modelKeys.every((key) => metricKeys.every((metric) => isRate(data.models?.[key]?.[metric])))
    && data.pairs.every((pair) => typeof pair?.id === "string" && /^object-\d+$/.test(pair.id)
      && Object.hasOwn(objectNames, pair.label)
      && imageKeys.every((side) => isImage(pair[side]))
      && pair.original.background !== pair.swapped.background
      && modelKeys.every((key) => imageKeys.every((side) => isPrediction(pair.predictions?.[key]?.[side]))))
    && new Set(data.pairs.map((pair) => pair.id)).size === data.pairs.length;
}

function setText(selector, value) {
  document.querySelector(selector).textContent = value;
}

function renderCard(side, image, prediction, label) {
  const card = document.querySelector(`#${side}-card`);
  const photo = card.querySelector("img");
  const accuracy = card.querySelector(".accuracy");
  const correct = prediction.label === label;

  card.dataset.background = image.background;
  photo.src = image.image;
  photo.alt = `Synthetic ${label} against a ${image.background} background`;
  card.querySelector(".background-label").textContent = `${backgroundNames[image.background]} background`;
  card.querySelector(".predicted-label").textContent = objectNames[prediction.label];
  card.querySelector(".predicted-score").textContent = score.format(prediction.confidence);
  accuracy.textContent = correct ? "Correct" : "Incorrect";
  accuracy.dataset.correct = correct;
}

function didFlip(predictions) {
  return predictions.original.label !== predictions.swapped.label;
}

function renderPair(pair, model) {
  const predictions = pair.predictions[model];
  const flipped = didFlip(predictions);
  const flipStatus = document.querySelector("#flip-status");

  setText("#expected-label", objectNames[pair.label]);
  flipStatus.textContent = flipped ? "Prediction flips" : "Prediction holds";
  flipStatus.dataset.flipped = flipped;
  for (const side of imageKeys) {
    renderCard(side, pair[side], predictions[side], pair.label);
  }
}

function renderMetrics(models, selectedModel) {
  const rows = modelKeys.map((key) => {
    const row = document.createElement("tr");
    const heading = document.createElement("th");
    row.dataset.selected = key === selectedModel;
    heading.scope = "row";
    heading.textContent = modelNames[key];
    row.append(heading);
    if (key === selectedModel) {
      const selected = document.createElement("span");
      selected.className = "sr-only";
      selected.textContent = " (selected model)";
      heading.append(selected);
    }
    for (const metric of metricKeys) {
      const cell = document.createElement("td");
      cell.textContent = percent.format(models[key][metric]);
      row.append(cell);
    }
    return row;
  });
  document.querySelector("#metric-rows").replaceChildren(...rows);
}

function quoteCsv(value) {
  return `"${String(value).replaceAll('"', '""')}"`;
}

function exportIssues(pairs, model) {
  const header = "case_id,expected,original_prediction,swapped_prediction,original_score,swapped_score,flipped,model";
  const issues = [];
  for (const { id, label, predictions } of pairs) {
    const { original, swapped } = predictions[model];
    const flipped = didFlip(predictions[model]);
    if (!flipped && original.label === label && swapped.label === label) continue;

    issues.push([id, label, original.label, swapped.label, original.confidence, swapped.confidence, flipped, model]
      .map(quoteCsv).join(","));
  }

  if (issues.length === 0) {
    exportStatus.textContent = `${modelNames[model]} has no matching cases to export.`;
    return;
  }

  const csv = new Blob([[header, ...issues].join("\n") + "\n"], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(csv);
  const download = document.createElement("a");
  download.href = url;
  download.download = `shortcut-check-${model}-issues.csv`;
  download.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  const cases = issues.length === 1 ? "case" : "cases";
  exportStatus.textContent = `Exported ${integer.format(issues.length)} ${cases} for ${modelNames[model]}.`;
}

function renderExperiment(data) {
  let model = "baseline";
  setText("#training-count", integer.format(data.size.train));
  setText("#test-count", integer.format(data.size.test_pairs));

  const options = data.pairs.map((pair, index) => new Option(`${pair.id} · ${objectNames[pair.label]}`, index));
  caseSelect.replaceChildren(...options);
  const firstFlip = data.pairs.findIndex(({ label, predictions }) =>
    predictions.baseline.original.label === label && didFlip(predictions.baseline));
  caseSelect.selectedIndex = Math.max(firstFlip, 0);

  const showCase = () => renderPair(data.pairs[caseSelect.selectedIndex], model);
  const showModel = () => {
    setText("#model-description", modelDescriptions[model]);
    renderMetrics(data.models, model);
    showCase();
  };

  caseSelect.addEventListener("change", showCase);
  modelControl.addEventListener("change", (event) => {
    model = event.target.value;
    exportStatus.textContent = "";
    showModel();
  });
  exportButton.addEventListener("click", () => exportIssues(data.pairs, model));

  modelControl.querySelector('[value="baseline"]').checked = true;
  showModel();
  loadStatus.hidden = true;
  document.querySelector("#dataset").hidden = false;
  document.querySelector("#experiment").hidden = false;
}

async function loadExperiment() {
  let data;
  try {
    const response = await fetch("data/experiment.json");
    if (!response.ok) throw new Error("Experiment data unavailable");
    data = await response.json();
  } catch {
    loadStatus.textContent = location.protocol === "file:"
      ? "Open Shortcut Check through a local HTTP server to load the experiment."
      : "The experiment data could not load. Refresh the page to try again.";
    return;
  }

  if (!isExperiment(data)) {
    loadStatus.textContent = "The experiment data is missing required fields or contains invalid values.";
    return;
  }
  if (data.pairs.length === 0) {
    loadStatus.textContent = "This experiment has no held-out image pairs to compare.";
    return;
  }
  renderExperiment(data);
}

loadExperiment();
