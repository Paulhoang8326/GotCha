"use strict";

const MAX_TEXT_LENGTH = 30_000;
const MAX_LINES = 100;
const MAX_LINE_LENGTH = 6_000;
const BYTES_PER_MIB = 1024 * 1024;
const MAX_FILE_SIZE = 4 * BYTES_PER_MIB;
const MAX_TOTAL_SIZE = 10 * BYTES_PER_MIB;
const REQUEST_TIMEOUT = 75_000;

const samples = {
  recipient: [
    "Người mua: Mình đang đối chiếu thông tin chuyển khoản cho đơn đặt nội thất.",
    "Bạn: Tên người nhận có giống trên đơn đã chốt không?",
    "Người mua: Một người liên hệ riêng đề nghị mình chuyển sang người nhận khác. Cửa hàng chưa xác nhận thay đổi này.",
    "Bạn: Bạn đã kiểm tra được thông tin nào trong đơn?",
  ],
  confirmed: [
    "Khách: Mình tự mở lại thông tin đơn giao sách và xem hình thức thanh toán.",
    "Bạn: Bạn có đối chiếu với đơn đặt trước đó không?",
    "Khách: Có. Số tiền và tên người bán trùng với đơn đã chốt. Ứng dụng vẫn ghi thanh toán khi nhận hàng.",
    "Bạn: Mình đã hiểu phần đối chiếu bạn vừa làm.",
  ],
  incomplete: [
    "Người mua: Mình thấy một thông báo nhắc tới tiền cọc, nhưng chỉ đọc được tiêu đề.",
    "Bạn: Bạn có biết thông báo liên quan đến đơn nào không?",
    "Người mua: Chưa. Mình chưa thấy tên người gửi và cũng chưa mở được nội dung.",
  ],
};

const risks = {
  pause: ["Tạm dừng chuyển tiền", "Cuộc trò chuyện có dấu hiệu cần kiểm tra trước khi bạn thanh toán hoặc chia sẻ thông tin."],
  verify: ["Cần xác minh thêm", "Hãy xác minh người liên hệ và yêu cầu của họ qua một đầu mối chính thức bạn đã biết."],
  no_indicators_found: ["Chưa thấy dấu hiệu rõ", "Kết quả chỉ dựa trên phần hội thoại bạn gửi. Hãy đối chiếu thông tin trước khi chuyển tiền."],
  insufficient_context: ["Chưa đủ bối cảnh", "Thêm các tin nhắn liên quan, đặc biệt là phần nói về yêu cầu thanh toán hoặc xác thực."],
};

const phases = {
  contact: "Bắt đầu liên hệ",
  context: "Bối cảnh",
  pressure: "Tạo áp lực",
  sensitive_request: "Yêu cầu thông tin riêng tư",
  payment_request: "Yêu cầu thanh toán",
  verification: "Xác minh thông tin",
  other: "Trao đổi liên quan",
};

const statuses = {
  requested: "Được yêu cầu",
  reported: "Theo lời kể",
  unclear: "Chưa rõ",
};

const signalNames = {
  payment_request: "Yêu cầu thanh toán",
  urgency: "Thúc giục hành động",
  secrecy: "Yêu cầu giữ kín",
  otp_request: "Yêu cầu mã xác thực",
  recipient_change: "Thay đổi người nhận tiền",
  identity_claim: "Tự xưng danh tính",
  upfront_fee: "Yêu cầu nộp phí trước",
  unverified_channel: "Kênh chưa được xác minh",
};

const get = (id) => document.getElementById(id);
const tabNames = ["text", "image", "file"];
const tabs = tabNames.map((name) => get(`tab-${name}`));
const transcript = get("transcript");
const primary = get("primary-action");
const primaryLabel = get("primary-label");
const primarySpinner = primary.querySelector(".button-spinner");
const clearButton = get("clear-input");
const resultCard = get("result-card");
const resultContent = get("result-content");
const resultTitle = get("result-title");
const sampleButtons = [...document.querySelectorAll(".sample-button")];
const chooseButtons = [...document.querySelectorAll(".choose-file")];
const numberFormat = new Intl.NumberFormat("vi-VN");

