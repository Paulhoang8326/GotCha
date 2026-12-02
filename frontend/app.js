"use strict";

const MAX_TEXT_LENGTH = 30_000;
const MAX_LINES = 100;
const MAX_LINE_LENGTH = 6_000;
const REQUEST_TIMEOUT = 75_000;

const samples = {
  deposit: [
    "Người mua: Mình muốn mua chiếc máy ảnh, đặt cọc 500.000 đồng nhé?",
    "Người bán: Đúng rồi. Chuyển cọc ngay giúp mình, chỉ còn 5 phút giữ hàng.",
    "Người mua: Mình muốn kiểm tra thông tin người nhận trước.",
    "Người bán: Chuyển ngay đi, không cần hỏi thêm.",
  ],
  family: [
    "Người gửi: Mẹ ơi, con đây, con dùng số mới.",
    "Người gửi: Con đang cấp cứu, mẹ chuyển tiền gấp giúp con nhé.",
    "Người nhận: Mẹ sẽ gọi lại số cũ để xác minh.",
  ],
  refund: [
    "Người gửi: Tôi vừa chuyển nhầm tiền cho bạn.",
    "Người gửi: Chuyển trả ngay vào tài khoản khác mà tôi gửi nhé.",
    "Người nhận: Tôi sẽ kiểm tra giao dịch và liên hệ hỗ trợ chính thức.",
  ],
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
let mode = "web";
let view = "buyer";
let session = null;
let paymentOpen = false;
let consentFull = false;
let guardianBusy = false;
let intentId = null;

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
  resultCard.hidden = state === "empty" || mode === "payment" || view === "seller";
  ["empty", "loading", "error", "content"].forEach((name) => {
    get(`result-${name}`).hidden = name !== state;
  });
  resultCard.setAttribute("aria-busy", String(state === "loading"));
  if (state !== "content") resultContent.replaceChildren();
  if (state === "empty") announce("");
}

function nonblankLines(value) {
  return value.split(/\r\n|\n|\r/).filter((line) => line.trim());
}

function refreshControls() {
  const busy = Boolean(currentRequest) || guardianBusy;
  const lines = nonblankLines(transcript.value).length;
  get("text-count").textContent = `${numberFormat.format(lines)} dòng · ${numberFormat.format(transcript.value.length)} / 30.000 ký tự`;
  primaryLabel.textContent = currentRequest ? "Đang phân tích…" : mode === "sandbox" ? "@Gotcha · Phân tích riêng tư" : "Phân tích hội thoại";
  primary.disabled = busy || !lines || view === "seller" || (mode === "web" && !get("web-opt-in").checked) || (mode === "sandbox" && !consentFull);
  primarySpinner.hidden = !currentRequest;
  primary.setAttribute("aria-busy", String(busy));
  clearButton.disabled = !busy && !transcript.value && resultState === "empty";
  transcript.readOnly = busy || view === "seller";
  sampleButtons.forEach((button) => {
    button.disabled = busy || view === "seller";
  });
  updateGuardianControls();
  get("draft-fields").disabled = busy || !intentId || view === "seller";
  get("mode-payment").disabled = busy;
  get("hero-demo").disabled = busy;
  get("purpose-type").disabled = busy || view === "seller";
  if (mode === "sandbox") {
    const bubbles = nonblankLines(transcript.value).map(line => make("p", "bubble", line));
    get("chat-bubbles").replaceChildren(...bubbles);
  }
}

transcript.addEventListener("input", () => {
  if (mode === "sandbox") invalidateConsent();
  else get("web-opt-in").checked = false;
  showInputError();
  showResult("empty");
  refreshControls();
});

