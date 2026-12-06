import { Button, Form, Input, Modal, Select, Space, Table, Tag, Typography, message } from "antd";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, getUser, isPm } from "../api";

type DamageShot = {
  second?: number;
  label?: string;
  description?: string;
  imageUrl?: string;
};

type VideoAnalysisCard = {
  summary?: string;
  damage_situation?: string;
  damage_shots?: DamageShot[];
  frames?: { second?: number; imageUrl?: string }[];
  quality?: string;
  missing?: string[];
  checklist?: Record<string, boolean | null | undefined>;
  engine?: string;
  note?: string;
  needsHumanReview?: boolean;
};

type Ticket = {
  id: number;
  type: string;
  source: string;
  description: string;
  priority: string;
  status: string;
  owner: string;
  created_at: string;
  videoAnalysis?: VideoAnalysisCard | null;
  hasVideoAnalysis?: boolean;
};

const TYPES = [
  "破损理赔",
  "丢件理赔",
  "退款申诉",
  "查件求助",
  "时效咨询",
  "运费争议",
  "功能诉求",
  "流程优化",
  "转人工跟进",
  "其他",
];
const SOURCES = ["客服会话", "销售反馈", "内部发现", "客户邮件", "其他"];
const PRIORITIES = ["Must", "Should", "Could", "Won't"];
const STATUSES = ["待确认", "处理中", "已上线", "已驳回"];
const NEXT_STATUS: Record<string, string[]> = {
  待确认: ["处理中", "已驳回"],
  处理中: ["已上线", "已驳回"],
  已上线: [],
  已驳回: [],
};

function tri(v: boolean | null | undefined) {
  if (v === true) return "是";
  if (v === false) return "否";
  return "待核";
}

