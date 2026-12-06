import { Button, Typography } from "antd";
import { useNavigate } from "react-router-dom";
import { clearToken } from "../api";

export function HomePage() {
  const nav = useNavigate();
  return (
    <div style={{ padding: 24 }}>
      <Typography.Title level={3}>已登录</Typography.Title>
      <Typography.Paragraph>Day15 登录与路由守卫已通。</Typography.Paragraph>
      <Button
        onClick={() => {
          clearToken();
          nav("/login", { replace: true });
        }}
      >
        退出
      </Button>
    </div>
  );
}