sampleButtons.forEach((button) => {
  button.addEventListener("click", () => {
    transcript.value = samples[button.dataset.sample].join("\n");
    if (mode === "sandbox") invalidateConsent();
    else get("web-opt-in").checked = false;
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
  const patterns = Array.isArray(data.similar_patterns) ? data.similar_patterns : [];
  const patternItems = patterns.map((pattern) => {
    const entry = make("li", "finding");
    entry.append(make("strong", "", String(pattern.title ?? "")), make("p", "", String(pattern.summary ?? "")));
    try {
      const url = new URL(pattern.source_url);
      if (url.protocol === "https:" && ["consumer.ftc.gov", "www.momo.vn"].includes(url.hostname)) {
        const link = make("a", "source-link", "Nguồn tham khảo · " + url.hostname);
        link.href = url.href; link.target = "_blank"; link.rel = "noopener noreferrer";
        entry.append(link);
      }
    } catch (_) { /* Do not link untrusted URLs. */ }
    return entry;
  });
  resultContent.append(resultSection("Kịch bản tương tự (tham khảo, không phải bằng chứng)", patternItems, "signals", "Chưa tìm thấy mẫu phù hợp trong danh mục."));
  const paymentEvent = data.timeline.find(event => event.phase === "payment_request" && event.evidence?.length);
  if (paymentEvent) {
    const source = paymentEvent.evidence[0];
    const suggestion = make("button", "secondary-button", "Dùng gợi ý để kiểm tra thanh toán");
    suggestion.type = "button";
    suggestion.addEventListener("click", () => {
      if (mode === "web") setMode("payment");
      paymentOpen = true;
      get("payment-card").hidden = false;
      resetIntent();
      get("intent-purpose").value = paymentEvent.description.slice(0, 200);
      const amount = source.quote.match(/(?:^|\s)(\d{1,3}(?:[., ]\d{3})+|\d+)\s*(?:đồng|vnd|₫|đ)(?!\p{L})/iu);
      get("intent-amount").value = amount ? amount[1].replace(/\D/g, "") : "";
      get("verify-question").textContent = "Gợi ý từ lời nhắn " + source.message_id + ". Hãy kiểm tra và xác nhận lại từng trường.";
      refreshControls();
      get("intent-purpose").focus();
    });
    resultContent.append(suggestion);
  }
  return heading;
}

async function analyze() {
  if (currentRequest || guardianBusy || view === "seller") return;
  if (mode === "web" && !get("web-opt-in").checked) { showInputError("Hãy xác nhận quyền xử lý nội dung đã ẩn danh."); return; }
  if (mode === "sandbox" && (!consentFull || !session)) { showInputError("Limited Mode: không gửi hội thoại tới AI. Bạn vẫn có thể kiểm tra giao dịch."); return; }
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
    const response = mode === "sandbox"
      ? await postJson("/sandbox/analyze", { session_id: session.session_id, role_token: session.buyer_token, transcript: value }, request.controller.signal)
      : await postJson("/analyze", { transcript: value }, request.controller.signal);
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
  if (mode === "sandbox") invalidateConsent();
  get("web-opt-in").checked = false;
  showInputError();
  showResult("empty");
  refreshControls();
  transcript.focus();
  announce("Đã xóa hội thoại và kết quả.");
});


const guardianIds = ["mode-web", "mode-sandbox", "view-buyer", "view-seller", "buyer-consent", "seller-consent", "new-recipient", "open-checkpoint", "reset-sandbox", "payment-example", "action-verify", "action-correct", "action-stop"];
const paymentFields = ["intent-purpose", "intent-amount", "intent-recipient", "actual-purpose", "actual-amount", "actual-recipient"];

function updateGuardianControls() {
  const busy = Boolean(currentRequest) || guardianBusy;
  guardianIds.forEach(id => { get(id).disabled = busy; });
  get("buyer-consent").disabled = busy || view !== "buyer";
  get("seller-consent").disabled = busy || view !== "seller";
  get("web-opt-in").disabled = busy;
  get("clear-input").disabled = guardianBusy || view === "seller" || (!currentRequest && !transcript.value && resultState === "empty");
  get("open-checkpoint").disabled = busy || view === "seller";
  get("new-recipient").disabled = busy || view === "seller";
  paymentFields.forEach(id => { get(id).disabled = busy || view === "seller"; });
  get("intent-form").querySelector("button").disabled = busy || view === "seller";
  get("check-payment").disabled = busy || !intentId || view === "seller";
}

function displayConsent() {
  get("consent-status").textContent = consentFull ? "Full Mode · Có thể gọi @Gotcha" : "Limited Mode · Không gửi chat tới AI";
}

function invalidateConsent() {
  const previous = session;
  session = null;
  if (previous) guardianRequest("/sandbox/reset", {
    session_id: previous.session_id, role_token: previous.buyer_token,
  }).catch(() => sandboxError("Chưa xác nhận được việc đóng phiên trên máy chủ. Phiên sẽ hết hạn sau 15 phút."));
  consentFull = false;
  get("buyer-consent").checked = false;
  get("seller-consent").checked = false;
  displayConsent();
  showResult("empty");
}

function clearPaymentResult() {
  get("payment-result").replaceChildren();
  get("payment-result").hidden = true;
  get("payment-actions").hidden = true;
  get("payment-action-note").textContent = "";
}

function resetIntent() {
  intentId = null;
  get("intent-status").textContent = "Chưa xác nhận";
  clearPaymentResult();
}

function resetPayment() {
  get("purpose-type").value = "";
  get("verify-question").textContent = "";
  paymentFields.forEach(id => { get(id).value = ""; });
  resetIntent();
}

function setView(next) {
  view = next;
  document.querySelector(".input-card").hidden = view === "seller" || mode === "payment";
  get("view-buyer").setAttribute("aria-pressed", String(view === "buyer"));
  get("view-seller").setAttribute("aria-pressed", String(view === "seller"));
  get("counterpart-note").hidden = view !== "seller";
  get("result-card").hidden = view === "seller";
  get("payment-card").hidden = view === "seller" || !paymentOpen;
  showResult("empty");
  if (view === "seller") resetPayment();
  get("primary-action").hidden = view === "seller";
  refreshControls();
}

function setMode(next) {
  if (guardianBusy || currentRequest || mode === next) return;
  mode = next;
  paymentOpen = next === "payment";
  document.querySelector(".input-card").hidden = next === "payment";
  get("mode-payment").setAttribute("aria-pressed", String(next === "payment"));
  get("mode-web").classList.toggle("active", mode === "web");
  get("mode-sandbox").classList.toggle("active", mode === "sandbox");
  get("mode-web").setAttribute("aria-pressed", String(mode === "web"));
  get("mode-sandbox").setAttribute("aria-pressed", String(mode === "sandbox"));
  get("sandbox-controls").hidden = mode !== "sandbox";
  get("web-permission").hidden = mode !== "web";
  get("web-opt-in").checked = false;
  invalidateConsent();
  resetPayment();
  get("sandbox-error").hidden = true;
  get("new-recipient").value = "normal";
  get("trigger-warning").hidden = true;
  transcript.value = mode === "sandbox" ? samples.deposit.join("\n") : "";
  showInputError();
  setView("buyer");
  announce(mode === "sandbox" ? "Đã mở môi trường mô phỏng." : "Đã mở Gotcha Web.");
}

async function guardianRequest(path, body) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT);
  try { return await postJson(path, body, controller.signal); }
  finally { clearTimeout(timeout); }
}

