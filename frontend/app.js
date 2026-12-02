"use strict";

const MAX_TEXT_LENGTH = 30_000;
const MAX_LINES = 100;
const MAX_LINE_LENGTH = 6_000;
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
const transcript = get("transcript");
const primary = get("primary-action");
const primaryLabel = get("primary-label");
const primarySpinner = primary.querySelector(".button-spinner");
const clearButton = get("clear-input");
const resultCard = get("result-card");
const resultContent = get("result-content");
const resultTitle = get("result-title");
const sampleButtons = [...document.querySelectorAll(".sample-button")];
const numberFormat = new Intl.NumberFormat("vi-VN");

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
  get("text-count").textContent = `${numberFormat.format(lines)} dòng · ${numberFormat.format(transcript.value.length)} / 30.000 ký tự`;
  primaryLabel.textContent = busy ? "Đang phân tích…" : "Phân tích hội thoại";
  primary.disabled = busy || !lines;
  primarySpinner.hidden = !busy;
  primary.setAttribute("aria-busy", String(busy));
  clearButton.disabled = !busy && !transcript.value && resultState === "empty";
  transcript.readOnly = busy;
  sampleButtons.forEach((button) => {
    button.disabled = busy;
  });
}

transcript.addEventListener("input", () => {
  showInputError();
  showResult("empty");
  refreshControls();
});

sampleButtons.forEach((button) => {
  button.addEventListener("click", () => {
    transcript.value = samples[button.dataset.sample].join("\n");
    showInputError();
    showResult("empty");
    refreshControls();
    announce("Đã thêm hội thoại mẫu. Chọn Phân tích hội thoại để xem kết quả.");
  });
});

function hasFiles(event) {
  return Array.from(event.dataTransfer?.types ?? []).includes("Files");
}

// Keep the browser on the text-only page if a file is dropped.
document.addEventListener("dragover", (event) => {
  if (hasFiles(event)) event.preventDefault();
});
document.addEventListener("drop", (event) => {
  if (hasFiles(event)) event.preventDefault();
});

function validateTranscript(value) {
  const lines = nonblankLines(value);
  if (!lines.length) return "Hãy thêm nội dung hội thoại.";
  if (value.length > MAX_TEXT_LENGTH) return "Nội dung không được vượt quá 30.000 ký tự.";
  if (lines.length > MAX_LINES) return "Hãy giữ tối đa 100 dòng tin nhắn liên quan nhất.";
  if (lines.some((line) => line.length > MAX_LINE_LENGTH)) return "Một dòng quá dài. Hãy tách các tin nhắn thành từng dòng dưới 6.000 ký tự.";
  return "";
}

function beginRequest() {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
  currentRequest = { controller, timeout };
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
      413: "Nội dung vượt quá dung lượng cho phép. Hãy rút ngắn hội thoại.",
      422: "Nội dung chưa đúng định dạng hoặc vượt giới hạn. Hãy kiểm tra rồi thử lại.",
      502: "Chưa nhận được kết quả hợp lệ. Bạn có thể thử lại.",
      503: "Dịch vụ tạm thời chưa sẵn sàng. Hãy thử lại sau.",
    };
    throw new Error(known[response.status] ?? "Máy chủ chưa xử lý được yêu cầu. Hãy thử lại.");
  }
  if (!payload || typeof payload !== "object") throw new Error("Phản hồi chưa đúng định dạng. Hãy thử lại.");
  return payload;
}

function requestError(error) {
  if (error.name === "AbortError") return "Hết thời gian chờ phản hồi. Bạn có thể thử lại.";
  return error.message || "Yêu cầu chưa hoàn tất. Hãy thử lại.";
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
  showInputError();
  const value = transcript.value.trim();
  const validationError = validateTranscript(value);
  if (validationError) {
    showInputError(validationError);
    transcript.focus();
    return;
  }
  showResult("loading");
  const request = beginRequest();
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

primary.addEventListener("click", () => void analyze());
get("retry-analysis").addEventListener("click", () => void analyze());

clearButton.addEventListener("click", () => {
  if (currentRequest) {
    currentRequest.controller.abort();
    finishRequest(currentRequest);
  }
  transcript.value = "";
  showInputError();
  showResult("empty");
  refreshControls();
  transcript.focus();
  announce("Đã xóa hội thoại và kết quả.");
});

refreshControls();
