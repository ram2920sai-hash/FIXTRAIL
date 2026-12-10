"use strict";

const byId = (id) => document.getElementById(id);
const legacyStorageKey = "fixtrail-repairs-v1";
let storageKey = legacyStorageKey;
const stages = ["Checked in", "Inspection", "In progress", "Ready for pickup", "Picked up"];
const sample = {
  id: "FT-DEMO", title: "Walnut dining chair", sample: true, photos: {},
  entries: [
    {stage: "Ready for pickup", date: "2026-11-27T12:00:00", note: "Seat has been reupholstered and the frame refinished. Final stability and finish checks passed."},
    {stage: "In progress", date: "2026-11-25T12:00:00", note: "Sanded the scratched backrest and resealed the walnut. Replaced the worn seat covering.", parts: "Moss-green upholstery"},
    {stage: "Inspection", date: "2026-11-23T12:00:00", note: "Frame is sound. Scratches are surface-level, and the seat fabric is frayed."},
    {stage: "Checked in", date: "2026-11-22T12:00:00", note: "Chair arrived with a scratched backrest and a worn seat."}
  ]
};

function notify(message) {
  byId("message").textContent = message;
  byId("message").hidden = !message;
}

function validPhoto(value) {
  return typeof value === "string" && value.length <= 330000 && /^data:image\/jpeg;base64,[A-Za-z0-9+/]+={0,2}$/.test(value);
}

function supportedRepair(repair) {
  return repair && typeof repair.id === "string" && typeof repair.title === "string"
    && Array.isArray(repair.entries) && repair.entries.length > 0
    && repair.entries.every((entry) => entry && stages.includes(entry.stage)
      && typeof entry.note === "string" && Number.isFinite(Date.parse(entry.date)))
    && repair.photos && Object.values(repair.photos).every(validPhoto);
}

function loadRepairs() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return Array.isArray(saved) ? saved.filter(supportedRepair) : [];
  } catch {
    notify("Saved repairs could not be loaded in this browser.");
    return [];
  }
}

