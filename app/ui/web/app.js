const STAGE_ONE_FIELDS = [
  "Admission No", "Student Name", "Father or Mother Name", "Nationality",
  "Religion", "Caste", "Community Category", "Sex", "Date of Birth",
  "ID Mark 1", "ID Mark 2", "Date of Admission", "Class Admitted",
  "Courses Offered", "Part-I Language", "Medium of Instruction", "Course Duration",
];

const state = {
  currentUser: null,
  view: "dashboard",
  period: "month",
  dateRangeIndex: 0,
  selectedBarIndex: 0,
  selectedDayIndex: 0,
  historyFilter: "All",
  searchQuery: "",
  students: [],
  certificates: [],
  dashboard: null,
  activeStudent: null,
  selectedCertificate: null,
  importBatchId: null,
  importRows: [],
  editingStudentId: null,
  newPhotoDataUrl: "",
};

const roleAccess = {
  administrator: ["dashboard", "students", "processing", "history", "logs", "settings"],
  data_entry: ["dashboard", "students", "import"],
  tc_officer: ["dashboard", "students", "processing", "history"],
  principal: ["dashboard", "students", "history"],
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function text(id, value) {
  const element = document.getElementById(id);
  if (element) element.textContent = value ?? "";
}

function showToast(message) {
  const element = document.getElementById("toast");
  element.textContent = message;
  element.classList.remove("hidden");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => element.classList.add("hidden"), 3000);
}

function displayDate(value) {
  if (!value) return "—";
  const parts = String(value).slice(0, 10).split("-");
  return parts.length === 3 ? `${parts[2]}-${parts[1]}-${parts[0]}` : String(value);
}

async function api(method, payload = {}) {
  try {
    return await window.tcDeskApi.invoke(method, payload);
  } catch (error) {
    showToast(error.message);
    throw error;
  }
}

function activity() {
  if (window.tcDesk) window.tcDesk.activity();
}

function userRole() {
  return state.currentUser?.role || "";
}

function canNavigate(view) {
  return (roleAccess[userRole()] || []).includes(view);
}

function toggleSetupMode() {
  const setup = document.getElementById("setupFormWrap");
  const login = document.getElementById("loginFormWrap");
  const setupMode = !setup.classList.contains("hidden");
  setup.classList.toggle("hidden", setupMode);
  login.classList.toggle("hidden", !setupMode);
  text("authTitle", setupMode ? "Sign in to TC Desk" : "First-Run Setup");
  text(
    "authSub",
    setupMode
      ? "Sign in with your assigned staff account."
      : "Create the initial Administrator account.",
  );
  text("setupToggleBtn", setupMode ? "First-run setup" : "Back to login");
}

function showSetupRequired() {
  document.getElementById("loginFormWrap").classList.add("hidden");
  document.getElementById("setupFormWrap").classList.remove("hidden");
  document.getElementById("setupToggleBtn").classList.add("hidden");
  text("authTitle", "First-Run Setup");
  text("authSub", "Create the initial Administrator account.");
}

async function handleFirstRunSetup() {
  const payload = {
    display_name: document.getElementById("setupName").value.trim(),
    username: document.getElementById("setupUser").value.trim(),
    password: document.getElementById("setupPass").value,
  };
  if (!payload.display_name || !payload.username || payload.password.length < 12) {
    text("loginError", "Enter a name, username, and password with at least 12 characters.");
    document.getElementById("loginError").classList.remove("hidden");
    return;
  }
  try {
    completeLogin(await api("setup", payload));
  } catch {
    // The error is shown by api().
  }
}

async function handleLogin() {
  const payload = {
    username: document.getElementById("loginUsername").value.trim(),
    password: document.getElementById("loginPassword").value,
  };
  const errorBox = document.getElementById("loginError");
  if (!payload.username || !payload.password) {
    text("loginError", "Enter both username and password.");
    errorBox.classList.remove("hidden");
    return;
  }
  try {
    completeLogin(await api("login", payload));
    errorBox.classList.add("hidden");
    document.getElementById("loginPassword").value = "";
  } catch (error) {
    text("loginError", error.message);
    errorBox.classList.remove("hidden");
  }
}

function completeLogin(user) {
  state.currentUser = user;
  document.getElementById("authOverlay").classList.add("hidden");
  text("userAvatarBtn", user.display_name.slice(0, 2).toUpperCase());
  document.getElementById("userAvatarBtn").title = `${user.display_name} — ${user.role_name}`;
  const adminOnly = ["logs", "settings"];
  document.querySelectorAll(".nav-item[data-view]").forEach((button) => {
    button.classList.toggle("hidden", !canNavigate(button.dataset.view));
  });
  document.querySelectorAll(".nav-subitem").forEach((button) => {
    const action = button.getAttribute("onclick") || "";
    button.classList.toggle(
      "hidden",
      (action.includes("history") && !canNavigate("history"))
        || (action.includes("processing") && !canNavigate("processing")),
    );
  });
  document.querySelector(".hero-stripe-bg button[onclick='runBackup()']")
    ?.classList.toggle("hidden", user.role !== "administrator");
  document.getElementById("adminUsersSection")
    ?.classList.toggle("hidden", user.role !== "administrator");
  document.getElementById("addStudentModal")
    .querySelector("#newPhotoInput").disabled = user.role !== "tc_officer";
  document.getElementById("activePhotoInput").disabled = user.role !== "tc_officer";
  navigate(user.role === "principal" ? "history" : "dashboard");
  activity();
}