export function TicketsPage() {
  const [searchParams] = useSearchParams();
  const highlightId = Number(searchParams.get("id") || 0) || null;
  const me = getUser();
  const pm = isPm();

  const [rows, setRows] = useState<Ticket[]>([]);
  const [status, setStatus] = useState<string | undefined>();
  const [priority, setPriority] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState<Ticket | null>(null);
  const [form] = Form.useForm();

  async function load(nextStatus = status, nextPriority = priority) {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (nextStatus) qs.set("status", nextStatus);
      if (nextPriority) qs.set("priority", nextPriority);
      const path = qs.toString() ? `/api/tickets?${qs}` : "/api/tickets";
      const data = await api<Ticket[]>(path);
      setRows(data);
      if (highlightId) {
        const hit = data.find((r) => r.id === highlightId);
        if (hit?.hasVideoAnalysis) setDetail(hit);
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function openDetail(id: number) {
    try {
      const data = await api<Ticket>(`/api/tickets/${id}`);
      setDetail(data);
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载详情失败");
    }
  }

  async function createTicket(values: {
    type: string;
    priority: string;
    description: string;
    source?: string;
  }) {
    try {
      await api<Ticket>("/api/tickets", {
        method: "POST",
        body: JSON.stringify({
          type: values.type,
          priority: values.priority,
          description: values.description,
          source: values.source || "其他",
          owner: me?.displayName || "待分派",
        }),
      });
      message.success("已创建");
      setOpen(false);
      form.resetFields();
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "创建失败");
    }
  }

  async function changeStatus(id: number, next: string) {
    try {
      await api<Ticket>(`/api/tickets/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: next }),
      });
      message.success(`已改为${next}`);
      await load();
    } catch (e) {
      message.error(e instanceof Error ? e.message : "改状态失败");
    }
  }

  const columns = useMemo(
    () => [
      { title: "编号", dataIndex: "id", width: 72 },
      { title: "类型", dataIndex: "type", width: 100 },
      { title: "来源", dataIndex: "source", width: 100 },
      {
        title: "描述",
        dataIndex: "description",
        render: (text: string, row: Ticket) => (
          <Button type="link" style={{ padding: 0, height: "auto", whiteSpace: "normal", textAlign: "left" }} onClick={() => void openDetail(row.id)}>
            {text}
          </Button>
        ),
      },
      {
        title: "视频",
        width: 88,
        render: (_: unknown, row: Ticket) =>
          row.hasVideoAnalysis ? <Tag color="green">有分析</Tag> : <span style={{ color: "#94a3b8" }}>—</span>,
      },
      { title: "优先级", dataIndex: "priority", width: 90 },
      { title: "状态", dataIndex: "status", width: 90 },
      { title: "负责人", dataIndex: "owner", width: 100 },
      { title: "创建时间", dataIndex: "created_at", width: 170 },
      {
        title: "操作",
        width: 300,
        render: (_: unknown, row: Ticket) => {
          const nexts = NEXT_STATUS[row.status] || [];
          return (
            <Space wrap>
              <Button size="small" onClick={() => void openDetail(row.id)}>
                查看
              </Button>
              <Link to={`/desk?ticket=${row.id}`}>进入会话</Link>
              {nexts.map((s) => (
                <Button key={s} size="small" onClick={() => changeStatus(row.id, s)}>
                  {s}
                </Button>
              ))}
              {!nexts.length && <span style={{ color: "#94a3b8" }}>无下一步</span>}
            </Space>
          );
        },
      },
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [status, priority],
  );

  const va = detail?.videoAnalysis;

  return (
    <div className="page-wrap">
      <h1 className="page-title">需求卡</h1>
      <p className="page-desc">
        {pm
          ? "产品经理：可查看全部一线客服的需求卡。"
          : `一线客服：只显示负责人是「${me?.displayName || "我"}」的需求卡。`}
        点「查看」可打开诉求说明、破裂情况、破裂图与多模态参考分析（需人工核对）。
      </p>

      <Space wrap style={{ margin: "12px 0" }}>
        <Select
          allowClear
          placeholder="状态"
          style={{ width: 140 }}
          value={status}
          options={STATUSES.map((s) => ({ value: s, label: s }))}
          onChange={(v) => setStatus(v)}
        />
        <Select
          allowClear
          placeholder="优先级"
          style={{ width: 140 }}
          value={priority}
          options={PRIORITIES.map((s) => ({ value: s, label: s }))}
          onChange={(v) => setPriority(v)}
        />
        <Button type="primary" onClick={() => load()}>
          查询
        </Button>
        <Button onClick={() => setOpen(true)}>新建</Button>
      </Space>

      <Table
        rowKey="id"
        loading={loading}
        dataSource={rows}
        pagination={false}
        columns={columns}
        rowClassName={(row) => (highlightId && row.id === highlightId ? "ticket-highlight" : "")}
      />

      <Modal
        title="新建需求卡"
        open={open}
        onCancel={() => setOpen(false)}
        onOk={() => form.submit()}
        destroyOnHidden
      >
        <Form form={form} layout="vertical" onFinish={createTicket} initialValues={{ source: "其他", priority: "Should" }}>
          <Form.Item name="type" label="类型" rules={[{ required: true, message: "选类型" }]}>
            <Select options={TYPES.map((s) => ({ value: s, label: s }))} />
          </Form.Item>
          <Form.Item name="priority" label="优先级" rules={[{ required: true, message: "选优先级" }]}>
            <Select options={PRIORITIES.map((s) => ({ value: s, label: s }))} />
          </Form.Item>
          <Form.Item name="description" label="描述" rules={[{ required: true, message: "写描述" }]}>
            <Input.TextArea rows={3} />
          </Form.Item>
          <Form.Item name="source" label="来源">
            <Select options={SOURCES.map((s) => ({ value: s, label: s }))} />
          </Form.Item>
          <p style={{ color: "#94a3b8", margin: 0 }}>状态固定待确认；负责人固定待分派。不要选手填状态。</p>
        </Form>
      </Modal>

      <Modal
        title={detail ? `需求卡 #${detail.id}` : "需求卡详情"}
        open={!!detail}
        onCancel={() => setDetail(null)}
        footer={[
          detail ? (
            <Link key="desk" to={`/desk?ticket=${detail.id}`}>
              <Button>进入会话</Button>
            </Link>
          ) : null,
          <Button key="close" type="primary" onClick={() => setDetail(null)}>
            关闭
          </Button>,
        ]}
        width={720}
        destroyOnHidden
      >
        {detail && (
          <div className="ticket-detail">
            <Typography.Paragraph>
              <Tag>{detail.type}</Tag>
              <Tag>{detail.status}</Tag>
              <Tag>{detail.priority}</Tag>
              {detail.hasVideoAnalysis && <Tag color="orange">视频已转人工核对</Tag>}
            </Typography.Paragraph>
            <Typography.Title level={5}>诉求说明</Typography.Title>
            <Typography.Paragraph style={{ whiteSpace: "pre-wrap" }}>{detail.description}</Typography.Paragraph>

            {va ? (
              <>
                <Typography.Title level={5}>破裂情况（多模态参考）</Typography.Title>
                <Typography.Paragraph>{va.damage_situation || "—"}</Typography.Paragraph>
                <Typography.Paragraph type="secondary">{va.summary}</Typography.Paragraph>
                {va.checklist && (
                  <Space wrap style={{ marginBottom: 12 }}>
                    <Tag>外箱破损：{tri(va.checklist.has_outer_damage)}</Tag>
                    <Tag>开箱过程：{tri(va.checklist.shows_unboxing)}</Tag>
                    <Tag>内件损坏：{tri(va.checklist.shows_inner_damage)}</Tag>
                    <Tag>运单入镜：{tri(va.checklist.tracking_visible)}</Tag>
                    <Tag>画质：{va.quality || "unknown"}</Tag>
                    <Tag>{va.engine || "n/a"}</Tag>
                  </Space>
                )}

                <Typography.Title level={5}>破裂图 / 明显破损时刻</Typography.Title>
                {(va.damage_shots || []).length === 0 && (
                  <Typography.Text type="secondary">暂无标注破裂时刻，请人工看下方抽帧。</Typography.Text>
                )}
                <div className="video-shot-list">
                  {(va.damage_shots || []).map((s, i) => (
                    <div key={`${s.imageUrl}-${i}`} className="video-shot-item">
                      {s.imageUrl && <img src={s.imageUrl} alt={s.label || "破裂图"} />}
                      <div>
                        <div>
                          <Tag color="red">{s.second ?? "?"} 秒</Tag>
                          <strong>{s.label || "破损迹象"}</strong>
                        </div>
                        <div className="staff-only">{s.description}</div>
                      </div>
                    </div>
                  ))}
                </div>

                <Typography.Title level={5}>全部抽帧</Typography.Title>
                <div className="video-frames">
                  {(va.frames || []).map((f, i) => (
                    <div key={`${f.imageUrl}-${i}`} className="video-frame-wrap">
                      {f.imageUrl && <img src={f.imageUrl} alt="抽帧" className="video-frame-thumb" />}
                      <span>{f.second ?? "?"}s</span>
                    </div>
                  ))}
                </div>
                {(va.missing || []).length > 0 && (
                  <>
                    <Typography.Title level={5}>待补材料</Typography.Title>
                    <ul>
                      {(va.missing || []).map((m) => (
                        <li key={m}>{m}</li>
                      ))}
                    </ul>
                  </>
                )}
                <Typography.Paragraph type="secondary">{va.note || "仅供人工参考，不自动判赔。"}</Typography.Paragraph>
              </>
            ) : (
              <Typography.Text type="secondary">本卡尚未挂载视频多模态分析。</Typography.Text>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