const uploadOptions = {
  image: { limit: 4, extensions: ["png", "jpg", "jpeg", "webp"] },
  file: { limit: 1, extensions: ["pdf", "txt", "csv", "json"] },
};
const selected = { image: [], file: [] };

let activeTab = "text";
let currentRequest = null;
let resultState = "empty";

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (typeof text === "string") element.textContent = text;
  return element;
}

function announce(message) {
  get("status-announcement").textContent = message;
}

function showInputError(message = "") {
  const alert = get("input-error");
  alert.textContent = message;
  alert.hidden = !message;
}

function showResult(state) {
  resultState = state;
  ["empty", "loading", "error", "content"].forEach((name) => {
    get(`result-${name}`).hidden = name !== state;
  });
  resultCard.setAttribute("aria-busy", String(state === "loading"));
  if (state !== "content") resultContent.replaceChildren();
}

function nonblankLines(value) {
  return value.split(/\r\n|\n|\r/).filter((line) => line.trim());
}

function refreshControls() {
  const busy = Boolean(currentRequest);
  const lines = nonblankLines(transcript.value).length;
  const files = selected[activeTab]?.length ?? 0;
  get("text-count").textContent = `${numberFormat.format(lines)} dòng · ${numberFormat.format(transcript.value.length)} / 30.000 ký tự`;
  const idleText = { text: "Phân tích hội thoại", image: "Trích xuất từ ảnh", file: "Đọc nội dung tệp" };
  const busyText = { analyze: "Đang phân tích…", transcribe: "Đang đọc nội dung…" };
  primaryLabel.textContent = busy ? busyText[currentRequest.kind] : idleText[activeTab];
  primary.disabled = busy || (activeTab === "text" ? !lines : !files);
  primarySpinner.hidden = !busy;
  get("replace-hint").hidden = activeTab === "text" || !files || !lines;
  primary.setAttribute("aria-busy", String(busy));
  clearButton.disabled = !busy && !transcript.value && !selected.image.length && !selected.file.length && resultState === "empty";
  transcript.readOnly = busy;
  [...sampleButtons, ...chooseButtons, ...document.querySelectorAll(".remove-file")].forEach((button) => {
    button.disabled = busy;
  });
}

function setTab(name, moveFocus = false) {
  activeTab = name;
  tabNames.forEach((tabName) => {
    const active = tabName === name;
    const tab = get(`tab-${tabName}`);
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    get(`panel-${tabName}`).hidden = !active;
    if (active && moveFocus) tab.focus();
  });
  showInputError();
  refreshControls();
}

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => setTab(tabNames[index]));
  tab.addEventListener("keydown", (event) => {
    const previous = (index + tabs.length - 1) % tabs.length;
    const next = (index + 1) % tabs.length;
    const targets = { ArrowLeft: previous, ArrowRight: next, Home: 0, End: tabs.length - 1 };
    if (!Object.hasOwn(targets, event.key)) return;
    event.preventDefault();
    setTab(tabNames[targets[event.key]], true);
  });
});

transcript.addEventListener("input", () => {
  showInputError();
  showResult("empty");
  refreshControls();
});

sampleButtons.forEach((button) => {
  button.addEventListener("click", () => {
    transcript.value = samples[button.dataset.sample].join("\n");
    get("review-notice").hidden = true;
    showInputError();
    showResult("empty");
    refreshControls();
    announce("Đã thêm hội thoại mẫu. Chọn Phân tích hội thoại để xem kết quả.");
  });
});