function onSessionLocked() {
  state.currentUser = null;
  state.activeStudent = null;
  document.getElementById("authOverlay").classList.remove("hidden");
  document.getElementById("loginFormWrap").classList.remove("hidden");
  document.getElementById("setupFormWrap").classList.add("hidden");
  document.getElementById("setupToggleBtn").classList.remove("hidden");
  text("authTitle", "Sign in to TC Desk");
  text("authSub", "Your session was locked after 15 minutes of inactivity.");
  document.getElementById("loginUsername").value = "";
  document.getElementById("loginPassword").value = "";
  showToast("Session locked. Sign in to continue.");
}

async function handleLogout() {
  try {
    await api("logout");
  } catch {
    // A session may already have expired.
  }
  onSessionLocked();
  text("authSub", "Sign in with your assigned staff account.");
}

function toggleSidebar(open) {
  document.getElementById("sidebar").classList.toggle("-translate-x-full", !open);
  document.getElementById("mobileBackdrop").classList.toggle("hidden", !open);
}

async function navigate(view) {
  if (!canNavigate(view)) {
    showToast("Your account is not permitted to open that page.");
    return;
  }
  state.view = view;
  document.querySelectorAll("main > section").forEach((section) => section.classList.add("hidden"));
  document.getElementById(`view-${view}`)?.classList.remove("hidden");
  const titles = {
    dashboard: "Dashboard", students: "Students", import: "Excel Import",
    processing: "TC Processing", history: "Issued History",
    logs: "Activity Logs", settings: "Settings",
  };
  text("pageTitle", titles[view] || "Dashboard");
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
  toggleSidebar(false);
  try {
    if (view === "dashboard") await refreshDashboard();
    if (view === "students") await refreshStudents();
    if (view === "processing") renderTCProcessingView();
    if (view === "history") await refreshHistory();
    if (view === "logs") await refreshLogs();
    if (view === "settings") await refreshSettings();
  } catch {
    // api() already displays backend errors.
  }
}

function toggleGroup(groupId, viewName) {
  const group = document.getElementById(groupId);
  const chevron = document.getElementById(`${groupId}Chevron`);
  const opening = group.classList.contains("hidden");
  group.classList.toggle("hidden", !opening);
  chevron.style.transform = opening ? "rotate(180deg)" : "rotate(0deg)";
  navigate(viewName);
}

function openHistoryWithFilter(filter) {
  state.historyFilter = filter;
  navigate("history").then(() => activateHistoryFilter(filter));
}

function activateHistoryFilter(filter) {
  document.querySelectorAll("#historyFilterPills .filter-pill").forEach((button) => {
    button.classList.toggle("active", button.textContent.trim() === filter);
  });
}

async function setPeriod(period) {
  state.period = period;
  document.querySelectorAll("[data-period]").forEach((button) => {
    button.classList.toggle("active", button.dataset.period === period);
  });
  await refreshDashboard();
}

function cycleDateRange() {
  state.dateRangeIndex = (state.dateRangeIndex + 1) % 2;
  text("dateRangeLabel", state.dateRangeIndex ? "All available records" : "Current period");
  showToast("Dashboard charts use locally stored certificate dates.");
}

async function refreshDashboard() {
  const data = await api("dashboard", { period: state.period });
  state.dashboard = data;
  renderKPIs();
  renderBarChart();
  renderCalendar();
  renderRecentTable();
  renderNotifications(data.pending);
  const coverage = data.students ? 100 : 0;
  text("coverageText", `${coverage}%`);
  text("coverageValue", `${coverage}%`);
  document.querySelector("#view-dashboard .relative circle:last-of-type")
    ?.setAttribute("stroke-dashoffset", String(163.36 * (1 - coverage / 100)));
}

function renderKPIs() {
  const data = state.dashboard;
  if (!data) return;
  text("kpiIssued", Number(data.issued).toLocaleString());
  text("kpiStudents", Number(data.students).toLocaleString());
  text("kpiPending", Number(data.pending).toLocaleString());
  text("kpiImports", Number(data.imports).toLocaleString());
}

