import { Button, Form, Input, Modal, Space, Typography, message } from "antd";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, isPm } from "../api";

type Article = {
  id: number;
  title: string;
  content: string;
  source: string;
  category?: string;
  keywords?: string;
};
type Assist = {
  answer: string;
  fallback?: boolean;
  references: { title: string; source: string }[];
};

export function KnowledgePage() {
  const pm = isPm();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Article[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [assist, setAssist] = useState<Assist | null>(null);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Article | null>(null);
  const [form] = Form.useForm();

  async function loadList(keyword = q) {
    const path = keyword.trim()
      ? `/api/knowledge?q=${encodeURIComponent(keyword.trim())}`
      : "/api/knowledge";
    const list = await api<Article[]>(path);
    setHits(list);
    if (selectedId && !list.some((a) => a.id === selectedId)) {
      setSelectedId(list[0]?.id ?? null);
    }
  }

  useEffect(() => {
    loadList("").catch((e: unknown) => message.error(e instanceof Error ? e.message : "加载失败"));
  }, []);

  async function search() {
    try {
      await loadList(q);
      if (q.trim()) {
        setAssist(
          await api<Assist>("/api/assist", {
            method: "POST",
            body: JSON.stringify({ question: q }),
          }),
        );
      } else {
        setAssist(null);
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "检索失败");
    }
  }

  function openCreate() {
    if (!pm) {
      message.error("仅产品经理可修改知识手册");
      return;
    }
    setEditing(null);
    form.resetFields();
    form.setFieldsValue({ category: "通用" });
    setOpen(true);
  }

  function openEditSelected() {
    if (!pm) {
      message.error("仅产品经理可修改知识手册");
      return;
    }
    const item = hits.find((a) => a.id === selectedId);
    if (!item) {
      message.warning("请先点选一条手册");
      return;
    }
    setEditing(item);
    form.setFieldsValue(item);
    setOpen(true);
  }

  async function removeSelected() {
    if (!pm) {
      message.error("仅产品经理可修改知识手册");
      return;
    }
    const item = hits.find((a) => a.id === selectedId);
    if (!item) {
      message.warning("请先点选一条手册");
      return;
    }
    try {
      await api(`/api/knowledge/${item.id}`, { method: "DELETE" });
      message.success("已删除");
      setSelectedId(null);
      await loadList(q);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "删除失败");
    }
  }

  async function save(values: Article) {
    try {
      if (editing) {
        await api(`/api/knowledge/${editing.id}`, {
          method: "PUT",
          body: JSON.stringify(values),
        });
        message.success("已更新");
      } else {
        await api("/api/knowledge", {
          method: "POST",
          body: JSON.stringify(values),
        });
        message.success("已新增");
      }
      setOpen(false);
      await loadList(q);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "保存失败");
    }
  }

  return (
    <div className="page-wrap">
      <h1 className="page-title">知识手册</h1>
      <p className="page-desc">
        点标题进入全文。客服只读检索；产品经理可在上方增删改。
        {pm ? "（当前：产品经理，可编辑）" : "（当前：一线客服，只读）"}
      </p>

      {pm && (
        <div className="kb-toolbar">
          <Button type="primary" onClick={openCreate}>
            新增
          </Button>
          <Button onClick={openEditSelected}>编辑</Button>
          <Button danger onClick={() => void removeSelected()}>
            删除
          </Button>
          <Typography.Text type="secondary">
            先点选列表中的一条，再点编辑 / 删除
          </Typography.Text>
        </div>
      )}

      <Space wrap style={{ marginTop: pm ? 12 : 0 }}>
        <Input
          style={{ width: 280 }}
          value={q}
          placeholder="搜索或提问"
          onChange={(e) => setQ(e.target.value)}
        />
        <Button type="primary" onClick={() => void search()}>
          检索 / 辅助答复
        </Button>
      </Space>

      {assist && (
        <Typography.Paragraph style={{ marginTop: 16 }}>
          {assist.fallback ? "兜底：" : "模型："}
          {assist.answer}
        </Typography.Paragraph>
      )}

      <ul className="kb-link-list">
        {hits.length === 0 && <li className="kb-empty">暂无手册</li>}
        {hits.map((item) => {
          const preview =
            item.content.length > 48 ? `${item.content.slice(0, 48)}…` : item.content;
          return (
            <li
              key={item.id}
              className={`kb-link-item${selectedId === item.id ? " selected" : ""}`}
              onClick={() => setSelectedId(item.id)}
            >
              <Link className="kb-title-link" to={`/knowledge/${item.id}`}>
                {item.title}
              </Link>
              <span className="kb-meta">（{item.category || "通用"}）· {item.source}</span>
              <div className="kb-preview">{preview}</div>
            </li>
          );
        })}
      </ul>

      <Modal
        title={editing ? "编辑手册" : "新增手册"}
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        destroyOnHidden
        width={640}
      >
        <Form form={form} layout="vertical" onFinish={(v) => void save(v)}>
          <Form.Item name="title" label="标题" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          <Form.Item name="category" label="分类">
            <Input placeholder="理赔 / 时效 / 运费" />
          </Form.Item>
          <Form.Item name="source" label="出处" rules={[{ required: true }]}>
            <Input placeholder="手册-理赔-第3节" />
          </Form.Item>
          <Form.Item name="keywords" label="关键词">
            <Input placeholder="破损 保价" />
          </Form.Item>
          <Form.Item name="content" label="正文（完整版本）" rules={[{ required: true }]}>
            <Input.TextArea rows={10} />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