function renderFiles(type) {
  const list = get(`files-${type}`);
  const entries = selected[type].map((file, index) => {
    const row = make("li");
    const name = make("span", "file-name", file.name);
    name.title = file.name;
    const size = file.size >= BYTES_PER_MIB ? `${(file.size / BYTES_PER_MIB).toFixed(1)} MiB` : `${Math.max(1, Math.round(file.size / 1024))} KiB`;
    const remove = make("button", "quiet-button remove-file", "Bỏ");
    remove.type = "button";
    remove.setAttribute("aria-label", `Bỏ ${file.name}`);
    remove.addEventListener("click", () => {
      selected[type].splice(index, 1);
      renderFiles(type);
      showInputError();
      refreshControls();
      const remainingButtons = list.querySelectorAll(".remove-file");
      const nextFocus = remainingButtons[Math.min(index, remainingButtons.length - 1)] ?? chooseButtons.find((button) => button.dataset.upload === type);
      nextFocus.focus();
      announce("Đã bỏ tệp đã chọn.");
    });
    row.append(name, make("span", "file-size", size), remove);
    return row;
  });
  list.replaceChildren(...entries);
  list.hidden = !entries.length;
}

function addFiles(type, files) {
  if (currentRequest || !files.length) return;
  const options = uploadOptions[type];
  if (files.length > options.limit) {
    showInputError(type === "image" ? "Chọn tối đa 4 ảnh mỗi lần." : "Chọn một tệp mỗi lần.");
    return;
  }
  if (files.some((file) => {
    const dot = file.name.lastIndexOf(".");
    return dot < 1 || !options.extensions.includes(file.name.slice(dot + 1).toLowerCase());
  })) {
    showInputError(type === "image" ? "Chọn ảnh PNG, JPG hoặc WebP." : "Chọn tệp PDF, TXT, CSV hoặc JSON.");
    return;
  }
  if (files.some((file) => !file.size || file.size > MAX_FILE_SIZE)) {
    showInputError("Mỗi tệp cần có nội dung và dung lượng tối đa 4 MiB.");
    return;
  }

  const next = type === "file" ? files : [...selected[type], ...files];
  if (next.length > options.limit) {
    showInputError("Chọn tối đa 4 ảnh. Bạn có thể bỏ ảnh đã chọn để thêm ảnh khác.");
    return;
  }
  if (next.reduce((total, file) => total + file.size, 0) > MAX_TOTAL_SIZE) {
    showInputError("Tổng dung lượng các ảnh không được vượt quá 10 MiB.");
    return;
  }
  selected[type] = next;
  showInputError();
  renderFiles(type);
  refreshControls();
  announce(`Đã chọn ${next.length} ${type === "image" ? "ảnh" : "tệp"}.`);
}

function hasFiles(event) {
  return Array.from(event.dataTransfer?.types ?? []).includes("Files");
}

// Prevent the browser from navigating away when a file misses a drop zone.
document.addEventListener("dragover", (event) => {
  if (hasFiles(event)) event.preventDefault();
});
document.addEventListener("drop", (event) => {
  if (hasFiles(event)) event.preventDefault();
});

chooseButtons.forEach((button) => {
  const type = button.dataset.upload;
  const input = get(`input-${type}`);
  const zone = get(`drop-${type}`);
  button.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    addFiles(type, [...input.files]);
    input.value = "";
  });
  zone.addEventListener("dragover", (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = currentRequest ? "none" : "copy";
    zone.classList.toggle("is-dragging", !currentRequest);
  });
  zone.addEventListener("dragleave", (event) => {
    if (!(event.relatedTarget instanceof Node) || !zone.contains(event.relatedTarget)) zone.classList.remove("is-dragging");
  });
  zone.addEventListener("drop", (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    zone.classList.remove("is-dragging");
    addFiles(type, [...event.dataTransfer.files]);
  });
});

function validateTranscript(value) {
  const lines = nonblankLines(value);
  if (!lines.length) return "Hãy thêm nội dung hội thoại.";
  if (value.length > MAX_TEXT_LENGTH) return "Nội dung không được vượt quá 30.000 ký tự.";
  if (lines.length > MAX_LINES) return "Hãy giữ tối đa 100 dòng tin nhắn liên quan nhất.";
  if (lines.some((line) => line.length > MAX_LINE_LENGTH)) return "Một dòng quá dài. Hãy tách các tin nhắn thành từng dòng dưới 6.000 ký tự.";
  return "";
}

function beginRequest(kind) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
  currentRequest = { kind, controller, timeout };
  refreshControls();
  return currentRequest;
}

