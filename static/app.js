const el = id => document.getElementById(id);
const fileInput = el("file");
const drop = el("drop");
const status = el("status");
const progress = document.querySelector("progress");
let selected;
let busy = false;
let transcript = [];

for (let i = 0; i < 75; i++) {
  const bar = document.createElement("i");
  const envelope = Math.abs(Math.sin(i * 0.13) * Math.cos(i * 0.09));
  bar.style.height = (3 + 45 * envelope * (0.3 + 0.7 * Math.abs(Math.sin(i * 1.57 + 0.5)))) + "px";
  document.querySelector(".wave").append(bar);
}

function choose(file) {
  if (!file || busy) return;
  if (!/\.mp4$/i.test(file.name) || file.size > 200 * 1024 ** 2 || !file.size) {
    selected = null;
    fileInput.value = "";
    el("start").disabled = true;
    el("filename").textContent = "MP4をドロップ";
    el("meta").textContent = "最大200 MiB・音声30分まで";
    el("output").hidden = true;
    el("empty").hidden = false;
    status.textContent = "200 MiB以下の、音声入りのMP4を選んでください。";
    return;
  }
  selected = file;
  el("filename").textContent = file.name;
  el("meta").textContent = (file.size / 1024 ** 2).toFixed(1) + " MiB";
  el("start").disabled = false;
  el("output").hidden = true;
  el("empty").hidden = false;
  status.textContent = "";
}
fileInput.onchange = () => choose(fileInput.files[0]);
drop.ondragover = event => { event.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("over");
  choose(event.dataTransfer.files[0]);
};

function stamp(seconds) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)].map(n => String(n).padStart(2, "0")).join(":");
}

function show(job) {
  transcript = job.segments;
  el("rows").replaceChildren();
  for (const segment of transcript) {
    const row = document.createElement("li");
    const time = document.createElement("time");
    time.textContent = stamp(segment.start);
    row.append(time, document.createTextNode(segment.text));
    el("rows").append(row);
  }
  el("count").textContent = stamp(job.duration) + " / " + transcript.length + " 区間";
  el("empty").hidden = true;
  el("output").hidden = false;
  el("save").disabled = !transcript.length;
  status.textContent = transcript.length ? "文字起こしが完了しました。" : "話し声を検出できませんでした。";
}

async function api(url, options) {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || "通信に失敗しました。もう一度お試しください。");
  return body;
}

el("upload").onsubmit = async event => {
  event.preventDefault();
  if (!selected || busy) return;
  busy = true;
  el("output").hidden = true;
  el("empty").hidden = false;
  const language = el("language");
  el("start").disabled = fileInput.disabled = language.disabled = true;
  status.textContent = "動画を送信しています…";
  progress.removeAttribute("value");
  progress.hidden = false;
  try {
    const data = new FormData();
    data.append("file", selected);
    data.append("language", language.value);
    const { id } = await api("/api/jobs", {method: "POST", body: data});
    while (true) {
      const job = await api("/api/jobs/" + id);
      if (job.state === "error") throw new Error(job.message);
      if (job.state === "done") { show(job); break; }
      status.textContent = job.message;
      if (job.progress) progress.value = job.progress;
      await new Promise(resolve => setTimeout(resolve, 1000));
    }
  } catch (error) {
    status.textContent = error.message;
  } finally {
    progress.hidden = true;
    el("start").disabled = fileInput.disabled = language.disabled = busy = false;
  }
};

el("save").onclick = () => {
  const content = transcript.map(s => "[" + stamp(s.start) + "] " + s.text).join("\n");
  const url = URL.createObjectURL(new Blob([content], {type: "text/plain;charset=utf-8"}));
  const a = document.createElement("a");
  a.href = url;
  a.download = selected.name.replace(/\.mp4$/i, "") + ".txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
