"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
function icon(name, size = 20) {
  return `<svg class="ico" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
}
const md = window.markdownit({ html: false, breaks: true }).disable(["image", "link", "autolink"]);
const uid = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, "0")).join("");
const nav = [
  ["assistant", "message-circle-more", "AI Assistant"],
  ["upload", "cloud-upload", "Upload marks"],
  ["reports", "file-text", "PDF reports"],
  ["progress", "chart-no-axes-combined", "Progress"],
  ["history", "history", "Approved history"],
];
const prompts = [
  ["users-round", "blue", "Who needs support?", "Who needs support in my class?"],
  ["chart-no-axes-combined", "purple", "Compare with last test", "Compare my class with the last test."],
  ["book-open", "orange", "Make a lesson plan", "Make a lesson plan for my class."],
  ["mail", "green", "Email approved report", "Email the approved report to the appropriate recipients."],
];
const categories = ["Needs Additional Support", "On Track", "Strong Performance"];
const sampleMeta = {
  class_id: "GRADE-7-MATH",
  assessment_id: "QUIZ-FRACTIONS-01",
  assessment_title: "Grade 7 Fractions Quiz",
  assessment_date: "2026-12-24",
};
const sample = {
  ...sampleMeta,
  assessed_count: 5,
  enrolled_count: 5,
  total_marks_scored: 29,
  total_possible_marks: 50,
  average_marks: 5.8,
  average_percentage: 58,
  category_counts: { [categories[0]]: 2, [categories[1]]: 1, [categories[2]]: 2 },
  score_distribution: { min_marks: 3, max_marks: 9, scores: [3, 4, 5, 8, 9] },
};

const who = { name: "Ayesha Khan", classId: sample.class_id };
let today = new Date();
const dayStr = () =>
  new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "short",
    day: "numeric",
    year: "numeric",
  });
const iso = (d) =>
  [d.getFullYear(), String(d.getMonth() + 1).padStart(2, "0"), String(d.getDate()).padStart(2, "0")].join(
    "-",
  );
function classLabel(id) {
  return id
    .replace(/^grade[-_ ]*(\d+)[-_ ]*/i, "Grade $1 · ")
    .replace(/[_-]+/g, " ")
    .replace(/[A-Z]{3,}/g, (a) => a[0] + a.slice(1).toLowerCase())
    .replace(/ · $/, "");
}
function emptyChat() {
  return { id: uid(), title: "New chat", messages: [], classId: who.classId };
}
let chat = emptyChat(),
  chats = [],
  page = "assistant",
  busy = false,
  online = null;
const scoringDefaults = { max_marks: 10, enrolled_count: 5, on_track_min: 50, strong_min: 80 };
let noteText = "",
  checkedIssues = false,
  selectedId = "",
  manualEntry = false;
let assessment = null,
  selectedFile = null,
  meta = { ...sampleMeta, ...scoringDefaults, assessment_date: iso(today) },
  approvedBy = "",
  reportMode = "class",
  useSample = true;
let student = { student_id: "STU-001", student_name: "Ali", marks: 4 },
  progress = { prior_assessment_id: "QUIZ-FRACTIONS-00", current_assessment_id: "QUIZ-FRACTIONS-01" },
  comparison = null;
let historyRows = null,
  historyQuery = "",
  toastTimer;
let draft = "",
  reqError = "",
  waiting = "";
const mobile = () => matchMedia("(max-width:800px)").matches;
const firstName = () => who.name.replace(/^(Mr|Miss|Dr|Ms|Mrs)\.?\s+/i, "").split(" ")[0];
const initials = () =>
  who.name
    .replace(/^(Mr|Miss|Dr|Ms|Mrs)\.?\s+/i, "")
    .split(/\s+/)
    .slice(0, 2)
    .map((t) => t[0])
    .join("")
    .toUpperCase();
const btn = (a, name, label, cls = "secondary", extra = "") =>
  `<button type="button" data-act="${a}" class="${cls}" ${extra}>${name ? icon(name, 18) : ""}${label}</button>`;
const roundButton = (a, name, label) =>
  btn(a, name, "", "icon-button", `aria-label="${label}" title="${label}"`);
const lock = () => (busy ? "disabled" : "");
const spinner = () => '<span class="spinner" aria-hidden="true"></span>';
const jsonBlock = (v, title = "View details") =>
  `<details><summary>${title}</summary><pre>${esc(JSON.stringify(v, null, 2))}</pre></details>`;
const note = (s, kind = "plain", i = "info") =>
  `<div class="note ${kind}">${icon(i, 19)}<div>${s}</div></div>`;
const errorBox = () => (reqError ? note(esc(reqError), "danger", "circle-alert") : "");
function notify(s) {
  const node = $("#toast");
  clearTimeout(toastTimer);
  node.textContent = s;
  node.classList.add("on");
  toastTimer = setTimeout(() => node.classList.remove("on"), 3500);
}
function field(label, key, value, options = "") {
  return `<label class="field"><span>${label}</span><input required name="${key}" value="${esc(value)}" ${options}></label>`;
}
function showDialog(title, body, id = "info") {
  const d = $("#dialog");
  d.innerHTML = `<div class="row between"><h2 id="dialog-title">${esc(title)}</h2>${roundButton("close", "x", "Close")}</div>${body}`;
  d.setAttribute("aria-labelledby", "dialog-title");
  d.dataset.mode = id;
  if (!d.open) d.showModal();
}
function openSettings(context = false) {
  const current = page === "assistant" ? chat.classId : who.classId;
  showDialog(
    context ? "Class context" : "Workspace settings",
    `<form id="settings">
   ${context ? "" : field("Teacher name", "name", who.name, 'maxlength="70"')}
   ${field("Class ID", "classId", current, 'maxlength="60"')}
   <p class="muted small">${context ? "This class will be included in your questions. Switching classes starts a new chat." : "Your name and default class are used for this session. Switching classes starts a new chat."}</p>
   <div class="actions">${btn("close", "", "Cancel")}<button class="primary">Save changes</button></div></form>`,
  );
}
function renderNav() {
  $(".desk").inert = mobile() && $("#shell").classList.contains("menu-open");
  $("#side").innerHTML =
    `<div class="brand"><img src="mark.svg" width="37" height="37" alt=""><span>ClassPulse <b>AI</b></span>${roundButton("toggle", "x", "Close menu")}</div>
    ${btn("new", "plus", "New chat", "primary new")}
    <div class="side-scroll">
    <nav aria-label="Main navigation"><h3>Workspace</h3>${nav.map(([id, ico, label]) => btn(id, ico, label, "nav-item", page === id ? 'aria-current="page"' : "")).join("")}</nav>
    <div class="recent"><h3>Recent chats</h3>
    ${chats.length ? chats.map((c) => btn("chat", "message-square", `<span>${esc(c.title)}</span>${c.pending ? icon("clock-3", 15) : ""}`, "history-link", `data-key="${c.id}" title="${esc(c.title)}" ${page === "assistant" && chat.id === c.id ? 'aria-current="true"' : ""}`)).join("") : '<div class="empty-recent">Your chats will appear here.</div>'}
    </div></div>
    <div class="side-bottom">
     ${btn("status", "", `<i class="dot ${online ? "good" : ""}"></i>${online === null ? "Checking connection" : online ? "Backend connected" : "Backend offline"}`, "status")}
     <button class="profile" data-act="settings" aria-label="Workspace settings">
      <span class="avatar">${esc(initials())}</span>
      <span class="profile-txt"><strong>${esc(who.name)}</strong><small>Teacher</small></span>${icon("settings", 19)}
     </button>
    </div>`;
  $("#top").innerHTML =
    `<div class="row"><button data-act="toggle" class="icon-button" aria-controls="side" aria-expanded="${mobile() ? $("#shell").classList.contains("menu-open") : !$("#shell").classList.contains("collapsed")}" aria-label="Toggle sidebar">${icon(mobile() ? "menu" : "panel-left", 21)}</button><span class="separator"></span><span class="page-name">${mobile() && page === "assistant" ? "ClassPulse AI" : nav.find((n) => n[0] === page)[2]}</span></div>
   <div class="row"><span class="date">${icon("calendar-days", 17)}${esc(dayStr())}</span>
   ${page === "assistant" && chat.messages.length ? roundButton("clear", "trash-2", "Clear chat") : ""}
   ${roundButton("help", "circle-question-mark", "Help")}</div>`;
}
function welcome() {
  return `<div class="landing">
    <section class="welcome">
      <img src="flight.svg" class="flight" alt="">
      <h1>Hello, <em>${esc(firstName())}!</em></h1>
      <p>How can I help your class today?</p>
    </section>
    ${composer()}
    <div class="prompts" aria-label="Suggested questions">
      ${prompts.map(([ico, color, label], i) => `<button class="prompt ${color}" data-act="suggest" data-key="${i}"><span class="tile">${icon(ico, 22)}</span><span>${label}</span></button>`).join("")}
    </div>
    ${privacy()}
    </div>`;
}
function privacy() {
  return `<p class="privacy">${icon("shield-check", 17)}<span>You approve every report before it’s saved or sent.</span></p>`;
}
function composer() {
  return `<form class="composer" id="ask">
     <textarea rows="2" maxlength="10000" id="prompt" aria-label="Ask ClassPulse AI" placeholder="Ask ClassPulse AI about your class…" ${lock()}>${esc(draft)}</textarea>
     <div class="row between tools">
       <div class="row">
       ${btn("attach", "paperclip", "Attach marks", "attach", lock())}
       <span class="separator"></span>
       ${btn("context", "graduation-cap", `<span>${esc(classLabel(chat.classId))}</span>${icon("chevron-down", 15)}`, "class-picker", lock())}
       </div>
       <button class="primary send" aria-label="Send message" title="Send message (Enter)" ${lock()}>${busy ? spinner() : icon("send", 21)}</button>
     </div>
   </form>`;
}
function conversation() {
  const list = chat.messages
    .map((m, index) =>
      m.role === "user"
        ? `<div class="message user"><div>${esc(m.content)}</div></div>`
        : `<div class="message ai"><img alt="ClassPulse AI" src="mark.svg" width="32" height="32"><div class="answer">${md.render(String(m.content))}
          ${m.pdf ? '<div style="margin-top:12px">' + btn("lesson-pdf", "download", "Download PDF", "primary", 'data-key="' + index + '"') + '</div>' : ""}</div></div>`,
    )
    .join("");
  const pending = chat.pending;
  return `<div class="conversation"><div class="messages" aria-live="polite">${list}
     ${busy ? `<div class="working">${spinner()} ${esc(waiting)}</div>` : ""}
     ${errorBox()}
     ${
       pending
         ? `<section class="card approval">
       <h2>${icon("shield-check")} Review email request</h2>
       <p>Check every recipient, attachment and message before sending via Outlook.</p>
       ${pending.approvals.map((a) => `<h3>${esc(a.server_label)} / ${esc(a.name)}</h3><pre>${esc(typeof a.arguments === "string" ? a.arguments : JSON.stringify(a.arguments, null, 2))}</pre>`).join("")}
       <div class="actions">${btn("reject", "x", "Reject", "secondary", lock())}${btn("approve-mail", "mail-check", "Approve & send", "primary", lock())}</div>
     </section>`
         : ""
     }
    </div>${!pending ? `<div class="chat-footer">${composer()}${privacy()}</div>` : ""}</div>`;
}
function setPage(next) {
  reqError = "";
  page = next;
  $("#shell").classList.remove("menu-open");
  render(true);
  if (page === "history" && historyRows === null && !busy) refreshHistory();
}
function render(reset = false) {
  renderNav();
  const landing = page === "assistant" && !chat.messages.length;
  $(".desk").classList.toggle("home", landing);
  const main = $("#main");
  main.innerHTML =
    page === "assistant"
      ? landing
        ? welcome()
        : conversation()
      : `<div class="content">${{ upload: uploadPage, reports: reportsPage, progress: progressPage, history: historyPage }[page]()}</div>`;
  if (reset) main.scrollTop = 0;
  if (page === "assistant") {
    autosize();
    if (!landing)
      requestAnimationFrame(() => {
        main.scrollTop = main.scrollHeight;
      });
  }
}
function autosize() {
  const p = $("#prompt");
  if (!p) return;
  p.style.height = "auto";
  p.style.height = Math.min(180, p.scrollHeight) + "px";
}
function newChat() {
  chat = emptyChat();
  draft = "";
  setPage("assistant");
  if (!mobile()) $("#prompt")?.focus();
}
async function run(job, label, done) {
  if (busy) return;
  busy = true;
  reqError = "";
  waiting = label;
  render();
  try {
    const result = await job();
    done(result);
  } catch (e) {
    reqError = e.message || String(e);
  } finally {
    busy = false;
    waiting = "";
    if (typeof bridge.online === "boolean") online = bridge.online;
    render();
    if (page === "assistant" && !mobile()) $("#prompt")?.focus({ preventScroll: true });
  }
}
function reply(r) {
  chat.pending = r.pending || null;
  if (r.text || !r.pending)
    chat.messages.push({
      role: "assistant",
      pdf: r.pdf?.content && !r.pdf_error ? r.pdf : null,
      content: r.text || (r.pdf_error ? "PDF export failed. Please try again." :
        r.pdf?.content ? "Your lesson plan is ready." : "The assistant returned no message. Please try again."),
    });
}
function ask(text) {
  if (!text?.trim()) {
    $("#prompt")?.focus();
    return;
  }
  if (busy || chat.pending) return;
  const prompt = text.trim();
  draft = "";
  if (!chat.messages.length) chat.title = prompt.length > 50 ? prompt.slice(0, 49) + "…" : prompt;
  chats = [chat, ...chats.filter((c) => c !== chat)];
  chat.messages.push({ role: "user", content: prompt });
  run(() => bridge.call("ask", { chat: chat.id, prompt, class_id: chat.classId }), "Thinking…", reply);
}
function reviewMail(approve) {
  if (!chat.pending) return;
  run(
    () => bridge.call("review", { chat: chat.id, request_id: chat.pending.id, approve }),
    approve ? "Processing approval…" : "Rejecting request…",
    reply,
  );
}

function title(name, description) {
  return `<div class="heading"><h1>${name}</h1><p>${description}</p></div>`;
}
const submit = (label, ico, extra = "") =>
  `<button class="primary" ${lock()} ${extra}>${busy ? spinner() : icon(ico, 18)}${busy ? esc(waiting) : label}</button>`;
const metric = (title, value) =>
  `<div class="metric"><span>${esc(title)}</span><strong>${esc(value)}</strong></div>`;
const fmt = (n) =>
  n != null && n !== "" && Number.isFinite(Number(n))
    ? Number(n).toLocaleString("en-US", { maximumFractionDigits: 2 })
    : "—";
const pct = (n) => (fmt(n) === "—" ? "—" : fmt(n) + "%");
const stamp = (approved, sample = false) =>
  `<span class="badge ${approved ? "approved" : ""}">${sample ? "Sample" : approved ? "Approved" : "Draft"}</span>`;
function uploadPage() {
  const entry = `<form id="analysis" class="card">
    <div class="row between"><h2>Assessment details</h2>${stamp(false)}</div>
    <div class="grid">
    ${field("Class ID", "class_id", meta.class_id, 'maxlength="60"')}
    ${field("Assessment ID", "assessment_id", meta.assessment_id, 'maxlength="60"')}
    ${field("Assessment title", "assessment_title", meta.assessment_title, 'maxlength="200"')}
    ${field("Assessment date", "assessment_date", meta.assessment_date, 'type="date"')}
    ${field("Maximum marks", "max_marks", meta.max_marks, 'type="number" min="0.01" step="any"')}
    ${field("Enrolled students", "enrolled_count", meta.enrolled_count, 'type="number" min="1" step="1"')}
    </div>
    <details class="scoring"><summary>Performance thresholds · ${esc(meta.on_track_min)}% and ${esc(meta.strong_min)}%</summary>
      <div class="grid">
        ${field("On Track starts at (%)", "on_track_min", meta.on_track_min, 'type="number" min="0" max="100" step="any"')}
        ${field("Strong Performance starts at (%)", "strong_min", meta.strong_min, 'type="number" min="0" max="100" step="any"')}
      </div>
      <p class="small">Results below the On Track threshold are grouped under Needs Additional Support.</p>
    </details>
    <div class="row between"><h3>Marks sheet</h3>${btn("template", "download", "CSV template", "link")}</div>
    <label class="dropzone" id="drop">
      ${icon(selectedFile ? "file-spreadsheet" : "cloud-upload", 30)}
      <strong>${selectedFile ? esc(selectedFile.name) : "Drop a file here or browse"}</strong>
      <span>${selectedFile ? "Choose a different file" : "CSV or Excel (.xlsx, .xls)"}</span>
      <input type="file" id="marks" accept=".csv,.xlsx,.xls" aria-label="Choose marks sheet">
    </label>
    <div class="row between tip"><div>Include <code>student_id</code>, <code>student_name</code> and <code>marks</code>.</div>
    ${btn("sample", "file-spreadsheet", "Use quiz_marks.csv", "link", lock())}</div>
    ${errorBox()}
    <div class="actions">${submit("Analyze marks", "chart-column", selectedFile ? "" : "disabled")}</div>
  </form>`;
  return (
    title(
      assessment ? "Review assessment" : "Upload marks",
      assessment
        ? "Check the results before adding them to approved history."
        : "Analyze a marks sheet and review the results before you approve them.",
    ) + (assessment ? reviewPage() : entry)
  );
}
function resultsTable(rows) {
  if (!rows.length) return "";
  return `<details class="results"><summary>Student results (${rows.length})</summary>
   <div class="table"><table><thead><tr><th>Student</th><th>Marks</th><th>Score</th><th>Category</th></tr></thead>
   <tbody>${rows
     .map(
       (row) => `<tr><td><strong>${esc(row.student_name)}</strong><small>${esc(row.student_id)}</small></td>
     <td>${fmt(row.marks)} / ${fmt(row.max_marks)}</td><td>${pct(row.percentage)}</td>
     <td>${esc(row.status)}</td></tr>`,
     )
     .join("")}</tbody></table></div></details>`;
}
function reviewPage() {
  const rows = assessment.raw.individual_results,
    issues = assessment.raw.validation_issues || [];

  const { summary: s, approved } = assessment,
    counts = s.category_counts || {},
    dist = s.score_distribution || {};
  const total = Number(s.assessed_count) || Object.values(counts).reduce((a, b) => a + Number(b), 0) || 1;
  return `<section class="card">
     <div class="row between"><h2>${esc(s.assessment_title)}</h2>${stamp(approved)}</div>
     <small>${esc(s.class_id)} · ${esc(s.assessment_id)} · ${esc(s.assessment_date)}</small>
     <div class="metrics">
       ${metric("Students assessed", fmt(s.assessed_count) + " / " + fmt(s.enrolled_count))}
       ${metric("Total marks", fmt(s.total_marks_scored) + " / " + fmt(s.total_possible_marks))}
       ${metric("Class average", pct(s.average_percentage) + " · " + fmt(s.average_marks))}
       ${metric("Score range", fmt(dist.min_marks) + " – " + fmt(dist.max_marks))}
     </div>
     <h3>Performance by group</h3>
     <div class="bars">${categories.map((key, i) => bar(key, (100 * Number(counts[key] || 0)) / total, fmt(counts[key] ?? 0), i)).join("")}</div>
     ${resultsTable(rows)}
     ${issues.length ? note(`<strong>Skipped rows (${issues.length})</strong><ul>${issues.map((line) => `<li>${esc(line)}</li>`).join("")}</ul>`, "warn", "circle-alert") : ""}
     ${jsonBlock(assessment.raw || s, "View API response")}
    </section>
    <section class="card">
    ${
      approved
        ? note("Approved by " + esc(approvedBy) + ". Saved to official history.", "ok", "circle-check")
        : `<form id="approval"><h2>Teacher approval</h2>
    <p>Approval saves this assessment to official history.</p>
    ${field("Teacher or principal name", "approved_by", approvedBy || who.name, 'maxlength="100"')}
    <label class="field">Teaching action note (optional)<textarea name="teaching_action_note" rows="2" placeholder="Add a follow-up activity for this class.">${esc(noteText)}</textarea></label>
    ${
      !rows.length
        ? note(
            "There are no valid marks to approve. Choose a corrected file to continue.",
            "danger",
            "circle-alert",
          )
        : issues.length
          ? `<label class="sample-option"><input id="review-issues" type="checkbox" required ${checkedIssues ? "checked" : ""}>I reviewed the skipped rows and want to save only the valid results.</label>`
          : ""
    }
    ${errorBox()}
    <div class="actions">${btn("edit-file", "file-up", "Edit assessment", "secondary", lock())}${submit("Approve & save", "clipboard-check", rows.length ? "" : "disabled")}</div></form>`
    }
    <div class="row between wrap">${btn("reset-file", "file-up", "New assessment", "link")}${btn("reports", "file-text", "PDF reports", "secondary")}</div></section>`;
}
const bar = (name, value, num, i) =>
  `<div class="bar"><span>${esc(name)}</span><div><i class="b${i}" style="width:${Math.max(0, Math.min(100, value || 0))}%"></i></div><strong>${esc(num)}</strong></div>`;
function acceptFile(file) {
  if (!file || busy) return;
  if (!/\.(csv|xlsx|xls)$/i.test(file.name)) {
    notify("Choose a CSV or Excel file.");
    return;
  }
  if (!file.size) {
    notify("This file is empty. Choose another file.");
    return;
  }
  selectedFile = file;
  reqError = "";
  render();
}
function analyze() {
  if (!selectedFile) return;
  run(
    () => bridge.call("analyze", { ...meta, file: selectedFile }),
    "Analyzing…",
    (r) => {
      assessment = { ...r, approved: false };
      approvedBy = who.name;
      noteText = "";
      checkedIssues = false;
      selectedId = r.raw.individual_results[0]?.student_id || "";
      manualEntry = !selectedId;
      student = { student_id: "", student_name: "", marks: "" };
      progress.current_assessment_id = r.summary.assessment_id;
      comparison = null;
      $("#main").scrollTop = 0;
      notify("Analysis ready for review.");
    },
  );
}
function studentFields(s) {
  const rows = assessment?.raw.individual_results || [];
  const selected = rows.find((r) => r.student_id === selectedId);
  const max = s.max_marks || 10;
  const pick = rows.length
    ? `<label class="field">Student
    <select id="student-picker" ${lock()}>${rows.map((r) => `<option value="${esc(r.student_id)}" ${!manualEntry && r.student_id === selectedId ? "selected" : ""}>${esc(r.student_name)} · ${esc(r.student_id)}</option>`).join("")}
    <option value="" ${manualEntry ? "selected" : ""}>Enter manually (draft)</option></select></label>`
    : "";
  if (selected && !manualEntry)
    return (
      pick +
      `<div class="metrics three">
   ${metric("Marks", fmt(selected.marks) + " / " + fmt(selected.max_marks))}
   ${metric("Score", pct(selected.percentage))}
   ${metric("Category", selected.status)}</div>`
    );
  return (
    pick +
    `<div class="grid">
   ${field("Student ID", "student_id", student.student_id, 'maxlength="50"')}
   ${field("Student name", "student_name", student.student_name, 'maxlength="120"')}
   ${field("Marks out of " + fmt(max), "marks", student.marks, `type="number" min="0" max="${Number(max)}" step="any"`)}
   </div>`
  );
}
function reportsPage() {
  const s = assessment?.summary || sample;
  const individual = reportMode === "student";
  const official = assessment?.approved && (!individual || !manualEntry);
  return (
    title("PDF reports", "Create a class summary for the principal or an individual student report.") +
    (assessment
      ? ""
      : `<label class="sample-option"><input type="checkbox" id="use-sample" ${useSample ? "checked" : ""}> Preview a sample Grade 7 Fractions Quiz report</label>`) +
    (!assessment && !useSample
      ? `<div class="card empty">${icon("file-up", 32)}<h2>Start with a marks sheet</h2>${btn("upload", "cloud-upload", "Upload marks", "primary")}</div>`
      : `<form id="report" class="card">
     <div class="row between"><h2>${esc(s.assessment_title)}</h2>${stamp(official, !assessment)}</div>
     <small>${esc(s.class_id)} · ${esc(s.assessment_date)}</small>
     <div class="segments">${btn("class-report", "school", "Class report", "", 'aria-pressed="' + !individual + '"')}${btn("student-report", "user-round", "Student report", "", 'aria-pressed="' + individual + '"')}</div>
     ${
       individual
         ? studentFields(s)
         : `<div class="metrics three">${metric("Students assessed", fmt(s.assessed_count))}${metric("Average", pct(s.average_percentage))}${metric("Total marks", fmt(s.total_marks_scored) + " / " + fmt(s.total_possible_marks))}</div>`
     }
     ${note(!official ? "This PDF will be marked as a draft." : "This report uses your approved assessment.", "plain", "file-text")}
     ${errorBox()}
     <div class="actions">${submit(individual ? "Generate student PDF" : "Generate class PDF", "download")}</div>
    </form>`)
  );
}
function report() {
  const manual = !assessment || manualEntry;
  const target = reportMode === "class" ? null : manual ? student : { student_id: selectedId };
  run(
    () => bridge.call("report", { analysis_id: assessment?.id || null, manual, student: target }),
    "Preparing PDF…",
    () => {},
  );
}
function comparisonTables(data) {
  const changes = data.category_observed_changes || {},
    rows = data.student_comparisons || [];
  const missingA = data.missing_in_prior || [],
    missingB = data.missing_in_current || [];
  return `<h3>Students by group</h3><div class="table"><table>
 <thead><tr><th>Category</th><th>Prior</th><th>Current</th></tr></thead><tbody>
 ${categories.map((c) => `<tr><td>${esc(c)}</td><td>${fmt(changes[c]?.prior_count)}</td><td>${fmt(changes[c]?.current_count)}</td></tr>`).join("")}</tbody></table></div>
 <details class="results"><summary>Student comparisons (${rows.length})</summary>
 ${
   rows.length
     ? `<div class="table"><table><thead><tr><th>Student</th><th>Prior marks</th><th>Current marks</th><th>Change</th><th>Current group</th></tr></thead><tbody>
 ${rows.map((r) => `<tr><td>${esc(r.student_name)}<small>${esc(r.student_id)}</small></td><td>${fmt(r.prior_marks)}</td><td>${fmt(r.current_marks)}</td><td>${r.observed_marks_change > 0 ? "+" : ""}${fmt(r.observed_marks_change)}</td><td>${esc(r.current_status)}</td></tr>`).join("")}
 </tbody></table></div><small>Compare raw marks only when both assessments use the same maximum.</small>`
     : "<p>No student IDs appear in both assessments.</p>"
 }
 </details>
 ${missingA.length ? note("Missing from the prior assessment — " + esc(missingA.join(", "))) : ""}
 ${missingB.length ? note("Missing from the current assessment — " + esc(missingB.join(", "))) : ""}`;
}
function progressPage() {
  const c = comparison?.class_average_observed_change,
    a = c?.prior_avg_pct,
    b = c?.current_avg_pct;
  const diff = c && a != null && b != null ? Math.round((Number(b) - Number(a)) * 100) / 100 : null;
  return (
    title("Compare progress", "See how class averages changed between two assessments.") +
    `<form class="card" id="compare">
   <div class="grid">
   ${field("Prior assessment ID", "prior_assessment_id", progress.prior_assessment_id)}
   ${field("Current assessment ID", "current_assessment_id", progress.current_assessment_id)}
   </div>
   <small>Use two approved IDs for the same class. Select them from Approved history or enter them here.</small>
   ${errorBox()}
   <div class="actions">${submit("Compare progress", "chart-no-axes-combined")}</div>
   </form>
   ${
     comparison
       ? `<div class="card"><h2>Average scores</h2>
     <div class="metrics three">
      ${metric("Prior average", pct(a))}${metric("Current average", pct(b))}
      ${metric("Observed change", diff == null ? pct(c?.observed_pct_change) : (diff > 0 ? "+" : "") + fmt(diff) + " pp")}
     </div>
     ${c ? `<div class="bars">${bar("Prior", a, pct(a), 1)}${bar("Current", b, pct(b), 2)}</div>` : ""}
     ${comparisonTables(comparison)}
     ${jsonBlock(comparison, "Comparison details")}</div>`
       : ""
   }
   ${note("This comparison shows the change in scores. It cannot explain what caused the change.")}`
  );
}
function unpack(row) {
  const src = row?.analysis || row?.summary || row;
  const data = src?.class_summary || src?.summary || src;
  return { ...data, ...row };
}
function records() {
  if (historyRows === null) return busy ? `<p class="working">${spinner()} Loading history…</p>` : "";
  const filtered = historyRows
    .map((item, i) => ({ ...unpack(item), i }))
    .filter((r) => JSON.stringify(r).toLowerCase().includes(historyQuery.toLowerCase().trim()));
  if (!filtered.length)
    return `<div class="empty">${icon("folder-open", 34)}<h2>${historyRows.length ? "No matching results" : "No approved assessments yet"}</h2>
  ${historyRows.length ? btn("reset-search", "", "Clear search", "link") : btn("upload", "cloud-upload", "Upload marks", "primary")}</div>`;
  return `<div class="table"><table><thead><tr><th>Assessment</th><th>Average</th><th>Approved by</th><th>Approved on</th><th></th></tr></thead><tbody>${filtered
    .map(
      (r) => `<tr>
     <td><strong>${esc(r.assessment_id)}</strong></td>
     <td>${pct(r.average_percentage)}</td><td>${esc(r.approved_by || "—")}</td>
     <td>${esc(String(r.approved_at || r.assessment_date || r.created_at || "—").slice(0, 10))}</td>
     <td>${btn("record", "", "View", "link", `data-key="${r.i}"`)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}
function historyPage() {
  return (
    title("Approved history", "Review assessments saved after teacher approval.") +
    `<div class="card"><div class="row between search-tools">
    <label class="search">${icon("search", 18)}<input aria-label="Search assessments" id="filter" placeholder="Search assessments…" value="${esc(historyQuery)}"></label>
    ${btn("refresh", "refresh-cw", "Refresh", "secondary", lock())}</div>
    ${errorBox()}<div id="records">${records()}</div></div>`
  );
}
function refreshHistory() {
  run(
    () => bridge.call("history", {}),
    "Loading history…",
    (r) => {
      historyRows = r.rows;
    },
  );
}
function openRecord(index) {
  const row = historyRows[index],
    r = unpack(row);
  showDialog(
    r.assessment_title || r.assessment_id || "Assessment details",
    `<div class="metrics two">${metric("Mean marks", fmt(r.average_marks))}${metric("Average score", pct(r.average_percentage))}</div>
    <div class="group-list">${[r.needs_support_count, r.on_track_count, r.strong_count].map((n, i) => `<div class="row between"><span>${categories[i]}</span><strong>${fmt(n)}</strong></div>`).join("")}</div>
    ${r.approved_by ? note("Approved by " + esc(r.approved_by), "ok", "shield-check") : ""}
    ${jsonBlock(row, "Full record")}
    ${r.assessment_id ? `<div class="actions">${btn("select-prior", "", "Use as prior", "secondary", `data-key="${index}"`)}${btn("select-current", "", "Use as current", "primary", `data-key="${index}"`)}</div>` : ""}`,
  );
}

function help() {
  showDialog(
    "Using ClassPulse AI",
    `<div class="help">

   <h3>Ask a question</h3><p>Choose a class in the message box. Press Enter to send or Shift + Enter to add a line break.</p>
   <h3>Review a marks sheet</h3><p>Choose Attach marks or Upload marks. Check the class, assessment ID and date, then review the analysis before approving it.</p>
   <h3>Reports and progress</h3><p>Download class and student PDFs from PDF reports. In Approved history, choose View to use a record in a comparison.</p>
   <h3>Assessment policy</h3><p>Use Needs Additional Support, On Track and Strong Performance. Overall marks cannot identify topic-specific difficulties or explain the cause of a change.</p>
   <h3>Teacher approval</h3><p>Review Outlook requests carefully. Only approve messages that are ready to send.</p>
   </div>`,
  );
}
function clickAction(a, k) {
  if (a === "lesson-pdf") {
    try {
      const pdf = chat.messages[Number(k)]?.pdf;
      const data = atob(pdf.content);
      if (!data.startsWith("%PDF-") || !data.trimEnd().endsWith("%%EOF")) throw new Error("Invalid PDF");
      const bytes = Uint8Array.from(data, (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = pdf.name || "ClassPulse_Lesson_Plan.pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch {
      notify("Could not download this PDF. Try exporting the lesson again.");
    }
    return;
  }
  if (a === "close") {
    $("#dialog").close();
    return;
  }
  if (a === "toggle") {
    $("#shell").classList.toggle(mobile() ? "menu-open" : "collapsed");
    renderNav();
    if (mobile() && $("#shell").classList.contains("menu-open")) $("#side .icon-button").focus();
    return;
  }
  if (a === "help") return help();
  if (busy) {
    notify("Please wait for the current request to finish.");
    return;
  }
  if (nav.some((n) => n[0] === a)) {
    setPage(a);
    return;
  }
  switch (a) {
    case "new":
      newChat();
      break;
    case "context":
      openSettings(true);
      break;
    case "settings":
      openSettings();
      break;
    case "status":
      showDialog(
        "Service status",
        `<p>${online ? "The assessment API is responding." : "The assessment API is offline. Start FastAPI in the project root and check API_BASE_URL."}</p>${online ? "" : "<pre>python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000</pre>"}<p>Microsoft Foundry and PDF generation use your Python project modules.</p><div class="actions">${btn("recheck", "refresh-cw", "Check again", "primary")}</div>`,
      );
      break;
    case "recheck":
      $("#dialog").close();
      run(
        () => bridge.call("health", {}),
        "Checking…",
        (r) => {
          online = r.online;
          notify(online ? "Backend connected." : "Backend unavailable.");
        },
      );
      break;
    case "chat":
      chat = chats.find((c) => c.id === k) || chat;
      draft = "";
      setPage("assistant");
      break;
    case "suggest":
      ask(prompts[Number(k)][3]);
      break;
    case "attach":
      if (assessment)
        showDialog(
          "Start a new assessment?",
          `<p>This replaces the current analysis in your workspace. Any previously approved record stays in history.</p><div class="actions">${btn("close", "", "Cancel")}${btn("new-file", "file-up", "Choose file", "primary")}</div>`,
        );
      else {
        meta.class_id = chat.classId;
        setPage("upload");
        $("#marks").click();
      }
      break;
    case "clear":
      showDialog(
        "Clear this chat?",
        `<p>Remove this conversation from the workspace? Any unapproved email request in it will be discarded.</p><div class="actions">${btn("close", "", "Cancel")}${btn("confirm-clear", "trash-2", "Clear chat", "primary")}</div>`,
      );
      break;
    case "confirm-clear":
      $("#dialog").close();
      run(
        () => bridge.call("clear", { chat: chat.id }),
        "Clearing…",
        () => {
          chats = chats.filter((c) => c !== chat);
          newChat();
        },
      );
      break;
    case "approve-mail":
      reviewMail(true);
      break;
    case "reject":
      reviewMail(false);
      break;
    case "template":
      run(
        () => bridge.call("template", {}),
        "Preparing CSV…",
        () => {},
      );
      break;
    case "sample":
      run(
        () => bridge.call("sample", {}),
        "Loading sample…",
        (r) => {
          const bytes = Uint8Array.from(atob(r.content), (c) => c.charCodeAt(0));
          selectedFile = new File([bytes], r.name, { type: "text/csv" });
          meta = { ...sampleMeta, ...scoringDefaults };
          notify("Loaded data/quiz_marks.csv with the sample assessment settings.");
        },
      );
      break;
    case "edit-file":
      assessment = null;
      student = { student_id: "STU-001", student_name: "Ali", marks: 4 };
      reqError = "";
      render(true);
      break;
    case "reset-file":
      if (assessment && !assessment.approved) {
        showDialog(
          "Replace draft?",
          `<p>Starting a new assessment will discard this draft.</p><div class="actions">${btn("close", "", "Cancel")}${btn("new-file", "", "Start new", "primary")}</div>`,
        );
        break;
      }
    case "new-file": {
      const fromChat = page === "assistant";
      $("#dialog").close();
      assessment = null;
      selectedFile = null;
      approvedBy = "";
      meta = {
        ...scoringDefaults,
        class_id: fromChat ? chat.classId : who.classId,
        assessment_id: "",
        assessment_title: "",
        assessment_date: iso(today),
      };
      student = { student_id: "STU-001", student_name: "Ali", marks: 4 };
      setPage("upload");
      if (fromChat) $("#marks").click();
      break;
    }
    case "class-report":
    case "student-report":
      reportMode = a === "class-report" ? "class" : "student";
      reqError = "";
      render();
      break;
    case "refresh":
      refreshHistory();
      break;
    case "reset-search":
      historyQuery = "";
      render();
      break;
    case "record":
      openRecord(k);
      break;
    case "select-prior":
    case "select-current":
      progress[a === "select-prior" ? "prior_assessment_id" : "current_assessment_id"] = unpack(
        historyRows[k],
      ).assessment_id;
      comparison = null;
      $("#dialog").close();
      setPage("progress");
      break;
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]");
  if (b) clickAction(b.dataset.act, b.dataset.key);
  if (e.target.id === "veil") {
    $("#shell").classList.remove("menu-open");
    renderNav();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#dialog").open && $("#shell").classList.contains("menu-open")) {
    $("#shell").classList.remove("menu-open");
    renderNav();
  }
  if (e.target.id === "prompt" && e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    ask(e.target.value);
  }
});
document.addEventListener("input", (e) => {
  const t = e.target;
  if (t.id === "prompt") {
    draft = t.value;
    autosize();
  }
  if (t.id === "filter") {
    historyQuery = t.value;
    $("#records").innerHTML = records();
  }
  if (!t.name) return;
  t.setCustomValidity("");
  switch (t.form?.id) {
    case "analysis":
      meta[t.name] = t.value;
      t.form.elements.strong_min.setCustomValidity("");
      if (t.name === "on_track_min" || t.name === "strong_min")
        $(".scoring summary").textContent =
          `Performance thresholds · ${meta.on_track_min}% and ${meta.strong_min}%`;
      break;
    case "report":
      student[t.name] = t.value;
      break;
    case "approval":
      if (t.name === "approved_by") approvedBy = t.value;
      if (t.name === "teaching_action_note") noteText = t.value;
      break;
    case "compare":
      progress[t.name] = t.value;
      if (comparison) {
        comparison = null;
        $("#compare").nextElementSibling?.classList.contains("card") &&
          $("#compare").nextElementSibling.remove();
      }
      break;
  }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "student-picker") {
    selectedId = e.target.value;
    manualEntry = !selectedId;
    reqError = "";
    render();
    return;
  }
  if (e.target.id === "review-issues") checkedIssues = e.target.checked;
  if (e.target.id === "marks") acceptFile(e.target.files[0]);
  if (e.target.id === "use-sample") {
    useSample = e.target.checked;
    render();
  }
});
for (const name of ["dragover", "dragleave", "drop"])
  document.addEventListener(name, (e) => {
    const zone = e.target.closest("#drop");
    if (!zone) return;
    e.preventDefault();
    zone.classList.toggle("dragging", name === "dragover");
    if (name === "drop") acceptFile(e.dataTransfer.files[0]);
  });
document.addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy) return;
  const f = e.target,
    data = Object.fromEntries(new FormData(f));
  for (const k of Object.keys(data)) {
    data[k] = data[k].trim();
    if (!data[k] && k !== "teaching_action_note") {
      f.elements[k].setCustomValidity("Enter a value.");
      f.elements[k].reportValidity();
      return;
    }
  }
  switch (f.id) {
    case "ask":
      ask($("#prompt").value);
      break;
    case "settings": {
      const changed = data.classId !== (page === "assistant" ? chat.classId : who.classId);
      who.name = data.name || who.name;
      who.classId = data.classId;
      meta.class_id = data.classId;
      $("#dialog").close();
      if (changed) {
        draft = "";
        chat = emptyChat();
        if (page === "assistant") setPage("assistant");
        else render();
      } else render();
      $("#shell").classList.remove("menu-open");
      renderNav();
      notify("Workspace updated.");
      break;
    }
    case "analysis":
      if (Number(data.on_track_min) >= Number(data.strong_min)) {
        const section = $(".scoring");
        section.open = true;
        const field = f.elements.strong_min;
        field.setCustomValidity("Choose a value above the On Track cutoff.");
        field.reportValidity();
        return;
      }
      meta = data;
      analyze();
      break;
    case "approval":
      approvedBy = data.approved_by;
      noteText = data.teaching_action_note;
      run(
        () =>
          bridge.call("approve", {
            analysis_id: assessment.id,
            approved_by: approvedBy,
            teaching_action_note: noteText,
            reviewed_issues: checkedIssues,
          }),
        "Saving…",
        () => {
          assessment.approved = true;
          selectedFile = null;
          historyRows = null;
          notify("Saved to approved history.");
        },
      );
      break;
    case "report":
      if (reportMode === "student" && (!assessment || manualEntry)) student = data;
      report();
      break;
    case "compare":
      if (data.prior_assessment_id === data.current_assessment_id) {
        reqError = "Choose two different assessments.";
        comparison = null;
        render();
        break;
      }
      progress = data;
      comparison = null;
      run(
        () => bridge.call("compare", progress),
        "Comparing…",
        (r) => {
          comparison = r;
        },
      );
      break;
  }
});
matchMedia("(max-width:800px)").addEventListener("change", () => {
  $("#shell").classList.remove("menu-open", "collapsed");
  renderNav();
});
bridge.start((config) => {
  online = config.online;
  if (config.name) who.name = config.name;
  if (config.classId) who.classId = config.classId;
  meta.class_id = chat.classId = who.classId;
  chats = (config.recent || []).map((c) => ({ ...emptyChat(), ...c }));
  render();
});