function finishRequest(request) {
  window.clearTimeout(request.timeout);
  if (currentRequest === request) {
    currentRequest = null;
    refreshControls();
  }
}

async function postJson(path, data, signal) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(data),
      signal,
    });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Chưa kết nối được với máy chủ. Kiểm tra mạng rồi thử lại.");
  }

  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    if (error.name === "AbortError") throw error;
  }
  if (!response.ok) {
    const message = payload?.detail?.message;
    if (typeof message === "string" && message.trim()) throw new Error(message);
    const known = {
      413: "Tệp vượt quá dung lượng cho phép. Hãy chọn tệp nhỏ hơn.",
      422: "Nội dung chưa đúng định dạng hoặc vượt giới hạn. Hãy kiểm tra rồi thử lại.",
      502: "Chưa nhận được kết quả hợp lệ. Bạn có thể thử lại.",
      503: "Dịch vụ tạm thời chưa sẵn sàng. Hãy thử lại sau.",
    };
    throw new Error(known[response.status] ?? "Máy chủ chưa xử lý được yêu cầu. Hãy thử lại.");
  }
  if (!payload || typeof payload !== "object") throw new Error("Phản hồi chưa đúng định dạng. Hãy thử lại.");
  return payload;
}

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      const value = String(reader.result);
      const comma = value.indexOf(",");
      if (comma < 0 || !value.slice(comma + 1)) {
        reject(new Error("Không đọc được nội dung tệp đã chọn."));
        return;
      }
      resolve({ name: file.name, data: value.slice(comma + 1) });
    });
    reader.addEventListener("error", () => reject(new Error("Không đọc được tệp đã chọn. Hãy chọn lại tệp.")));
    reader.addEventListener("abort", () => reject(new Error("Việc đọc tệp đã bị gián đoạn.")));
    reader.readAsDataURL(file);
  });
}

function requestError(error) {
  if (error.name === "AbortError") return "Hết thời gian chờ phản hồi. Bạn có thể thử lại.";
  return error.message || "Yêu cầu chưa hoàn tất. Hãy thử lại.";
}

async function extract() {
  if (currentRequest || activeTab === "text" || !selected[activeTab].length) return;
  const type = activeTab;
  const files = selected[type];
  const request = beginRequest("transcribe");
  showInputError();
  announce("Đang đọc nội dung tệp đã chọn.");
  try {
    const data = await Promise.all(files.map(readBase64));
    if (currentRequest !== request) return;
    const response = await postJson("/transcribe", { files: data }, request.controller.signal);
    if (currentRequest !== request) return;
    if (typeof response.transcript !== "string" || !response.transcript.trim()) {
      throw new Error("Không tìm thấy nội dung hội thoại trong tệp.");
    }
    transcript.value = response.transcript;
    selected[type] = [];
    renderFiles(type);
    showResult("empty");
    setTab("text");
    get("review-notice").hidden = false;
    transcript.focus();
    announce("Đã trích nội dung. Hãy kiểm tra và chỉnh sửa trước khi phân tích.");
  } catch (error) {
    if (currentRequest === request) {
      setTab(type);
      showInputError(requestError(error));
      announce("Chưa đọc được nội dung tệp.");
    }
  } finally {
    finishRequest(request);
  }
}

function label(map, id, fallback) {
  return Object.hasOwn(map, id) ? map[id] : fallback;
}

function attachEvidence(item, evidence) {
  if (!Array.isArray(evidence)) return;
  evidence.forEach(({ message_id: id, quote }) => {
    if (typeof id !== "string" || typeof quote !== "string") return;
    const details = make("details", "evidence");
    const line = /^m(\d+)$/.exec(id);
    details.append(make("summary", "", line ? `Xem bằng chứng từ dòng ${line[1]}` : "Xem tin nhắn nguồn"), make("blockquote", "", quote));
    item.append(details);
  });
}