async function withGuardian(action, onError) {
  if (guardianBusy || currentRequest) return;
  guardianBusy = true;
  refreshControls();
  try { await action(); }
  catch (error) { onError(requestError(error)); }
  finally { guardianBusy = false; refreshControls(); }
}

function sandboxError(message) {
  const node = get("sandbox-error");
  node.textContent = message;
  node.hidden = !message;
}

async function changeConsent(participant, granted) {
  await withGuardian(async () => {
    sandboxError("");
    if (!session) {
      const bytes = new TextEncoder().encode(transcript.value.trim());
      const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
      const scope_digest = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
      session = await guardianRequest("/sandbox/session", {scope_digest});
    }
    const data = await guardianRequest("/sandbox/consent", {
      session_id: session.session_id, role_token: session[participant + "_token"], participant, granted,
    });
    consentFull = data.both_granted === true;
    displayConsent();
    if (!consentFull) showResult("empty");
  }, message => { invalidateConsent(); sandboxError(message + " Hãy tạo lại phiên hoặc cấp lại đồng ý."); });
}

get("mode-web").addEventListener("click", () => setMode("web"));
get("mode-sandbox").addEventListener("click", () => setMode("sandbox"));
get("web-opt-in").addEventListener("change", () => { if (!get("web-opt-in").checked) showResult("empty"); refreshControls(); });
get("view-buyer").addEventListener("click", () => setView("buyer"));
get("view-seller").addEventListener("click", () => setView("seller"));
get("buyer-consent").addEventListener("change", e => void changeConsent("buyer", e.target.checked));
get("seller-consent").addEventListener("change", e => void changeConsent("seller", e.target.checked));
get("new-recipient").addEventListener("change", e => {
  const warnings = {new: "Người nhận mới. Hãy đối chiếu tên và mục đích trước khi chuyển.",
    refund: "Có yêu cầu chuyển trả. Hãy kiểm tra tiền đã vào tài khoản và liên hệ hỗ trợ chính thức."};
  const message = warnings[e.target.value];
  get("trigger-warning").textContent = message || "";
  get("trigger-warning").hidden = !message;
});
get("open-checkpoint").addEventListener("click", () => {
  paymentOpen = true;
  get("payment-card").hidden = false;
  get("payment-title").focus();
  get("payment-card").scrollIntoView({ behavior: "smooth", block: "start" });
});
get("reset-sandbox").addEventListener("click", () => {
  invalidateConsent(); resetPayment(); sandboxError("");
  get("new-recipient").value = "normal"; get("trigger-warning").hidden = true;
  transcript.value = samples.deposit.join("\n"); setView("buyer");
});

