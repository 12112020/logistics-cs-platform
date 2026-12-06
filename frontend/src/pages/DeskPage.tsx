import { Button, Input, Space, Tag, Typography, Upload, message } from "antd";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, getToken } from "../api";

type DamageShot = {
  second?: number;
  label?: string;
  description?: string;
  imageUrl?: string;
};

type VideoAnalysis = {
  engine?: string;
  has_outer_damage?: boolean | null;
  shows_unboxing?: boolean | null;
  shows_inner_damage?: boolean | null;
  tracking_visible?: boolean | null;
  quality?: string;
  missing?: string[];
  summary_for_cs?: string;
  customer_hint?: string;
  damage_situation?: string;
  damage_shots?: DamageShot[];
  needsHumanReview?: boolean;
};

type Staff = {
  intent?: string;
  engine?: string;
  needsHuman?: boolean;
  hint?: string;
  ticketId?: number | null;
  videoAnalysis?: {
    videoId?: string;
    frameUrls?: string[];
    analysis?: VideoAnalysis;
  };
};
type Msg = { id: number; role: string; text: string; staff?: Staff };
type Thread = {
  customerId: string;
  customerName: string;
  needsHuman: boolean;
  takenOver: boolean;
  ticketId: number | null;
  unreadCount?: number;
  messages?: Msg[];
};

const INTENT_LABEL: Record<string, string> = {
  handbook: "手册",
  ticket: "工单",
  both: "两者",
};

