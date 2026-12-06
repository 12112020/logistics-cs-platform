/** 客服台 ↔ 模拟客户窗 同会话（localStorage 跨窗口同步） */

export type StaffMeta = {
  intent: string;
  engine: string;
  needsHuman: boolean;
  hint: string;
  ticketId: number | null;
};

export type ChatMessage = {
  id: string;
  role: "user" | "bot" | "agent";
  text: string;
  at: number;
  staff?: StaffMeta;
};

export type ChatThread = {
  customerId: string;
  customerName: string;
  messages: ChatMessage[];
  needsHuman: boolean;
  ticketId: number | null;
  takenOver: boolean;
};

const KEY = "cs_chat_threads_v1";
const ACTIVE_KEY = "cs_chat_active_v1";

const DEFAULT_CUSTOMER = {
  customerId: "zhang",
  customerName: "小张",
};

function uid() {
  return `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
}

export function defaultCustomerId() {
  return DEFAULT_CUSTOMER.customerId;
}

export function loadThreads(): ChatThread[] {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ChatThread[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveThreads(threads: ChatThread[]) {
  localStorage.setItem(KEY, JSON.stringify(threads));
  // 触发同页监听
  window.dispatchEvent(new Event("cs-chat-update"));
}

export function getActiveCustomerId(): string {
  return localStorage.getItem(ACTIVE_KEY) || DEFAULT_CUSTOMER.customerId;
}

export function setActiveCustomerId(id: string) {
  localStorage.setItem(ACTIVE_KEY, id);
  window.dispatchEvent(new Event("cs-chat-update"));
}

export function ensureThread(customerId = DEFAULT_CUSTOMER.customerId, customerName = DEFAULT_CUSTOMER.customerName) {
  const threads = loadThreads();
  let t = threads.find((x) => x.customerId === customerId);
  if (!t) {
    t = {
      customerId,
      customerName,
      messages: [],
      needsHuman: false,
      ticketId: null,
      takenOver: false,
    };
    threads.push(t);
    saveThreads(threads);
  }
  return t;
}

export function getThread(customerId: string): ChatThread | undefined {
  return loadThreads().find((x) => x.customerId === customerId);
}

export function upsertThread(next: ChatThread) {
  const threads = loadThreads();
  const i = threads.findIndex((x) => x.customerId === next.customerId);
  if (i >= 0) threads[i] = next;
  else threads.push(next);
  saveThreads(threads);
}

export function appendExchange(
  customerId: string,
  customerName: string,
  userText: string,
  botText: string,
  staff: StaffMeta,
) {
  const threads = loadThreads();
  let t = threads.find((x) => x.customerId === customerId);
  if (!t) {
    t = {
      customerId,
      customerName,
      messages: [],
      needsHuman: false,
      ticketId: null,
      takenOver: false,
    };
    threads.push(t);
  }
  const now = Date.now();
  t.messages.push({ id: uid(), role: "user", text: userText, at: now });
  t.messages.push({
    id: uid(),
    role: "bot",
    text: botText,
    at: now + 1,
    staff,
  });
  t.needsHuman = staff.needsHuman || t.needsHuman;
  if (staff.ticketId) t.ticketId = staff.ticketId;
  saveThreads(threads);
  setActiveCustomerId(customerId);
  return t;
}

export function takeOver(customerId: string) {
  const t = getThread(customerId);
  if (!t) return;
  t.takenOver = true;
  t.needsHuman = true;
  upsertThread(t);
}

export function appendAgentMessage(customerId: string, text: string) {
  const t = getThread(customerId);
  if (!t) return;
  t.takenOver = true;
  t.messages.push({
    id: uid(),
    role: "agent",
    text,
    at: Date.now(),
  });
  upsertThread(t);
}

export function subscribeChat(onChange: () => void) {
  const handler = () => onChange();
  window.addEventListener("storage", handler);
  window.addEventListener("cs-chat-update", handler);
  return () => {
    window.removeEventListener("storage", handler);
    window.removeEventListener("cs-chat-update", handler);
  };
}

export function customerFacing(answer: string) {
  if (answer.includes("建卡") || answer.includes("需求卡")) {
    return "已记下您的诉求，会安排同事跟进。具体赔付和到达时间不能口头保证。";
  }
  return answer;
}