function renderBarChart() {
  const values = state.dashboard?.chart || [];
  const max = Math.max(1, ...values.map((item) => item.value));
  const labels = document.getElementById("yAxisLabels");
  labels.innerHTML = [5, 4, 3, 2, 1, 0]
    .map((part) => `<span>${Math.ceil(max * part / 5)}</span>`).join("");
  document.getElementById("barChartContainer").innerHTML = values.map((item, index) => {
    const height = Math.max(2, Math.round(item.value / max * 100));
    return `<button data-action="select-bar" data-index="${index}" class="flex flex-col items-center justify-end h-full group cursor-pointer focus:outline-none">
      <div class="w-full max-w-[44px] flex-1 flex items-end justify-center pb-2.5">
        <div class="bar-col-wrap w-full rounded-t-[10px] rounded-b-[10px] ${index === state.selectedBarIndex ? "bar-active-gray" : "bar-stripe-dark"}" style="height:${height}%"></div>
      </div><span class="text-[11.5px] ${index === state.selectedBarIndex ? "font-bold text-[#161719]" : "font-medium text-[#707278]"}">${esc(item.label)}</span>
    </button>`;
  }).join("");
  const selected = values[state.selectedBarIndex] || values[values.length - 1];
  if (selected) {
    text("selectedBarReadout", `Selected: ${selected.label} — ${selected.value} TCs issued`);
  } else {
    text("selectedBarReadout", "No issued certificates recorded.");
  }
  const descriptions = {
    day: "Issued certificates by hour, based on local records",
    week: "Issued certificates by week, based on local records",
    month: "Issued certificates by month, based on local records",
    year: "Issued certificates by year, based on local records",
  };
  text("chartSubtitle", descriptions[state.period]);
}

function selectBar(index) {
  state.selectedBarIndex = Number(index);
  renderBarChart();
}

function renderCalendar() {
  const days = state.dashboard?.calendar || [];
  const today = new Date();
  text("calMonthLabel", today.toLocaleString(undefined, { month: "long", year: "numeric" }));
  document.getElementById("calendarDaysGrid").innerHTML = days.map((item, index) => `
    <button data-action="select-day" data-index="${index}" class="py-3.5 rounded-2xl flex flex-col items-center justify-center gap-3 cursor-pointer ${index === state.selectedDayIndex ? "bg-[#85878c] text-white shadow-sm" : "hover:bg-[#f5f5f7] text-[#3c3e44]"}">
      <span class="text-[11.5px] font-medium">${esc(item.day)}</span><span class="text-[13.5px] font-semibold">${esc(item.date)}</span>
    </button>`).join("");
  const selected = days[state.selectedDayIndex];
  text("selectedDayNote", selected
    ? `${selected.day}, ${selected.date} · ${selected.count} TC records`
    : "No TC activity recorded.");
}

function selectCalendarDay(index) {
  state.selectedDayIndex = Number(index);
  renderCalendar();
}

function shiftWeek(direction) {
  showToast("The calendar displays the current local activity week.");
}

function badgeClass(status) {
  if (status === "Issued") return "badge-issued";
  if (status === "Pending") return "badge-pending";
  if (status === "Cancelled") return "badge-cancelled";
  return "badge-draft";
}

function tcRows(records) {
  if (!records.length) {
    return '<tr><td colspan="5" class="py-8 text-center text-[#8a8c92] text-[13px]">No matching certificate records found.</td></tr>';
  }
  return records.map((tc) => `
    <tr data-action="open-tc" data-serial="${esc(tc.serial)}" class="hover:bg-[#f8f8fa] transition-colors cursor-pointer">
      <td class="py-3.5 pr-4"><div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-xl bg-[#f0f1f4] text-[#222326] text-[11px] font-bold flex items-center justify-center shrink-0">${esc((tc.course_name || "TC").slice(0, 2).toUpperCase())}</div>
        <div><div class="font-medium text-[#161719]">${esc(tc.course_name)}</div><div class="text-[11.5px] text-[#85878e]">${esc(tc.serial)}</div></div>
      </div></td><td class="py-3.5 pr-4 font-medium text-[#2c2d30]">${esc(tc.student_name)}</td>
      <td class="py-3.5 pr-4 text-[#55575d]">#${esc(tc.admission_number)}</td>
      <td class="py-3.5 pr-4 text-[#55575d]">${esc(displayDate(tc.date))}</td>
      <td class="py-3.5 text-right"><span class="status-badge ${badgeClass(tc.status)}">${esc(tc.status)}</span></td>
    </tr>`).join("");
}

function renderRecentTable() {
  const rows = state.dashboard?.recent || [];
  const query = state.searchQuery.toLowerCase();
  const matches = rows.filter((tc) => !query
    || `${tc.student_name} ${tc.admission_number} ${tc.serial}`.toLowerCase().includes(query));
  document.getElementById("recentTableBody").innerHTML = tcRows(matches);
}

async function refreshHistory() {
  state.certificates = await api("history", { status: state.historyFilter });
  renderHistoryTable();
}

function renderHistoryTable() {
  const query = state.searchQuery.toLowerCase();
  const matches = state.certificates.filter((tc) => !query
    || `${tc.student_name} ${tc.admission_number} ${tc.serial}`.toLowerCase().includes(query));
  document.getElementById("historyTableBody").innerHTML = tcRows(matches);
}

async function filterHistory(status, button) {
  state.historyFilter = status;
  document.querySelectorAll("#historyFilterPills .filter-pill").forEach((item) => item.classList.remove("active"));
  button.classList.add("active");
  await refreshHistory();
}

