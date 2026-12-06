import { Layout, Menu, Button, Space, Typography, Tooltip } from "antd";
import { useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { clearToken, getUser } from "../api";

const { Header, Sider, Content } = Layout;

const NAV = [
  { key: "/desk", label: "人工客服台", short: "台" },
  { key: "/tickets", label: "需求卡", short: "卡" },
  { key: "/analytics", label: "效果看板", short: "板" },
  { key: "/knowledge", label: "知识手册", short: "册" },
  { key: "/track", label: "物流追踪", short: "踪" },
];

const COLLAPSE_KEY = "cs_sider_collapsed";

export function AppLayout() {
  const nav = useNavigate();
  const loc = useLocation();
  const user = getUser();
  const deskMode = loc.pathname.startsWith("/desk");
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === "1";
    } catch {
      return false;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      /* ignore */
    }
  }, [collapsed]);

  const items = NAV.map((it) => ({
    key: it.key,
    title: it.label,
    label: collapsed ? (
      <Tooltip title={it.label} placement="right">
        <span className="app-menu-short">{it.short}</span>
      </Tooltip>
    ) : (
      it.label
    ),
  }));

  return (
    <Layout className={`app-shell${deskMode ? " app-shell--desk" : ""}${collapsed ? " app-shell--sider-collapsed" : ""}`}>
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        width={220}
        collapsedWidth={72}
        theme="light"
        className="app-sider"
        trigger={null}
      >
        <div className={`app-brand${collapsed ? " app-brand--collapsed" : ""}`}>
          {collapsed ? (
            <Tooltip title="物流客服平台" placement="right">
              <span className="app-brand-mark">物</span>
            </Tooltip>
          ) : (
            <>
              物流客服平台
              <div className="app-brand-sub">知识库 · 诉求管理</div>
            </>
          )}
        </div>
        <Menu
          className="app-menu"
          mode="inline"
          inlineCollapsed={collapsed}
          selectedKeys={[loc.pathname.startsWith("/tickets") ? "/tickets" : loc.pathname]}
          items={items}
          onClick={({ key }) => nav(key)}
        />
        <div className="app-sider-foot">
          <Button
            type="text"
            className="app-sider-toggle"
            block
            onClick={() => setCollapsed((v) => !v)}
            title={collapsed ? "展开菜单" : "收起菜单"}
          >
            {collapsed ? "»" : "« 收起"}
          </Button>
        </div>
      </Sider>
      <Layout className="app-main" style={{ background: "var(--cui-white)" }}>
        <Header className="app-header">
          <Space size={12}>
            <Button
              type="text"
              className="app-header-toggle"
              onClick={() => setCollapsed((v) => !v)}
              title={collapsed ? "展开侧栏" : "收起侧栏"}
            >
              {collapsed ? "☰" : "☰"}
            </Button>
            <Typography.Text style={{ color: "var(--hetian-soft)" }}>
              只给带出处的参考答复，不自动判定物流结论
            </Typography.Text>
          </Space>
          <Space>
            {user && (
              <Typography.Text style={{ color: "var(--hetian)" }}>
                {user.displayName}（{user.role === "pm" ? "产品经理" : "一线客服"}）
              </Typography.Text>
            )}
            <Button
              onClick={async () => {
                try {
                  const token = localStorage.getItem("cs_token");
                  if (token) {
                    await fetch("/api/auth/logout", {
                      method: "POST",
                      headers: { Authorization: `Bearer ${token}` },
                    });
                  }
                } catch {
                  /* ignore */
                }
                clearToken();
                nav("/login", { replace: true });
              }}
            >
              退出
            </Button>
          </Space>
        </Header>
        <Content className={`app-content${deskMode ? " app-content--desk" : ""}`}>
          <div className={`app-panel${deskMode ? " app-panel--desk" : ""}`}>
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  );
}
