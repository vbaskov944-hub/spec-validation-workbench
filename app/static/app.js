"use strict";

const select = (name) => document.querySelector(name);
const form = select("#upload");
const feedback = select("#feedback");
const results = select("#results");
const filter = select("#filter");
const sort = select("#sort");
const order = select("#order");
const controls = form.querySelectorAll("button");
let report = null;
let descending = false;

function fillTable(target, rows) {
  target.replaceChildren(...rows.map((values) => {
    const row = document.createElement("tr");
    for (const value of values) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    }
    return row;
  }));
}

function drawRecords() {
  if (!report) return;
  const query = filter.value.trim().toLowerCase();
  const shown = report.accepted.filter(({item}) =>
    [item.item_code, item.title, item.uom, item.revision].some((value) => value.toLowerCase().includes(query))
  );
  const field = sort.value;
  shown.sort((a, b) => {
    const first = field === "row" ? a.row : a.item[field];
    const second = field === "row" ? b.row : b.item[field];
    const compared = typeof first === "number" ? first - second : first.localeCompare(second);
    return compared ? compared * (descending ? -1 : 1) : a.row - b.row;
  });
  fillTable(select("#accepted"), shown.map(({row, item}) => [row, item.item_code, item.title, item.quantity, item.uom, item.revision]));
  select("#table-status").textContent = `${shown.length} of ${report.valid} accepted rows`;
}

function showReport(data, filename) {
  report = data;
  select("#filename").textContent = filename;
  for (const name of ["total", "valid", "invalid"]) select(`#${name}`).textContent = data[name];
  select("#issue-status").textContent = `${data.issues.length} issues across ${data.invalid} rejected rows`;
  fillTable(select("#issues"), data.issues.map(({row, field, message}) => [row, field, message]));
  select("#csv").disabled = data.issues.length === 0;
  filter.value = "";
  drawRecords();
  results.hidden = false;
}

async function validateFile(getFile) {
  controls.forEach((element) => { element.disabled = true; });
  feedback.dataset.error = "false";
  feedback.textContent = "Validating…";
  try {
    const file = await getFile();
    const data = new FormData();
    data.append("file", file);
    const response = await fetch("/api/reports", {method: "POST", body: data});
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Select a CSV or JSON document.");
    showReport(result, file.name);
    feedback.textContent = `Validation completed for ${file.name}.`;
  } catch (error) {
    feedback.dataset.error = "true";
    feedback.textContent = `${error.message}${report ? " Previous results remain visible." : ""}`;
  } finally {
    controls.forEach((element) => { element.disabled = false; });
  }
}

function download(content, name, type) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function spreadsheetCell(value) {
  const plain = String(value).replace(/[\r\n]/g, " ");
  const safe = /^[\s]*[=+@-]|^[\t]/.test(plain) ? "'" + plain : plain;
  return '"' + safe.replaceAll('"', '""') + '"';
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const file = select("#file").files[0];
  if (file) void validateFile(() => file);
});
form.querySelectorAll("[data-demo]").forEach((button) => {
  button.addEventListener("click", () => void validateFile(async () => {
    select("#file").value = "";
    const kind = button.dataset.demo;
    const response = await fetch(`/samples/${kind}`);
    if (!response.ok) throw new Error("The sample file is unavailable.");
    return new File([await response.blob()], `demo.${kind}`);
  }));
});
filter.addEventListener("input", drawRecords);
sort.addEventListener("change", drawRecords);
order.addEventListener("click", () => {
  descending = !descending;
  order.textContent = descending ? "Descending" : "Ascending";
  drawRecords();
});
select("#json").addEventListener("click", () => {
  download(JSON.stringify(report, null, 2), "validation-report.json", "application/json");
});
select("#csv").addEventListener("click", () => {
  const lines = report.issues.map(({row, field, code, message}) => [row, field, code, message].map(spreadsheetCell).join(","));
  download(["row,field,code,message", ...lines].join("\r\n") + "\r\n", "validation-issues.csv", "text/csv;charset=utf-8");
});