async function refreshStudents() {
  state.students = await api("students", { query: state.searchQuery });
  renderStudentsTable();
}

function renderStudentsTable() {
  const body = document.getElementById("studentsTableBody");
  const editable = userRole() === "data_entry";
  const canPrepare = ["administrator", "tc_officer"].includes(userRole());
  document.querySelector("#view-students button[onclick='openAddStudentModal()']")
    ?.classList.toggle("hidden", !editable);
  const rows = state.students;
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="7" class="py-8 text-center text-[#8a8c92]">No student records found.</td></tr>';
    return;
  }
  body.innerHTML = rows.map((student) => `
    <tr class="hover:bg-[#f8f8fa]">
      <td class="py-3 pr-4 font-semibold text-[#161719]">${esc(student.admission_number)}</td>
      <td class="py-3 pr-4 font-medium">${esc(student.full_name)}</td>
      <td class="py-3 pr-4 text-[#55575d]">${esc(student.parent_name)}</td>
      <td class="py-3 pr-4 text-[#55575d]">${esc(student.course_name)} <span class="text-[#8a8c92]">(${esc(student.course_duration)})</span></td>
      <td class="py-3 pr-4"><span class="status-badge badge-pending">${esc(student.community_category)}</span></td>
      <td class="py-3 pr-4"><span class="status-badge badge-draft">${esc(student.medium)}</span></td>
      <td class="py-3 text-right whitespace-nowrap">
        ${editable ? `<button data-action="edit-student" data-id="${student.id}" class="text-[12px] font-semibold text-[#161719] hover:underline cursor-pointer mr-2">Edit</button>` : ""}
        ${canPrepare ? `<button data-action="prepare-tc" data-admission="${esc(student.admission_number)}" class="text-[12px] font-semibold text-[#161719] hover:underline cursor-pointer">Generate TC</button>` : ""}
      </td>
    </tr>`).join("");
}

function renderLogs() {
  document.getElementById("activityLogsList").innerHTML = state.logs?.map((row) => `
    <div class="py-3 flex flex-wrap items-center justify-between gap-2">
      <div><div class="font-medium text-[#161719]">${esc(row.event)} · ${esc(row.details)}</div><div class="text-[11.5px] text-[#85878e]">Actor: ${esc(row.actor)}</div></div>
      <span class="text-[11.5px] text-[#7c7e85] bg-[#f4f5f7] px-2.5 py-1 rounded-full">${esc(row.time)}</span>
    </div>`).join("") || '<div class="py-6 text-center text-[#8a8c92]">No activity logged.</div>';
}

async function refreshLogs() {
  state.logs = await api("logs");
  renderLogs();
}

async function renderNotifications() {
  if (!canNavigate("history")) {
    text("notifCountBadge", "0");
    document.getElementById("notifDot").classList.add("hidden");
    document.getElementById("notifList").innerHTML =
      '<div class="py-3 text-center text-[#8a8c92]">No certificate notifications.</div>';
    return;
  }
  const pending = await api("history", { status: "Pending" });
  text("notifCountBadge", pending.length);
  document.getElementById("notifDot").classList.toggle("hidden", pending.length === 0);
  document.getElementById("notifList").innerHTML = pending.length
    ? pending.slice(0, 8).map((tc) => `
      <button data-action="open-tc" data-serial="${esc(tc.serial)}" class="block w-full p-2.5 rounded-xl bg-[#f6f6f8] text-left hover:bg-[#ededf0]">
        <div class="font-semibold text-[#161719]">${esc(tc.student_name)} (${esc(tc.admission_number)})</div>
        <div class="text-[11px] text-[#6e7075]">${esc(tc.serial)} awaiting approval</div>
      </button>`).join("")
    : '<div class="py-3 text-center text-[#8a8c92]">All certificates reviewed.</div>';
}

function toggleNotifications() {
  const popover = document.getElementById("notifPopover");
  popover.classList.toggle("hidden");
  if (!popover.classList.contains("hidden")) renderNotifications();
}

async function handleGlobalSearch(value) {
  state.searchQuery = value.trim();
  if (state.view === "students") await refreshStudents();
  if (state.view === "history") await refreshHistory();
  if (state.view === "dashboard") renderRecentTable();
}

async function refreshTable() {
  await refreshDashboard();
  const button = document.getElementById("refreshTableBtn");
  button.classList.add("spin-once");
  setTimeout(() => button.classList.remove("spin-once"), 560);
  showToast("Dashboard refreshed from local records.");
}

function communityDisplay(category) {
  const labels = {
    OC: "OC / General", BC: "Backward Class (BC)", MBC: "Most Backward Class (MBC)",
    SC: "Adi Dravidar (SC)", ST: "Scheduled Tribe (ST)",
    DNT: "Denotified Tribes (DNT)", CONVERTED: "Converted from SC",
  };
  return { flag: category === "OC" ? "NO" : "YES", label: labels[category] || category };
}

