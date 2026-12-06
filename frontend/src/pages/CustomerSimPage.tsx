import { Button, Input, Typography, message } from "antd";
import { useEffect, useState } from "react";
import { api, getToken } from "../api";
import {
  appendExchange,
  customerFacing,
  ensureThread,
  getThread,
  subscribeChat,
  type ChatMessage,
} from "../chatBus";

type DeskResult = {
  intent: string;
  hint: string;
  answer: string;
  needsHuman: boolean;
  engine: string;
  ticket: { id: number } | null;
};

export function CustomerSimPage() {
  const [query, setQuery] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [takenOver, setTakenOver] = useState(false);

  function refresh() {
    const t = ensureThread("zhang", "小张");
    setMessages([...t.messages].sort((a, b) => Number(a.at) - Number(b.at)));
    setTakenOver(t.takenOver);
  }

  useEffect(() => {
    refresh();
    return subscribeChat(refresh);
  }, []);

  async function send() {
    const text = query.trim();
    if (!text) return;
    if (!getToken()) {
      message.error("请先在客服台登录（同一浏览器）");
      return;
    }
    const thread = getThread("zhang");
    if (thread?.takenOver) {
      message.warning("已转人工，请等待客服回复");
      return;
    }
    setLoading(true);
    setQuery("");
    try {
      const data = await api<DeskResult>("/api/desk/route", {
        method: "POST",
        body: JSON.stringify({ query: text }),
      });
      let reply = customerFacing(data.answer);
      if (data.needsHuman) {
        reply += "\n（已转人工，请等候）";
      }
      appendExchange("zhang", "小张", text, reply, {
        intent: data.intent,
        engine: data.engine,
        needsHuman: data.needsHuman,
        hint: data.hint,
        ticketId: data.ticket?.id ?? null,
      });
      refresh();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "发送失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ minHeight: "100vh", background: "#f3f7f5", padding: 16 }}>
      <Typography.Title level={4} style={{ color: "#4a5c54" }}>
        模拟客户 · 小张
      </Typography.Title>
      <Typography.Paragraph type="secondary">
        你在这里发话，人工客服台同步收到。只看对客回复，不显示建卡。已转人工后由客服回复。
      </Typography.Paragraph>
      <div className="desk-log" style={{ minHeight: 360 }}>
        {messages.map((m) => (
          <div key={m.id} className="turn">
            {m.role === "user" && <div className="bubble bubble-user">{m.text}</div>}
            {(m.role === "bot" || m.role === "agent") && (
              <div className="bubble bubble-reply">
                {m.role === "agent" ? `【客服】${m.text}` : m.text}
              </div>
            )}
          </div>
        ))}
      </div>
      <Input.TextArea
        rows={3}
        value={query}
        disabled={takenOver}
        placeholder={takenOver ? "已转人工，请等候客服" : "例如：纸箱破了怎么赔？"}
        onChange={(e) => setQuery(e.target.value)}
      />
      <Button
        type="primary"
        style={{ marginTop: 12 }}
        loading={loading}
        disabled={takenOver}
        onClick={() => void send()}
      >
        发送
      </Button>
    </div>
  );
}
