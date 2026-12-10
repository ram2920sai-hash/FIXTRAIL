"use strict";
const scan = id => document.getElementById(id);
let photo = '';
let generation = 0;

function clearAssessment() {
  generation++;
  photo = "";
  scan("uploadPreview").removeAttribute("src");
  scan("uploadFigure").hidden = true;
  scan("featureShelf").classList.remove("has-upload");
  scan("uploadLabel").textContent = "Upload product photo";
  scan("report").hidden = true;
}
const rupees = value => new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",maximumFractionDigits:0}).format(value);
const rangeText = pair => pair.map(rupees).join(" – ");
function report(data, source) {
  scan("source").textContent = source;
  scan("fault").textContent = data.title;
  scan("evidence").textContent = data.evidence;
  scan("partName").textContent = data.part;
  scan("process").textContent = data.change;
  scan("steps").replaceChildren(...data.steps.map(text => {
    const step = document.createElement("li");
    step.textContent = text;
    return step;
  }));
  scan("options").replaceChildren(...data.options.map(option => {
    const row = document.createElement("tr");
    for (const value of [option.brand, option.tier, option.estimate ? rangeText(option.estimate) : "Quote needed", option.notes]) {
      const cell = row.insertCell();
      cell.textContent = value;
    }
    return row;
  }));
  scan("priceTable").hidden = data.options.length === 0;
  scan("breakdown").textContent = data.labour ? "Estimated labour: " + rangeText(data.labour) : "Ask the shop for a labour quote.";
  scan("report").hidden = false;
  scan("report").scrollIntoView({block: "start"});
}
scan("damage").onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  event.target.value = "";
  const current = ++generation;
  photo = "";
  scan("report").hidden = true;
  scan("feedback").textContent = "Preparing photo…";
  try {
    const url = await readImage(file);
    if (current!==generation) return;
    photo = url;
    const preview = scan("uploadPreview");
    preview.src = url;
    scan("uploadFigure").hidden = false;
    scan("featureShelf").classList.add("has-upload");
    scan("uploadLabel").textContent = "Change product photo";
    await analyze();
  } catch (error) {
    if (current===generation) scan("feedback").textContent = error.message;
  }
};
async function requestAssessment(image) {
  let response;
  try {
    response = await fetch("/api/assessment", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({image: image.split(",")[1]}),
      signal: AbortSignal.timeout(90000)
    });
  } catch (error) {
    if (error.name === "TimeoutError") {
      throw new Error("Photo analysis timed out. Upload the photo again to retry.");
    }
    throw new Error("Could not reach the FixTrail server. Start it and upload the photo again.");
  }
  if (response.status === 401) {
    setAccount(null);
    openAccount();
    throw new Error("Sign in, then select your photo again.");
  }
  if (response.status === 503) {
    throw new Error("Live analysis needs Gemini configured on the server.");
  }
  if ([404, 501].includes(response.status)) {
    throw new Error("The FixTrail analysis server is not running. Start FixTrail with serve.py.");
  }
  if (response.status === 502) {
    throw new Error("Gemini could not process the request. Check the server's API access or try again.");
  }
  if (!response.ok) throw new Error("Photo assessment could not be completed. Please retry.");
  const result = await response.json();
  return (result.candidates?.[0]?.content?.parts || [])
    .filter(part => !part.thought && typeof part.text === "string")
    .map(part => part.text).join("");
}
function validRange(range) {
  return Array.isArray(range) && range.length===2 && range.every(n=>Number.isSafeInteger(n) && n>=0 && n<100000000) && range[1]>=range[0];
}
const outcomes = {
  undamaged: "Damage not found in this photo. Upload a close-up if the issue is hard to see.",
  human: "Human photo detected. Please upload a product photo.",
  unclear: "Photo unclear. Upload a sharper, well-lit photo of the product and damaged area.",
  unsupported: "Please upload a photo of a repairable consumer product or piece of furniture."
};
function showOutcome(status) {
  scan("report").hidden = true;
  scan("feedback").textContent = outcomes[status];
}
function nonempty(value) {
  return typeof value === "string" && value.trim().length > 0;
}
function validReport(data) {
  return ["title", "evidence", "part", "change"].every(field => nonempty(data[field]))
    && Array.isArray(data.steps) && data.steps.length >= 3 && data.steps.length <= 6 && data.steps.every(nonempty)
    && (data.labour === null || validRange(data.labour))
    && Array.isArray(data.options) && data.options.length <= 6 && data.options.every(option =>
      option && ["brand", "tier", "notes"].every(field => nonempty(option[field]))
      && (option.estimate === null || validRange(option.estimate)));
}

async function analyze() {
  const current = ++generation;
  const image = photo;
  scan("report").hidden = true;
  scan("feedback").textContent = "Checking the photo with Gemini…";
  try {
    const reply = await requestAssessment(image);
    if (generation !== current) return;
    const data = JSON.parse(reply);
    if (Object.hasOwn(outcomes, data?.status)) {
      showOutcome(data.status);
    } else if (data?.status === "damaged" && validReport(data)) {
      report(data,"GEMINI · PHOTO ASSESSMENT");
      scan("feedback").textContent = "Repair assessment ready.";
    } else {
      throw new Error("The assessment was incomplete. Try again or upload a clearer image.");
    }
  } catch (error) {
    if (generation === current) scan("feedback").textContent = error instanceof SyntaxError ? "Could not read the estimate. Please retry." : error.message;
  }
}

const backgroundVideo = scan("heroVideo");
const videoToggle = scan("videoToggle");

function showVideoControl() {
  videoToggle.hidden = false;
  videoToggle.textContent = backgroundVideo.paused ? "Play background" : "Pause background";
}
backgroundVideo.addEventListener("playing", showVideoControl);
backgroundVideo.addEventListener("pause", showVideoControl);
backgroundVideo.addEventListener("error", () => {
  backgroundVideo.hidden = true;
  videoToggle.hidden = true;
});
videoToggle.addEventListener("click", () => {
  if (backgroundVideo.paused) backgroundVideo.play().catch(() => {});
  else backgroundVideo.pause();
});
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  backgroundVideo.src = backgroundVideo.dataset.source;
  backgroundVideo.play().catch(() => {});
}