export function DeskPage() {
  const [params] = useSearchParams();
  const [threads, setThreads] = useState<Thread[]>([]);
  const [activeId, setActiveId] = useState("");
  const activeIdRef = useRef(activeId);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [active, setActive] = useState<Thread | null>(null);
  const [agentText, setAgentText] = useState("");
  const [videoUploading, setVideoUploading] = useState(false);
  const chatLogRef = useRef<HTMLDivElement | null>(null);
  const lastBottomMsgIdRef = useRef<number | null>(null);
  const [lastVideo, setLastVideo] = useState<{
    frameUrls: string[];
    analysis: VideoAnalysis;
    note?: string;
  } | null>(null);

  /** 时间正序：先发在上，后发在下 */
  function sortMessagesOldestFirst(list: Msg[] | undefined): Msg[] {
    return [...(list || [])].sort((a, b) => Number(a.id) - Number(b.id));
  }

  useEffect(() => {
    activeIdRef.current = activeId;
    lastBottomMsgIdRef.current = null;
  }, [activeId]);

  useEffect(() => {
    setLastVideo(null);
  }, [activeId]);

  // 仅当「最新一条」真的变了才滚到底；轮询刷新不抢滚动条
  useEffect(() => {
    const el = chatLogRef.current;
    if (!el || messages.length === 0) return;
    const bottomId = Number(messages[messages.length - 1].id);
    if (lastBottomMsgIdRef.current === bottomId) return;
    lastBottomMsgIdRef.current = bottomId;
    el.scrollTop = el.scrollHeight;
  }, [messages]);

  const refreshList = useCallback(async () => {
    const list = await api<Thread[]>("/api/chat/threads");
    setThreads(list);
    return list;
  }, []);

  const openCustomer = useCallback(async (customerId: string) => {
    if (!customerId) {
      setActiveId("");
      setActive(null);
      setMessages([]);
      return;
    }
    setActiveId(customerId);
    const detail = await api<Thread>(`/api/chat/threads/${customerId}`);
    setActive(detail);
    setMessages(sortMessagesOldestFirst(detail.messages));
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function boot() {
      try {
        const list = await refreshList();
        if (cancelled) return;
        const ticket = params.get("ticket");
        if (ticket) {
          const hit = await api<Thread | null>(`/api/chat/by-ticket/${ticket}`);
          if (cancelled) return;
          if (hit?.customerId) {
            await openCustomer(hit.customerId);
            return;
          }
        }
        const customer = params.get("customer") || list[0]?.customerId || "";
        await openCustomer(customer);
      } catch (e) {
        if (!cancelled) message.error(e instanceof Error ? e.message : "加载会话失败");
      }
    }
    void boot();
    return () => {
      cancelled = true;
    };
  }, [params, refreshList, openCustomer]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void (async () => {
        try {
          const list = await refreshList();
          const cur = activeIdRef.current;
          // 当前会话刷新消息并清未读；其它会话只靠列表上的 unreadCount 角标
          if (cur) {
            await openCustomer(cur);
            await refreshList();
          } else if (list[0]?.customerId) {
            await openCustomer(list[0].customerId);
            await refreshList();
          }
        } catch {
          /* ignore poll errors */
        }
      })();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [openCustomer, refreshList]);

  async function doTakeOver() {
    try {
      await api("/api/chat/takeover", {
        method: "POST",
        body: JSON.stringify({ customerId: activeId }),
      });
      message.success("已接管");
      await openCustomer(activeId);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "接管失败");
    }
  }

  async function sendAgent() {
    const text = agentText.trim();
    if (!text) return;
    try {
      await api("/api/chat/agent-reply", {
        method: "POST",
        body: JSON.stringify({ customerId: activeId, text }),
      });
      setAgentText("");
      await openCustomer(activeId);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "发送失败");
    }
  }

  async function analyzeVideo(file: File) {
    if (!activeId) {
      message.warning("请先选择顾客会话");
      return;
    }
    setVideoUploading(true);
    try {
      const body = new FormData();
      body.append("file", file);
      body.append("customer_id", activeId);
      body.append("customer_name", active?.customerName || "");
      const headers = new Headers();
      const token = getToken();
      if (token) headers.set("Authorization", `Bearer ${token}`);
      const res = await fetch("/api/media/video/analyze", { method: "POST", headers, body });
      const json = await res.json();
      if (!res.ok || json.code !== 0) {
        throw new Error(json.msg || "视频分析失败");
      }
      const data = json.data as {
        frameUrls?: string[];
        analysis?: VideoAnalysis;
        note?: string;
      };
      setLastVideo({
        frameUrls: data.frameUrls || [],
        analysis: data.analysis || {},
        note: data.note,
      });
      message.success("视频质检完成（不自动判赔）");
      await openCustomer(activeId);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "视频分析失败");
    } finally {
      setVideoUploading(false);
    }
  }

  function triLabel(v: boolean | null | undefined) {
    if (v === true) return "是";
    if (v === false) return "否";
    return "待核";
  }

  return (
    <div className="page-wrap desk-page">
      <div className="desk-toolbar">
        <div>
          <h1 className="page-title">人工客服台</h1>
          <p className="page-desc desk-page-desc">
            左侧顾客默认空；在「模拟顾客窗口」发消息后才会出现会话。
          </p>
        </div>
        <Button onClick={() => void openCustomer(activeId).then(() => refreshList())}>刷新会话</Button>
      </div>

      <div className="desk-grid">
        <div className="desk-customers">
          <Typography.Text strong>顾客</Typography.Text>
          <div className="desk-customers-list">
            {threads.map((t) => {
              const unread = t.customerId === activeId ? 0 : t.unreadCount || 0;
              const badge = unread > 99 ? "99+" : unread > 0 ? String(unread) : "";
              return (
                <div
                  key={t.customerId}
                  className={`desk-customer-item${t.customerId === activeId ? " active" : ""}`}
                  onClick={() => void openCustomer(t.customerId).then(() => refreshList())}
                >
                  <span className="desk-customer-item-main">
                    {t.customerName}
                    {t.needsHuman ? " · 待人工" : ""}
                    {t.ticketId ? ` · #${t.ticketId}` : ""}
                  </span>
                  {badge ? <span className="desk-unread-badge">{badge}</span> : null}
                </div>
              );
            })}
          </div>
        </div>

        <div className="desk-chat-pane">
          <Space wrap className="desk-chat-head">
            <Typography.Text>当前：{active?.customerName || "—"}</Typography.Text>
            {active?.needsHuman && <Tag color="orange">转人工</Tag>}
            {active?.takenOver && <Tag color="green">已接管</Tag>}
            {active?.ticketId && <Link to={`/tickets?id=${active.ticketId}`}>需求卡 #{active.ticketId}</Link>}
            {active?.needsHuman && !active?.takenOver && (
              <Button size="small" type="primary" onClick={() => void doTakeOver()}>
                接管并人工回复
              </Button>
            )}
          </Space>

          <div className="desk-chat-white" ref={chatLogRef}>
            {messages.length === 0 && (
              <Typography.Text type="secondary">
                还没有消息。请打开 F:\模拟顾客窗口\index.html，选小张/小李等发一句。
              </Typography.Text>
            )}
            {messages.map((m) => (
              <div key={m.id} className="turn">
                {m.role === "user" && <div className="bubble bubble-user">{m.text}</div>}
                {m.role === "bot" && (
                  <>
                    {m.staff && (
                      <div className="turn-meta">
                        <Tag>意图：{INTENT_LABEL[m.staff.intent || ""] || m.staff.intent}</Tag>
                        <Tag>引擎：{m.staff.engine}</Tag>
                        {m.staff.needsHuman && <Tag color="orange">转人工</Tag>}
                      </div>
                    )}
                    <div className="bubble bubble-reply">{m.text}</div>
                    {m.staff?.hint && <div className="staff-only">{m.staff.hint}</div>}
                    {m.staff?.videoAnalysis?.frameUrls && m.staff.videoAnalysis.frameUrls.length > 0 && (
                      <div className="video-frames">
                        {m.staff.videoAnalysis.frameUrls.map((url) => (
                          <img key={url} src={url} alt="抽帧" className="video-frame-thumb" />
                        ))}
                      </div>
                    )}
                  </>
                )}
                {m.role === "agent" && (
                  <div className="bubble bubble-reply bubble-agent">【人工】{m.text}</div>
                )}
              </div>
            ))}
          </div>

          {lastVideo && (
            <div className="video-result-card">
              <Typography.Text strong>视频质检（已转人工核对）</Typography.Text>
              <div className="staff-only">{lastVideo.analysis.summary_for_cs}</div>
              {lastVideo.analysis.damage_situation && (
                <div className="staff-only">破裂情况：{lastVideo.analysis.damage_situation}</div>
              )}
              <Space size={[4, 4]} wrap>
                <Tag color="orange">需人工核对</Tag>
                <Tag>外箱破损：{triLabel(lastVideo.analysis.has_outer_damage)}</Tag>
                <Tag>开箱过程：{triLabel(lastVideo.analysis.shows_unboxing)}</Tag>
                <Tag>内件损坏：{triLabel(lastVideo.analysis.shows_inner_damage)}</Tag>
                <Tag>运单入镜：{triLabel(lastVideo.analysis.tracking_visible)}</Tag>
                <Tag>画质：{lastVideo.analysis.quality || "unknown"}</Tag>
                <Tag>{lastVideo.analysis.engine || "n/a"}</Tag>
              </Space>
              {(lastVideo.analysis.damage_shots || []).length > 0 && (
                <div className="video-shot-list">
                  {(lastVideo.analysis.damage_shots || []).slice(0, 3).map((s, i) => (
                    <div key={`${s.imageUrl}-${i}`} className="video-shot-item">
                      {s.imageUrl && <img src={s.imageUrl} alt={s.label || "破裂图"} />}
                      <div>
                        <Tag color="red">{s.second ?? "?"} 秒</Tag> {s.label}
                        <div className="staff-only">{s.description}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {lastVideo.frameUrls.length > 0 && (
                <div className="video-frames">
                  {lastVideo.frameUrls.map((url) => (
                    <img key={url} src={url} alt="抽帧" className="video-frame-thumb" />
                  ))}
                </div>
              )}
              <Typography.Text type="secondary">{lastVideo.note} 可在需求卡「查看」中看完整破裂图与分析。</Typography.Text>
            </div>
          )}

          <div className="desk-composer">
            <Input.TextArea
              rows={2}
              value={agentText}
              placeholder={active?.takenOver ? "人工回复顾客…" : "先点「接管」再人工回复"}
              onChange={(e) => setAgentText(e.target.value)}
            />
            <Space wrap>
              <Upload
                accept="video/*,.mp4,.mov,.webm"
                showUploadList={false}
                beforeUpload={(file) => {
                  void analyzeVideo(file);
                  return false;
                }}
                disabled={!activeId || videoUploading}
              >
                <Button loading={videoUploading} disabled={!activeId}>
                  上传拆箱视频质检
                </Button>
              </Upload>
              <Button type="primary" onClick={() => void sendAgent()}>
                发送人工回复
              </Button>
            </Space>
          </div>
        </div>
      </div>
    </div>
  );
}