get("payment-example").addEventListener("click", () => {
  get("purpose-type").value = "Mua hàng";
  get("purpose-type").dispatchEvent(new Event("change"));
  get("intent-purpose").value = get("actual-purpose").value = "Đặt cọc mua hàng";
  get("intent-recipient").value = get("actual-recipient").value = "shop-a";
  get("intent-amount").value = "500000";
  get("actual-amount").value = "5000000";
  refreshControls();
});
paymentFields.slice(0, 3).forEach(id => get(id).addEventListener("input", () => { resetIntent(); refreshControls(); }));
paymentFields.slice(3).forEach(id => get(id).addEventListener("input", clearPaymentResult));

function paymentData(prefix) {
  const amount = get(prefix + "-amount").value;
  const data = { purpose: get(prefix + "-purpose").value.trim() || null, recipient: get(prefix + "-recipient").value.trim() || null, amount_vnd: amount === "" ? null : Number(amount) };
  if (data.amount_vnd !== null && (!Number.isSafeInteger(data.amount_vnd) || data.amount_vnd <= 0)) throw new Error("Số tiền phải là số nguyên dương.");
  return data;
}

get("intent-form").addEventListener("submit", e => {
  e.preventDefault();
  if (view === "seller") return;
  void withGuardian(async () => {
    resetIntent();
    const body = paymentData("intent");
    if (!body.purpose || !body.recipient || body.amount_vnd === null) throw new Error("Hãy điền đủ ý định thanh toán.");
    const data = await guardianRequest("/intent/confirm", body);
    if (typeof data.intent_id !== "string") throw new Error("Chưa xác nhận được ý định.");
    intentId = data.intent_id;
    get("intent-status").textContent = "Đã xác nhận · Có hiệu lực 15 phút.";
  }, message => { get("intent-status").textContent = message; });
});