function finding(title, description, evidence, status) {
  const entry = make("li", "finding");
  const header = make("div", "finding-head");
  header.append(make("span", "finding-title", title));
  if (status) header.append(make("span", "finding-status", status));
  entry.append(header, make("p", "", description));
  attachEvidence(entry, evidence);
  return entry;
}

function resultSection(title, items, listClass, emptyText = "") {
  const section = make("section", "result-section");
  section.append(make("h3", "", title));
  if (items.length) {
    const list = make(listClass === "signals" ? "ul" : "ol", listClass);
    list.setAttribute("role", "list");
    list.append(...items);
    section.append(list);
  } else if (emptyText) {
    section.append(make("p", "", emptyText));
  }
  return section;
}

function renderAnalysis(data) {
  if (!Object.hasOwn(risks, data.risk_level) || !Array.isArray(data.timeline) || !Array.isArray(data.signals) || !Array.isArray(data.recommendations)) {
    throw new Error("Máy chủ chưa trả kết quả đầy đủ. Bạn có thể thử lại.");
  }

  const [heading, copy] = risks[data.risk_level];
  const banner = make("div", "risk-banner");
  banner.dataset.level = data.risk_level;
  const indicator = make("div", "risk-indicator");
  indicator.setAttribute("aria-hidden", "true");
  const content = make("div");
  content.append(make("h3", "", heading), make("p", "", copy));
  if (data.status === "insufficient_context" && data.risk_level !== "insufficient_context") {
    content.append(make("p", "", "Phần hội thoại này vẫn còn thiếu bối cảnh."));
  }
  banner.append(indicator, content);

  const recommendations = data.recommendations.map((item) => make("li", "", item.text));
  const timeline = data.timeline.map((item) => finding(
    label(phases, item.phase, "Mốc hội thoại"),
    item.description,
    item.evidence,
    label(statuses, item.action_status, ""),
  ));
  const signals = data.signals.map((item) => finding(label(signalNames, item.kind, "Dấu hiệu cần xem"), item.explanation, item.evidence));
  resultContent.replaceChildren(
    banner,
    resultSection("Nên làm gì tiếp theo", recommendations, "recommendations", "Hãy kiểm tra lại thông tin giao dịch qua kênh chính thức."),
    resultSection("Dòng thời gian", timeline, "timeline", "Chưa tìm được mốc có đủ thông tin để trình bày."),
    resultSection("Dấu hiệu cần chú ý", signals, "signals", "Chưa ghi nhận dấu hiệu cụ thể trong đoạn hội thoại này."),
  );
  return heading;
}

async function analyze() {
  if (currentRequest) return;
  setTab("text");
  const value = transcript.value.trim();
  const validationError = validateTranscript(value);
  if (validationError) {
    showInputError(validationError);
    transcript.focus();
    return;
  }
  showResult("loading");
  const request = beginRequest("analyze");
  announce("Đang phân tích hội thoại.");
  try {
    const response = await postJson("/analyze", { transcript: value }, request.controller.signal);
    if (currentRequest !== request) return;
    const heading = renderAnalysis(response);
    showResult("content");
    announce(`Đã có kết quả. ${heading}.`);
    resultTitle.focus();
  } catch (error) {
    if (currentRequest === request) {
      get("result-error-copy").textContent = requestError(error);
      showResult("error");
      announce("Chưa thể phân tích. Bạn có thể thử lại.");
      resultTitle.focus();
    }
  } finally {
    finishRequest(request);
  }
}

primary.addEventListener("click", () => {
  if (activeTab === "text") void analyze();
  else void extract();
});
get("retry-analysis").addEventListener("click", () => void analyze());

clearButton.addEventListener("click", () => {
  if (currentRequest) {
    currentRequest.controller.abort();
    finishRequest(currentRequest);
  }
  transcript.value = "";
  get("review-notice").hidden = true;
  ["image", "file"].forEach((type) => {
    selected[type] = [];
    get(`input-${type}`).value = "";
    get(`drop-${type}`).classList.remove("is-dragging");
    renderFiles(type);
  });
  showResult("empty");
  setTab("text");
  transcript.focus();
  announce("Đã xóa hội thoại và kết quả.");
});

refreshControls();
