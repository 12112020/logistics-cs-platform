import { Area, Column, DualAxes, Pie, Rose } from "@ant-design/plots";
import { Alert, Button, Card, Col, Row, Select, Space, Table, Tag, Typography, message } from "antd";
import { useEffect, useMemo, useState } from "react";
import { api, isPm } from "../api";

type Kpi = {
  key: string;
  name: string;
  value: number | null;
  unit: string;
  target: string;
  tone: string;
  definition: string;
};
type NamedCount = { name: string; value: number };
type DailyPoint = { date: string; created: number; confirmed: number };
type CsAnalytics = {
  view?: string;
  sample: {
    sessions: number;
    tickets: number;
    modelSessions?: number;
    ruleSessions?: number;
    humanSessions?: number;
    ticketCards?: number;
  };
  kpis: Kpi[];
  funnel: NamedCount[];
  byStatus: NamedCount[];
  byType?: NamedCount[];
  byScene?: NamedCount[];
  byOwner?: NamedCount[];
  byPriority?: NamedCount[];
  aging?: NamedCount[];
  daily?: DailyPoint[];
  unmatchedTopics: { name: string; count: number; suggestHandbook: boolean }[];
};
type CsRow = {
  username: string;
  displayName: string;
  sessions: number;
  humanRelated: number;
  ticketCards: number;
  ticketsOwned: number;
  daily: { date: string; sessions: number; tickets: number }[];
};
type PmAnalytics = {
  view: "pm_team";
  team: CsRow[];
  totals: {
    agents: number;
    sessions: number;
    ticketCards: number;
    ticketsOwned: number;
  };
};

const SOURCES = ["客服会话", "销售反馈", "内部发现", "客户邮件", "其他"];
/** 底部公开图表：多彩，避免一片绿 */
const CHART_COLORS = [
  "#5B8FF9",
  "#61DDAA",
  "#F6BD16",
  "#E8684A",
  "#6F5EF9",
  "#78D3F8",
  "#9661BC",
  "#FF9D4D",
];
const STATUS_COLORS = ["#5B8FF9", "#F6BD16", "#61DDAA", "#E8684A"];
const FUNNEL_COLORS = ["#5B8FF9", "#69C0FF", "#61DDAA", "#F6BD16", "#FF9D4D", "#E8684A", "#9661BC", "#9270CA"];
const KPI_ACCENTS = ["#5B8FF9", "#61DDAA", "#F6BD16", "#E8684A"];

function ChartTitle({ children }: { children: string }) {
  return (
    <div className="analytics-chart-title">
      <span className="dot" />
      {children}
    </div>
  );
}

function KpiCard({ item, accent }: { item: Kpi; accent: string }) {
  const display =
    item.value == null ? "样本不足" : `${item.value}${item.unit === "%" ? "%" : item.unit || ""}`;
  return (
    <Card size="small" className="analytics-kpi" style={{ borderTop: `3px solid ${accent}` }}>
      <Typography.Text type="secondary" style={{ fontSize: 13 }}>
        {item.name}
      </Typography.Text>
      <div className="analytics-kpi-value" style={{ color: accent }}>
        {display}
      </div>
      <Tag color="processing" style={{ marginInlineEnd: 0 }}>
        目标 {item.target}
      </Tag>
      <Typography.Paragraph
        type="secondary"
        style={{ margin: "10px 0 0", fontSize: 12, lineHeight: 1.5 }}
        ellipsis={{ rows: 2, tooltip: item.definition }}
      >
        {item.definition}
      </Typography.Paragraph>
    </Card>
  );
}