function renderTCProcessingView() {
  const student = state.activeStudent;
  if (!student) {
    text("studentSnapshotBox", "Retrieve a student by Admission No to prepare a certificate.");
    text("prevSerial", "Assigned on submission");
    text("prevAdm", "—");
    return;
  }
  const community = communityDisplay(student.community_category);
  document.getElementById("studentSnapshotBox").innerHTML = `
    <div class="flex justify-between gap-2"><span class="text-[#6e7075]">Student</span><strong>${esc(student.full_name)} (${esc(student.admission_number)})</strong></div>
    <div class="flex justify-between gap-2"><span class="text-[#6e7075]">Parent</span><strong>${esc(student.parent_name)}</strong></div>
    <div class="flex justify-between gap-2"><span class="text-[#6e7075]">DOB</span><strong>${esc(displayDate(student.date_of_birth))}</strong></div>
    <div class="flex justify-between gap-2"><span class="text-[#6e7075]">Community</span><strong>${community.flag} — ${esc(community.label)}</strong></div>
    <div class="flex justify-between gap-2"><span class="text-[#6e7075]">Programme</span><strong>${esc(student.course_name)} (${esc(student.medium)})</strong></div>`;
  text("prevSerial", "Assigned on submission");
  text("prevAdm", student.admission_number);
  text("prevPhotoBox", "Photo");
  if (student.photo_path) {
    const image = document.createElement("img");
    image.src = `file:///${student.photo_path.replaceAll("\\", "/")}`;
    image.alt = "Student";
    image.className = "w-full h-full object-cover";
    const photo = document.getElementById("prevPhotoBox");
    photo.replaceChildren(image);
  }
  text("prevName", student.full_name);
  text("prevParent", student.parent_name);
  text("prevNRC", [student.nationality, student.religion, student.caste].filter(Boolean).join(" - "));
  text("prevCommunity", `${community.flag} — ${community.label}`);
  text("prevSex", student.sex);
  text("prevDob", displayDate(student.date_of_birth));
  text("prevMarks", `1) ${student.id_mark_1} · 2) ${student.id_mark_2}`);
  text("prevAdmDate", `${displayDate(student.date_of_admission)} · Class ${student.class_admitted}`);
  text("prevCourseLeave", `${document.getElementById("tcLeavingClass").value} · ${student.course_name}`);
  text("prevLangMed", `${student.part_i_language} · ${student.medium}`);
  text("prevDuration", student.course_duration);
  text("prevTblYear", student.course_duration);
  text("prevTblClass", document.getElementById("tcLeavingClass").value);
  text("prevTblLang", student.part_i_language);
  text("prevTblMed", student.medium);
  syncTCPreview();
}

async function lookupStudentForTC() {
  const admission = document.getElementById("tcLookupInput").value.trim();
  if (!admission) {
    showToast("Enter an Admission No.");
    return;
  }
  try {
    state.activeStudent = await api("student", { admission_number: admission });
    document.getElementById("tcLookupInput").value = state.activeStudent.admission_number;
    renderTCProcessingView();
    showToast(`Retrieved ${state.activeStudent.full_name}.`);
  } catch {
    state.activeStudent = null;
    renderTCProcessingView();
  }
}

async function prepareTCFromStudent(admission) {
  try {
    state.activeStudent = await api("student", { admission_number: admission });
    document.getElementById("tcLookupInput").value = admission;
    navigate("processing");
  } catch {
    // api() already displays backend errors.
  }
}

function syncTCPreview() {
  const student = state.activeStudent;
  if (!student) return;
  text("prevCourseLeave", `${document.getElementById("tcLeavingClass").value} · ${student.course_name}`);
  text("prevFees", document.getElementById("tcFeesPaid").value);
  text("prevSchol", document.getElementById("tcScholarship").value);
  text("prevMed", document.getElementById("tcMedical").value);
  text("prevDateLeave", displayDate(document.getElementById("tcDateLeaving").value));
  text("prevConduct", document.getElementById("tcConduct").value);
  text("prevAppDate", displayDate(document.getElementById("tcAppDate").value));
  text("prevIssueDate", displayDate(document.getElementById("tcIssueDate").value));
  text("prevTblClass", document.getElementById("tcLeavingClass").value);
}

async function submitNewTC() {
  if (!state.activeStudent) {
    showToast("Retrieve a student record first.");
    return;
  }
  const details = {
    class_at_leaving: document.getElementById("tcLeavingClass").value,
    fees_paid: document.getElementById("tcFeesPaid").value,
    scholarship: document.getElementById("tcScholarship").value,
    medical_inspection: document.getElementById("tcMedical").value,
    date_of_leaving: document.getElementById("tcDateLeaving").value,
    conduct: document.getElementById("tcConduct").value,
    application_date: document.getElementById("tcAppDate").value,
    issue_date: document.getElementById("tcIssueDate").value,
  };
  try {
    const result = await api("prepare_tc", {
      admission_number: state.activeStudent.admission_number,
      details,
    });
    showToast(`${result.serial} submitted for Principal approval.`);
    state.historyFilter = "All";
    await navigate("history");
  } catch {
    // api() already displays backend errors.
  }
}