const paymentLabels = { amount_vnd: "Số tiền", recipient: "Người nhận", purpose: "Mục đích" };
function formatPaymentValue(field, value) {
  return field === "amount_vnd" && typeof value === "number" ? numberFormat.format(value) + " đ" : String(value ?? "Chưa có");
}
function renderPayment(data) {
  const node = get("payment-result");
  clearPaymentResult();
  const descriptions = {
    mismatch: ["Tạm dừng — giao dịch khác ý định", "pause"],
    match: ["Thông tin khớp ý định — vẫn cần xác minh", "match"],
    insufficient_context: ["Chưa đủ thông tin — kiểm tra thêm", "verify"],
  };
  const [title, level] = descriptions[data.status] ?? ["Chưa thể xác minh", "verify"];
  node.dataset.level = level;
  node.append(make("h3", "", title));
  if (Array.isArray(data.mismatches)) data.mismatches.forEach(item => {
    const label = paymentLabels[item.field] ?? "Thông tin";
    node.append(make("p", "", label + ": dự kiến " + formatPaymentValue(item.field, item.expected) + " · thực tế " + formatPaymentValue(item.field, item.actual)));
  });
  node.append(make("p", "", "Đây là đối chiếu thông tin, không xác nhận danh tính hoặc bảo đảm giao dịch an toàn."));
  node.hidden = false;
  get("payment-actions").hidden = false;
}
get("payment-form").addEventListener("submit", e => {
  e.preventDefault();
  if (!intentId || view === "seller") return;
  void withGuardian(async () => {
    clearPaymentResult();
    renderPayment(await guardianRequest("/payment/check", { intent_id: intentId, ...paymentData("actual") }));
  }, message => { clearPaymentResult(); get("payment-action-note").textContent = message + " Nếu phiên hết hạn, hãy xác nhận lại ý định."; });
});
get("action-verify").addEventListener("click", () => { get("payment-action-note").textContent = "Hãy tự mở ứng dụng/kênh chính thức hoặc gọi số đã lưu để đối chiếu người nhận. Không dùng liên kết do người lạ gửi."; });
get("action-correct").addEventListener("click", () => { get("payment-action-note").textContent = "Sửa thông tin giao dịch rồi kiểm tra lại."; get("actual-amount").focus(); });
get("action-stop").addEventListener("click", () => { resetPayment(); refreshControls(); get("payment-action-note").textContent = "Đã dừng luồng giao dịch mô phỏng. Không có tiền được chuyển."; });

refreshControls();

get("mode-payment").addEventListener("click", () => setMode("payment"));
get("hero-demo").addEventListener("click", () => {
  setMode("payment");
  get("payment-example").click();
  get("intent-purpose").focus();
});
get("purpose-type").addEventListener("change", event => {
  const questions = {"Mua hàng": "Bạn đã đối chiếu người bán và điều kiện hoàn cọc chưa?",
    "Vay mượn": "Bạn đã gọi lại số quen thuộc để xác minh người vay chưa?",
    "Nhận thưởng": "Đơn vị tổ chức có xác nhận khoản phí qua kênh chính thức không?",
    "Đầu tư": "Bạn đã xác minh đơn vị nhận tiền và rủi ro mất vốn chưa?",
    "Chuyển trả": "Khoản tiền đã vào tài khoản chưa? Ngân hàng hướng dẫn hoàn trả thế nào?",
    "Khác": "Bạn đã xác nhận người nhận và lý do chuyển qua kênh độc lập chưa?"};
  resetIntent();
  get("intent-purpose").value = event.target.value;
  get("verify-question").textContent = questions[event.target.value] || "";
  refreshControls();
});
get("action-continue").addEventListener("click", () => {
  resetPayment();
  get("payment-action-note").textContent = "Đã kết thúc bước mô phỏng. Hãy xác minh độc lập trước khi thanh toán thật.";
  refreshControls();
});