export function AnalyticsPage() {
  const pm = isPm();
  const [days, setDays] = useState("14");
  const [source, setSource] = useState<string | undefined>();
  const [csData, setCsData] = useState<CsAnalytics | null>(null);
  const [pmData, setPmData] = useState<PmAnalytics | null>(null);
  const [summary, setSummary] = useState<string>("");
  const [summaryLoading, setSummaryLoading] = useState(false);

  async function load(nextDays = days, nextSource = source) {
    try {
      const qs = new URLSearchParams({ days: nextDays });
      if (!pm && nextSource) qs.set("source", nextSource);
      // 默认拉运营大盘；团队席位需 ?view=team
      const res = await api<CsAnalytics | PmAnalytics>(`/api/analytics?${qs}`);
      if ((res as PmAnalytics).view === "pm_team") {
        setPmData(res as PmAnalytics);
        setCsData(null);
      } else {
        setCsData(res as CsAnalytics);
        setPmData(null);
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : "加载失败");
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadSummary() {
    setSummaryLoading(true);
    try {
      const qs = new URLSearchParams();
      if (days) qs.set("days", days);
      if (source) qs.set("source", source);
      const res = await api<{ summary: string }>(`/api/analytics/summary?${qs}`, {
        method: "POST",
      });
      setSummary(res.summary || "");
    } catch (e) {
      message.error(e instanceof Error ? e.message : "总结生成失败");
    } finally {
      setSummaryLoading(false);
    }
  }

  const trendConfig = useMemo(() => {
    const data = (csData?.daily ?? []).flatMap((d) => [
      { date: d.date, type: "新建需求卡", value: d.created },
      { date: d.date, type: "已确认", value: d.confirmed },
    ]);
    return {
      data,
      xField: "date",
      yField: "value",
      colorField: "type",
      shapeField: "smooth",
      stack: false,
      scale: { color: { range: ["#5B8FF9", "#E8684A"] } },
      style: {
        fillOpacity: 0.28,
        lineWidth: 2,
      },
      axis: { y: { title: false }, x: { title: false } },
      legend: { color: { position: "top" } },
      tooltip: {
        title: (d: { date: string }) => d.date,
        items: [{ field: "value", name: "数量" }],
      },
      height: 300,
    };
  }, [csData?.daily]);

  const ownerDualConfig = useMemo(() => {
    const owners = (csData?.byOwner ?? []).slice(0, 6);
    const total = owners.reduce((s, d) => s + d.value, 0) || 1;
    const colData = owners.map((d) => ({ name: d.name, 卡量: d.value }));
    const lineData = owners.map((d) => ({
      name: d.name,
      占比: Math.round((d.value / total) * 1000) / 10,
    }));
    return {
      xField: "name",
      legend: { color: { position: "top" } },
      children: [
        {
          data: colData,
          type: "interval" as const,
          yField: "卡量",
          style: { fill: "#5B8FF9", radiusTopLeft: 4, radiusTopRight: 4 },
          axis: { y: { title: "卡量", position: "left" } },
        },
        {
          data: lineData,
          type: "line" as const,
          yField: "占比",
          style: { stroke: "#E8684A", lineWidth: 2 },
          axis: { y: { title: "占比%", position: "right" } },
          scale: { y: { independent: true } },
        },
      ],
      height: 300,
    };
  }, [csData?.byOwner]);

  const roseConfig = useMemo(() => {
    // 优先用会话场景（查件/退款/转人工/破损…），避免只有「破损+其他」
    const raw = (csData?.byScene ?? csData?.byType ?? []).filter((d) => d.value > 0);
    const data = raw.length ? raw : [{ name: "暂无数据", value: 1 }];
    return {
      data,
      xField: "name",
      yField: "value",
      colorField: "name",
      innerRadius: 0.18,
      legend: { color: { position: "top", layout: { justifyContent: "center" } } },
      scale: { color: { range: CHART_COLORS } },
      label: {
        text: (d: NamedCount) => `${d.name}\n${d.value}`,
        style: { fontSize: 11, fill: "#4a5c54" },
      },
      tooltip: {
        title: (d: NamedCount) => d.name,
        items: [{ field: "value", name: "数量" }],
      },
      height: 320,
    };
  }, [csData?.byScene, csData?.byType]);

  const statusDonutConfig = useMemo(() => {
    const data = (csData?.byStatus ?? []).filter((d) => d.value > 0);
    const chartData = data.length ? data : [{ name: "暂无数据", value: 1 }];
    return {
      data: chartData,
      angleField: "value",
      colorField: "name",
      innerRadius: 0.64,
      legend: { color: { position: "bottom" } },
      scale: { color: { range: STATUS_COLORS } },
      label: {
        text: (d: NamedCount) => (d.name === "暂无数据" ? "" : `${d.name} ${d.value}`),
        position: "outside" as const,
        transform: [{ type: "contrastReverse" }],
        style: { fontSize: 11, fill: "#4a5c54" },
      },
      annotations: data.length
        ? [
            {
              type: "text",
              style: {
                text: "状态\n分布",
                x: "50%",
                y: "50%",
                textAlign: "center",
                fontSize: 14,
                fontWeight: 600,
                fill: "#333",
              },
            },
          ]
        : [],
      height: 320,
    };
  }, [csData?.byStatus]);

  const topicDualConfig = useMemo(() => {
    const topics = csData?.unmatchedTopics ?? [];
    const col = topics.map((t, i) => ({
      name: t.name,
      数量: t.count,
      color: CHART_COLORS[i % CHART_COLORS.length],
    }));
    const max = Math.max(...topics.map((t) => t.count), 1);
    const line = topics.map((t) => ({
      name: t.name,
      热度: Math.round((t.count / max) * 100),
    }));
    return {
      xField: "name",
      legend: { color: { position: "top" } },
      children: [
        {
          data: col,
          type: "interval" as const,
          yField: "数量",
          colorField: "name",
          scale: { color: { range: CHART_COLORS } },
          style: { radiusTopLeft: 4, radiusTopRight: 4 },
        },
        {
          data: line,
          type: "line" as const,
          yField: "热度",
          style: { stroke: "#E8684A", lineWidth: 2 },
          scale: { y: { independent: true } },
          axis: { y: { position: "right", title: "热度" } },
        },
      ],
      height: 300,
    };
  }, [csData?.unmatchedTopics]);

  // 分流阶段：柱状看各阶段量，折线看阶段间走势（不是漏斗，是柱+折线组合）
  const funnelComboConfig = useMemo(() => {
    const stages = (csData?.funnel ?? []).filter((d) => d.value > 0);
    const col = stages.map((d, i) => ({
      name: d.name,
      数量: d.value,
      color: FUNNEL_COLORS[i % FUNNEL_COLORS.length],
    }));
    const line = stages.map((d) => ({ name: d.name, 走势: d.value }));
    return {
      xField: "name",
      legend: { color: { position: "top" } },
      children: [
        {
          data: col,
          type: "interval" as const,
          yField: "数量",
          colorField: "name",
          scale: { color: { range: FUNNEL_COLORS } },
          style: { radiusTopLeft: 4, radiusTopRight: 4 },
          axis: { y: { title: "数量", position: "left" } },
        },
        {
          data: line,
          type: "line" as const,
          yField: "走势",
          shapeField: "smooth",
          style: { stroke: "#E8684A", lineWidth: 2 },
          axis: { y: false },
          tooltip: {
            items: [{ field: "走势", name: "阶段走势" }],
          },
        },
        {
          data: line,
          type: "point" as const,
          yField: "走势",
          style: { fill: "#E8684A", r: 3 },
          tooltip: false,
        },
      ],
      height: 300,
    };
  }, [csData?.funnel]);

  const teamColumnConfig = useMemo(() => {
    const rows = pmData?.team ?? [];
    const data = rows.flatMap((a) => [
      { agent: a.displayName, metric: "会话", value: a.sessions },
      { agent: a.displayName, metric: "建卡会话", value: a.ticketCards },
      { agent: a.displayName, metric: "名下卡", value: a.ticketsOwned },
    ]);
    return {
      data,
      xField: "agent",
      yField: "value",
      colorField: "metric",
      group: true,
      legend: { color: { position: "top" } },
      scale: { color: { range: ["#1f6f66", "#5aa7c7", "#c9973b"] } },
      style: { radiusTopLeft: 4, radiusTopRight: 4 },
      height: 340,
    };
  }, [pmData?.team]);

  if (pmData?.view === "pm_team") {
    return (
      <div className="page-wrap analytics-page">
        <div className="analytics-hero">
          <div>
            <h1 className="page-title">效果看板 · 团队大盘</h1>
            <p className="page-desc">席位产出、建卡与名下需求卡一屏看清。</p>
          </div>
          <Select
            value={days}
            style={{ width: 120 }}
            options={[
              { value: "7", label: "近 7 天" },
              { value: "14", label: "近 14 天" },
            ]}
            onChange={(v) => {
              setDays(v);
              void load(v);
            }}
          />
        </div>
        <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
          {[
            { label: "席位", value: pmData?.totals.agents ?? 0, accent: "#1f6f66" },
            { label: "总会话", value: pmData?.totals.sessions ?? 0, accent: "#3d8b7a" },
            { label: "建卡会话", value: pmData?.totals.ticketCards ?? 0, accent: "#5aa7c7" },
            { label: "名下需求卡", value: pmData?.totals.ticketsOwned ?? 0, accent: "#c9973b" },
          ].map((m) => (
            <Col xs={12} md={6} key={m.label}>
              <Card size="small" className="analytics-kpi" style={{ borderTop: `3px solid ${m.accent}` }}>
                <Typography.Text type="secondary">{m.label}</Typography.Text>
                <div className="analytics-kpi-value" style={{ color: m.accent }}>
                  {m.value}
                </div>
              </Card>
            </Col>
          ))}
        </Row>
        <Card className="analytics-chart-card" size="small" title={<ChartTitle>席位产出对比</ChartTitle>}>
          <Column {...teamColumnConfig} />
        </Card>
        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          {(pmData?.team ?? []).map((agent) => (
            <Col xs={24} md={8} key={agent.username}>
              <Card
                size="small"
                className="analytics-chart-card"
                title={agent.displayName}
                extra={<Typography.Text type="secondary">{agent.username}</Typography.Text>}
              >
                <Space wrap>
                  <Tag color="green">会话 {agent.sessions}</Tag>
                  <Tag>转人工 {agent.humanRelated}</Tag>
                  <Tag color="blue">建卡 {agent.ticketCards}</Tag>
                  <Tag color="gold">名下卡 {agent.ticketsOwned}</Tag>
                </Space>
                <Table
                  style={{ marginTop: 12 }}
                  size="small"
                  pagination={false}
                  rowKey="date"
                  dataSource={agent.daily.filter((d) => d.sessions > 0 || d.tickets > 0).slice(-7)}
                  columns={[
                    { title: "日", dataIndex: "date", width: 72 },
                    { title: "会话", dataIndex: "sessions", width: 56 },
                    { title: "卡", dataIndex: "tickets", width: 56 },
                  ]}
                  locale={{ emptyText: "近几日暂无产出" }}
                />
              </Card>
            </Col>
          ))}
        </Row>
      </div>
    );
  }

  const sample = csData?.sample;

  return (
    <div className="page-wrap analytics-page">
      <div className="analytics-hero">
        <div>
          <h1 className="page-title">效果看板 · 运营大盘</h1>
          <p className="page-desc">趋势、场景构成、分流阶段与高频诉求——一屏看分流与需求卡质量。</p>
        </div>
        <Space wrap>
          <Select
            value={days}
            style={{ width: 120 }}
            options={[
              { value: "7", label: "近 7 天" },
              { value: "14", label: "近 14 天" },
            ]}
            onChange={(v) => {
              setDays(v);
              void load(v, source);
            }}
          />
          <Select
            allowClear
            placeholder="来源"
            style={{ width: 140 }}
            value={source}
            options={SOURCES.map((s) => ({ value: s, label: s }))}
            onChange={(v) => {
              setSource(v);
              void load(days, v);
            }}
          />
        </Space>
      </div>

      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        {[
          { label: "会话", value: sample?.sessions ?? 0 },
          { label: "模型/图引擎", value: sample?.modelSessions ?? 0 },
          { label: "转人工相关", value: sample?.humanSessions ?? 0 },
          { label: "写入需求卡", value: sample?.ticketCards ?? 0 },
        ].map((m) => (
          <Col xs={12} sm={6} key={m.label}>
            <div className="analytics-chip">
              <span>{m.label}</span>
              <strong>{m.value}</strong>
            </div>
          </Col>
        ))}
      </Row>

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="试点数据来自本系统分流会话与需求卡；图表用于看瓶颈，不代表生产承运商指标。"
      />

      <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
        {(csData?.kpis ?? []).map((item, idx) => (
          <Col xs={24} sm={12} lg={6} key={item.key}>
            <KpiCard item={item} accent={KPI_ACCENTS[idx % KPI_ACCENTS.length]} />
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]}>
        {pm ? (
          <>
            <Col xs={24} lg={12}>
              <Card
                className="analytics-chart-card"
                size="small"
                title={<ChartTitle>需求卡趋势</ChartTitle>}
                extra={<Tag color="purple">仅 PM</Tag>}
              >
                <Area {...trendConfig} />
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card
                className="analytics-chart-card"
                size="small"
                title={<ChartTitle>负责人卡量分析</ChartTitle>}
                extra={<Tag color="purple">仅 PM</Tag>}
              >
                <DualAxes {...ownerDualConfig} />
              </Card>
            </Col>
          </>
        ) : null}
        <Col xs={24} lg={12}>
          <Card
            className="analytics-chart-card"
            size="small"
            title={<ChartTitle>会话场景分布</ChartTitle>}
          >
            <Rose {...roseConfig} />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card
            className="analytics-chart-card"
            size="small"
            title={<ChartTitle>需求卡状态</ChartTitle>}
          >
            <Pie {...statusDonutConfig} />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card
            className="analytics-chart-card"
            size="small"
            title={<ChartTitle>分流阶段</ChartTitle>}
            extra={
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                柱=各阶段量 · 折线=阶段走势
              </Typography.Text>
            }
          >
            <DualAxes {...funnelComboConfig} />
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card
            className="analytics-chart-card"
            size="small"
            title={<ChartTitle>高频诉求（建议写进手册）</ChartTitle>}
            extra={
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                样本 {sample?.sessions ?? 0} 会话 · {sample?.tickets ?? 0} 工单
              </Typography.Text>
            }
          >
            <Typography.Paragraph type="secondary" style={{ margin: "0 0 8px", fontSize: 12 }}>
              统计「还在跟进/未闭环」的需求卡类型：出现越多，越建议优先补知识手册，减少重复问答。
            </Typography.Paragraph>
            <DualAxes {...topicDualConfig} />
          </Card>
        </Col>
      </Row>

      <Card
        className="analytics-chart-card analytics-summary-card"
        size="small"
        style={{ marginTop: 16 }}
        title={<ChartTitle>智能运营总结</ChartTitle>}
        extra={
          <Button type="primary" loading={summaryLoading} onClick={() => void loadSummary()}>
            {summary ? "重新生成" : "生成每日总结"}
          </Button>
        }
      >
        <Typography.Paragraph type="secondary" style={{ marginBottom: 12, fontSize: 13 }}>
          根据上方统计（会话场景、分流、高频诉求、KPI）调用大模型写一段可读总结与行动建议；不编造数字。
        </Typography.Paragraph>
        {summary ? (
          <div className="analytics-summary-body">{summary}</div>
        ) : (
          <Alert
            type="info"
            showIcon
            message="点击右上角「生成每日总结」，用大模型把看板数据收成几段话。"
          />
        )}
      </Card>
    </div>
  );
}