function openTCModal(serial) {
  const record = [...state.certificates, ...(state.dashboard?.recent || [])]
    .find((item) => item.serial === serial);
  if (!record) {
    api("history", { status: "All" }).then((rows) => {
      state.certificates = rows;
      const match = rows.find((item) => item.serial === serial);
      if (match) displayTCModal(match);
    });
    return;
  }
  displayTCModal(record);
}

function displayTCModal(record) {
  state.selectedCertificate = record;
  text("modalSerial", record.serial);
  text("modalStudent", record.student_name);
  const details = [
    ["Admission No", record.admission_number],
    ["Course", record.course_name],
    ["Class at Leaving", record.class_at_leaving],
    ["Fees Paid", record.fees_paid],
    ["Conduct", record.conduct],
    ["Issue Date", displayDate(record.date)],
    ["Status", record.status],
  ];
  document.getElementById("modalDetails").innerHTML = details.map(([label, value]) => `
    <div class="flex justify-between gap-3"><span class="text-[#6e7075]">${esc(label)}</span><strong>${esc(value)}</strong></div>`).join("")
    + (record.cancellation_reason
      ? `<div class="pt-2 border-t border-[#e5e6ea] text-[12px] text-[#b42318]">Reason: ${esc(record.cancellation_reason)}</div>`
      : "");
  const actions = [];
  if (userRole() === "principal" && record.status === "Pending") {
    actions.push('<button data-action="issue-tc" class="px-4 py-2 rounded-full bg-[#1d1e20] text-white text-[12px] font-semibold cursor-pointer">Approve &amp; Issue</button>');
    actions.push('<button data-action="cancel-tc" class="px-4 py-2 rounded-full bg-[#fbeae9] text-[#b42318] text-[12px] font-semibold cursor-pointer">Cancel TC</button>');
  }
  if (userRole() === "tc_officer" && record.status === "Issued") {
    actions.push('<button data-action="export-tc" class="px-4 py-2 rounded-full bg-[#1d1e20] text-white text-[12px] font-semibold cursor-pointer">Export PDF</button>');
  }
  document.getElementById("modalActions").innerHTML = actions.join("");
  document.getElementById("tcModal").classList.remove("hidden");
}

function closeTCModal() {
  document.getElementById("tcModal").classList.add("hidden");
}

async function updateTCStatus(serial, status) {
  const reason = status === "Cancelled" ? window.prompt("Enter the reason for cancellation:") : "";
  if (status === "Cancelled" && !reason?.trim()) {
    showToast("A cancellation reason is required.");
    return;
  }
  try {
    await api("update_tc", { serial, status, reason: reason || "" });
    closeTCModal();
    await refreshHistory();
    await refreshDashboard();
    showToast(`${serial} marked ${status}.`);
  } catch {
    // api() already displays backend errors.
  }
}

async function exportTC(serial) {
  try {
    const result = await api("export_tc", { serial });
    closeTCModal();
    showToast(`PDF exported: ${result.pdf_path}`);
    await refreshHistory();
  } catch {
    // api() already displays backend errors.
  }
}

function handleNewPhotoUpload(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  if (!["image/jpeg", "image/png"].includes(file.type)) {
    showToast("Choose a JPG or PNG photo.");
    event.target.value = "";
    return;
  }
  const reader = new FileReader();
  reader.onload = () => {
    state.newPhotoDataUrl = reader.result;
    document.getElementById("newPhotoPreview").innerHTML = `<img src="${esc(reader.result)}" alt="Preview" class="w-full h-full object-cover" />`;
  };
  reader.readAsDataURL(file);
}

async function handleActivePhotoUpload(event) {
  const file = event.target.files?.[0];
  if (!file || !state.activeStudent) return;
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      await api("upload_photo", {
        admission_number: state.activeStudent.admission_number,
        data_url: reader.result,
      });
      state.activeStudent = await api("student", {
        admission_number: state.activeStudent.admission_number,
      });
      renderTCProcessingView();
      showToast("Student photo saved locally.");
    } catch {
      // api() already displays backend errors.
    }
  };
  reader.readAsDataURL(file);
}

function clearStudentForm() {
  state.editingStudentId = null;
  state.newPhotoDataUrl = "";
  ["newAdm", "newName", "newParent", "newNationality", "newReligion", "newCaste",
    "newDob", "newIdMark1", "newIdMark2", "newAdmDate", "newCourse", "newPart1",
    "newDuration"].forEach((id) => { document.getElementById(id).value = ""; });
  document.getElementById("newCommCat").value = "BC";
  document.getElementById("newSex").value = "FEMALE";
  document.getElementById("newAdmittedClass").value = "I";
  document.getElementById("newMedium").value = "ENGLISH";
  document.getElementById("newPhotoInput").value = "";
  document.getElementById("newPhotoPreview").innerHTML = "No<br/>Photo";
  text("newStudentModalTitle", "Add Student Master Record (Stage 1)");
}