function packSnapshot(repair) {
  const bytes = new TextEncoder().encode(JSON.stringify(repair));
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function readSnapshot(hash) {
  const encoded = hash.slice("#repair=".length);
  if (!encoded || encoded.length > 1050000) throw new Error("Invalid repair link");
  const binary = atob(encoded.replace(/-/g, "+").replace(/_/g, "/"));
  const repair = JSON.parse(new TextDecoder().decode(Uint8Array.from(binary, c => c.charCodeAt(0))));
  if (!supportedRepair(repair)) throw new Error("Invalid repair data");
  return repair;
}

let repairs = loadRepairs();
let selectedId = sample.id;
let snapshot = null;

function setRepairAccount(userId) {
  storageKey = userId ? legacyStorageKey + "." + userId : legacyStorageKey;
  repairs = loadRepairs();
  selectedId = sample.id;
  render();
}
function currentRepair() {
  return snapshot || repairs.find((repair) => repair.id === selectedId) || sample;
}

function saveRepair(repair) {
  const next = repairs.some((item) => item.id === repair.id)
    ? repairs.map((item) => item.id === repair.id ? repair : item)
    : [repair, ...repairs];
  try {
    localStorage.setItem(storageKey, JSON.stringify(next));
  } catch {
    notify("This browser could not save the repair. Check available storage or try a smaller photo.");
    return false;
  }
  repairs = next;
  selectedId = repair.id;
  notify("");
  render();
  return true;
}

function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function renderPhotos(repair) {
  const before = repair.photos.before;
  const after = repair.photos.after;
  const base = byId("photoBase");
  const overlay = byId("photoOverlay");
  const compare = Boolean((before && after) || repair.sample);
  const hasPhoto = Boolean(before || after || repair.sample);
  base.className = repair.sample && !after ? "photo photo-base chair-after" : "photo photo-base";
  overlay.className = repair.sample && !before ? "photo photo-overlay chair-before" : "photo photo-overlay";
  base.style.backgroundImage = after || (!compare && before) ? 'url("' + (after || before) + '")' : "";
  overlay.style.backgroundImage = before ? 'url("' + before + '")' : "";
  base.setAttribute("aria-label", !compare && before ? "Before repair" : "After repair");
  byId("comparison").hidden = !hasPhoto;
  byId("noPhotos").hidden = hasPhoto;
  overlay.hidden = !compare;
  for (const node of document.querySelectorAll(".divider, .tag")) node.hidden = !compare;
  byId("slider").hidden = !compare;
  byId("photoCaption").textContent = compare ? "Drag to compare before and after."
    : hasPhoto ? (before ? "Before repair." : "After repair.") : "No photos yet.";
}

function render() {
  const repair = currentRepair();
  const options = byId("jobSelect");
  const list = [...repairs, ...(!repairs.some((item) => item.id === sample.id) ? [sample] : [])];
  options.replaceChildren(...list.map((item) => {
    const option = element("option", item.title + (item.sample ? " (sample)" : ""));
    option.value = item.id;
    return option;
  }));
  options.value = selectedId;
  byId("jobCode").textContent = repair.sample ? "SAMPLE REPAIR" : repair.id;
  byId("jobTitle").textContent = repair.title;
  byId("jobStatus").textContent = repair.entries[0].stage;
  byId("timelineCount").textContent = repair.entries.length + (repair.entries.length === 1 ? " update" : " updates");
  byId("timeline").replaceChildren(...repair.entries.map((entry) => {
    const row = document.createElement("li");
    const head = element("div", "", "entry");
    const date = element("time", new Date(entry.date).toLocaleDateString(undefined, {month: "short", day: "numeric", year: "numeric"}));
    date.dateTime = entry.date;
    head.append(element("strong", entry.stage), date);
    row.append(head, element("p", entry.note));
    if (entry.parts) row.append(element("span", entry.parts, "parts"));
    return row;
  }));
  renderPhotos(repair);
}

function openView() {
  snapshot = null;
  const customer = location.hash.startsWith("#repair=");
  if (customer) {
    try {
      snapshot = readSnapshot(location.hash);
      notify("");
    } catch {
      notify("This repair link is invalid or incomplete.");
    }
  } else {
    notify("");
  }
  for (const node of document.querySelectorAll(".studio-only")) node.hidden = customer;
  byId("backToStudio").hidden = !customer;
  byId("workspace").hidden = customer && !snapshot;
  byId("eyebrow").textContent = customer ? "CUSTOMER REPAIR RECORD" : "WORKSHOP STUDIO";
  byId("pageTitle").hidden = customer;
  byId("subtitle").textContent = customer ? "Photos and updates from your repair workshop." : "Track the work, show what changed, and give customers a clear record of their repair.";
  render();
}

function showDialog(id) {
  const dialog = byId(id);
  dialog.querySelector("form").reset();
  dialog.showModal();
}

function readImage(file) {
  return new Promise((resolve, reject) => {
    if (file.size > 20000000) {
      reject(new Error("Choose a photo under 20 MB."));
      return;
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not open this image. Try JPEG, PNG, or WebP."));
    };
    image.onload = () => {
      URL.revokeObjectURL(url);
      const scale = Math.min(1, 900 / Math.max(image.width, image.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      const context = canvas.getContext("2d");
      context.fillStyle = "#fff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      let photo = canvas.toDataURL("image/jpeg", 0.75);
      if (!validPhoto(photo)) photo = canvas.toDataURL("image/jpeg", 0.5);
      if (validPhoto(photo)) resolve(photo);
      else reject(new Error("Could not compress this image. Try a smaller photo."));
    };
    image.src = url;
  });
}

byId("slider").addEventListener("input", (event) => byId("comparison").style.setProperty("--split", event.target.value + "%"));
byId("jobSelect").addEventListener("change", (event) => {
  selectedId = event.target.value;
  byId("slider").value = 50;
  byId("comparison").style.setProperty("--split", "50%");
  render();
});
byId("newRepair").addEventListener("click", () => showDialog("repairDialog"));
byId("addUpdate").addEventListener("click", () => showDialog("updateDialog"));
byId("addPhotos").addEventListener("click", () => {
  byId("photoError").hidden = true;
  showDialog("photoDialog");
});
for (const button of document.querySelectorAll(".cancel")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}
byId("repairForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = new FormData(form);
  const title = data.get("title").trim();
  const note = data.get("issue").trim();
  if (!title || !note) return;
  const id = "FT-" + crypto.getRandomValues(new Uint32Array(1))[0].toString(16).toUpperCase().padStart(8, "0");
  if (saveRepair({id, title, photos: {}, entries: [{stage: "Checked in", date: new Date().toISOString(), note}]})) byId("repairDialog").close();
});
byId("updateForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const data = new FormData(event.currentTarget);
  const note = data.get("note").trim();
  if (!note) return;
  const repair = currentRepair();
  const entry = {stage: data.get("stage"), note, parts: data.get("parts").trim(), date: new Date().toISOString()};
  if (saveRepair({...repair, entries: [entry, ...repair.entries]})) byId("updateDialog").close();
});
byId("photoForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const error = byId("photoError");
  const data = new FormData(form);
  const repair = currentRepair();
  const photos = {...repair.photos};
  button.disabled = true;
  error.hidden = true;
  try {
    if (!data.get("before").size && !data.get("after").size) throw new Error("Choose at least one photo.");
    for (const type of ["before", "after"]) {
      const file = data.get(type);
      if (file.size) photos[type] = await readImage(file);
    }
    if (saveRepair({...repair, photos})) byId("photoDialog").close();
    else throw new Error("This browser could not save the photos.");
  } catch (failure) {
    error.textContent = failure.message;
    error.hidden = false;
  } finally {
    button.disabled = false;
  }
});
byId("share").addEventListener("click", () => {
  const url = new URL(location.href);
  url.hash = "repair=" + packSnapshot(currentRepair());
  showDialog("shareDialog");
  byId("shareMessage").textContent = "";
  byId("shareForm").elements.link.value = url.href;
});
byId("shareForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const field = event.currentTarget.elements.link;
  try {
    await navigator.clipboard.writeText(field.value);
    byId("shareMessage").textContent = "Link copied.";
  } catch {
    field.select();
    byId("shareMessage").textContent = "Link selected. Copy it with your keyboard.";
  }
});
byId("backToStudio").addEventListener("click", () => { location.hash = ""; });
addEventListener("hashchange", openView);
openView();