function openAddStudentModal() {
  if (userRole() !== "data_entry") {
    showToast("Only Data Entry Staff can add or edit student records.");
    return;
  }
  clearStudentForm();
  document.getElementById("addStudentModal").classList.remove("hidden");
}

function closeAddStudentModal() {
  document.getElementById("addStudentModal").classList.add("hidden");
}

function editStudent(studentId) {
  const student = state.students.find((item) => item.id === Number(studentId));
  if (!student) return;
  clearStudentForm();
  state.editingStudentId = student.id;
  const fields = {
    newAdm: student.admission_number, newName: student.full_name,
    newParent: student.parent_name, newNationality: student.nationality,
    newReligion: student.religion, newCaste: student.caste,
    newCommCat: student.community_category, newSex: student.sex,
    newDob: student.date_of_birth, newIdMark1: student.id_mark_1,
    newIdMark2: student.id_mark_2, newAdmDate: student.date_of_admission,
    newAdmittedClass: student.class_admitted, newCourse: student.course_name,
    newPart1: student.part_i_language, newMedium: student.medium,
    newDuration: student.course_duration,
  };
  Object.entries(fields).forEach(([id, value]) => {
    document.getElementById(id).value = value || "";
  });
  text("newStudentModalTitle", "Edit Student Master Record (Stage 1)");
  document.getElementById("addStudentModal").classList.remove("hidden");
}

async function saveNewStudent() {
  const payload = {
    student_id: state.editingStudentId,
    admission_number: document.getElementById("newAdm").value.trim(),
    full_name: document.getElementById("newName").value.trim(),
    parent_name: document.getElementById("newParent").value.trim(),
    nationality: document.getElementById("newNationality").value.trim(),
    religion: document.getElementById("newReligion").value.trim(),
    caste: document.getElementById("newCaste").value.trim(),
    community_category: document.getElementById("newCommCat").value,
    sex: document.getElementById("newSex").value,
    date_of_birth: document.getElementById("newDob").value,
    id_mark_1: document.getElementById("newIdMark1").value.trim(),
    id_mark_2: document.getElementById("newIdMark2").value.trim(),
    date_of_admission: document.getElementById("newAdmDate").value,
    class_admitted: document.getElementById("newAdmittedClass").value,
    course_name: document.getElementById("newCourse").value.trim(),
    part_i_language: document.getElementById("newPart1").value.trim(),
    medium: document.getElementById("newMedium").value,
    course_duration: document.getElementById("newDuration").value.trim(),
  };
  try {
    const result = await api("save_student", payload);
    const admission = result.admission_number;
    if (state.newPhotoDataUrl && userRole() === "tc_officer") {
      await api("upload_photo", { admission_number: admission, data_url: state.newPhotoDataUrl });
    }
    closeAddStudentModal();
    await refreshStudents();
    await refreshDashboard();
    showToast(`Saved ${admission}.`);
  } catch {
    // api() already displays backend errors.
  }
}

async function downloadExcelTemplate() {
  const path = await new Promise((resolve) => window.tcDesk.choose_template_export(resolve));
  if (path) showToast(`Import template saved to ${path}`);
}

async function selectExcelImport() {
  if (userRole() !== "data_entry") {
    showToast("Only Data Entry Staff can import student records.");
    return;
  }
  const path = await new Promise((resolve) => window.tcDesk.choose_import_file(resolve));
  if (!path) return;
  try {
    const result = await api("validate_import", { path });
    state.importBatchId = result.batch_id;
    state.importRows = result.rows;
    text("importFileName", path.split(/[\\/]/).pop());
    renderImportPreview();
    showToast("Workbook validation complete.");
  } catch {
    // api() already displays backend errors.
  }
}

function renderImportPreview() {
  const valid = state.importRows.filter((row) => row.errors.length === 0).length;
  const invalid = state.importRows.length - valid;
  text("importRowCount", state.importRows.length);
  text("importValidCount", valid);
  text("importInvalidCount", invalid);
  const body = document.getElementById("importPreviewEmpty").parentElement;
  body.innerHTML = state.importRows.length
    ? state.importRows.map((row) => `<tr>
      <td class="py-2.5 pr-3">${row.row}</td><td class="py-2.5 pr-3 font-medium">${esc(row.admission_number)}</td>
      <td class="py-2.5 pr-3">${esc(row.student_name)}</td><td class="py-2.5 pr-3">${esc(row.community)}</td>
      <td class="py-2.5"><span class="status-badge ${row.errors.length ? "badge-cancelled" : "badge-issued"}">${esc(row.errors.join(" ") || "Ready")}</span></td>
    </tr>`).join("")
    : '<tr><td colspan="5" class="py-8 text-center text-[#8a8c92]">The selected workbook has no student rows.</td></tr>';
  const commit = document.querySelector("#view-import button[onclick='commitValidImport()']");
  if (commit) commit.disabled = valid === 0;
}

async function commitValidImport() {
  if (!state.importBatchId) {
    showToast("Validate a workbook before importing.");
    return;
  }
  try {
    const result = await api("commit_import", { batch_id: state.importBatchId });
    showToast(`${result.imported} student records imported.`);
    state.importBatchId = null;
    state.importRows = [];
    renderImportPreview();
    await refreshDashboard();
  } catch {
    // api() already displays backend errors.
  }
}

async function runBackup() {
  try {
    const result = await api("backup");
    text("backupStatusText", `Saved local SQLite snapshot: ${new Date().toLocaleString()}`);
    showToast(`Local backup saved: ${result.path}`);
  } catch {
    // api() already displays backend errors.
  }
}

async function refreshSettings() {
  const settings = await api("settings");
  document.getElementById("settingSerial").value = settings.next_tc_serial || "";
  document.getElementById("settingYear").value = settings.active_academic_year || "";
  document.getElementById("settingTpl").value = settings.template_path || "";
  await refreshUsers();
}

async function saveSettings() {
  try {
    await api("save_settings", {
      next_tc_serial: document.getElementById("settingSerial").value.trim(),
      active_academic_year: document.getElementById("settingYear").value.trim(),
      template_path: document.getElementById("settingTpl").value.trim(),
    });
    showToast("Settings saved.");
  } catch {
    // api() already displays backend errors.
  }
}

async function createUser() {
  try {
    await api("create_user", {
      display_name: document.getElementById("newUserName").value.trim(),
      username: document.getElementById("newUsername").value.trim(),
      password: document.getElementById("newUserPassword").value,
      role: document.getElementById("newUserRole").value,
    });
    ["newUserName", "newUsername", "newUserPassword"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    showToast("User account created.");
    await refreshUsers();
  } catch {
    // api() already displays backend errors.
  }
}

async function refreshUsers() {
  if (userRole() !== "administrator") return;
  const users = await api("users");
  document.getElementById("userAccountsList").innerHTML = users.map((user) => `
    <div class="py-3 flex items-center justify-between gap-3">
      <div><div class="font-medium">${esc(user.display_name)} · ${esc(user.username)}</div>
        <div class="text-[11.5px] text-[#85878e]">${esc(user.role_name)} · ${user.is_active ? "Active" : "Inactive"}</div></div>
      ${user.id === state.currentUser.id ? "" : `<button data-action="toggle-user" data-id="${user.id}" data-active="${!user.is_active}" class="text-[12px] font-semibold hover:underline">${user.is_active ? "Deactivate" : "Activate"}</button>`}
    </div>`).join("");
}

async function toggleUser(userId, active) {
  try {
    await api("set_user_active", { target_id: Number(userId), active: active === "true" });
    await refreshUsers();
  } catch {
    // api() already displays backend errors.
  }
}

async function chooseTemplate() {
  try {
    const settings = await api("choose_template");
    document.getElementById("settingTpl").value = settings.template_path || "";
  } catch {
    // api() already displays backend errors.
  }
}

function handleAction(event) {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  if (action === "open-tc") openTCModal(target.dataset.serial);
  if (action === "prepare-tc") prepareTCFromStudent(target.dataset.admission);
  if (action === "edit-student") editStudent(target.dataset.id);
  if (action === "select-bar") selectBar(target.dataset.index);
  if (action === "select-day") selectCalendarDay(target.dataset.index);
  if (action === "issue-tc") updateTCStatus(state.selectedCertificate.serial, "Issued");
  if (action === "cancel-tc") updateTCStatus(state.selectedCertificate.serial, "Cancelled");
  if (action === "export-tc") exportTC(state.selectedCertificate.serial);
  if (action === "toggle-user") toggleUser(target.dataset.id, target.dataset.active);
}

async function init() {
  document.addEventListener("click", handleAction);
  document.addEventListener("click", activity);
  document.addEventListener("keydown", activity);
  document.addEventListener("input", activity);
  document.getElementById("newPhotoInput").disabled = true;
  document.getElementById("activePhotoInput").disabled = true;
  document.getElementById("adminUsersSection").classList.add("hidden");
  document.getElementById("authOverlay").addEventListener("click", (event) => {
    if (!event.target.closest("input, button")) activity();
  });
  try {
    const result = await api("initialize");
    if (result.setup_required) showSetupRequired();
    else {
      document.getElementById("loginUsername").focus();
      await initRoleBadges();
    }
  } catch {
    text("authSub", "The local database could not be initialized.");
  }
}

async function initRoleBadges() {
  const roles = await api("initialize");
  document.querySelectorAll("#loginFormWrap button[type='button']").forEach((button, index) => {
    const key = ["administrator", "data_entry", "tc_officer", "principal"][index];
    const name = roles.roles[key];
    if (name) button.setAttribute("title", name);
  });
}

function initializeChannel() {
  new QWebChannel(qt.webChannelTransport, (channel) => {
    window.tcDesk = channel.objects.tcDesk;
    init();
  });
}

window.addEventListener("DOMContentLoaded", initializeChannel);
