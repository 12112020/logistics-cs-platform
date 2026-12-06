import { Button, Card, Form, Input, message } from "antd";
import { useNavigate } from "react-router-dom";
import { login, setToken, setUser } from "../api";

export function LoginPage() {
  const nav = useNavigate();

  async function onFinish(values: { username: string; password: string }) {
    try {
      const data = await login(values.username, values.password);
      setToken(data.token);
      setUser(data.user);
      message.success(`登录成功（${data.user.role === "pm" ? "产品经理" : "一线客服"}）`);
      nav("/desk", { replace: true });
    } catch (e) {
      message.error(e instanceof Error ? e.message : "登录失败");
    }
  }

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        background: "var(--cui-white, #f3f7f5)",
      }}
    >
      <Card
        title="物流客服平台 · 登录"
        style={{ width: 360, borderColor: "var(--jade-line, #d5e3dc)" }}
      >
        <Form layout="vertical" onFinish={onFinish}>
          <Form.Item name="username" label="账号" rules={[{ required: true, message: "请输入账号" }]}>
            <Input placeholder="请输入账号" autoComplete="username" />
          </Form.Item>
          <Form.Item name="password" label="密码" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block>
            登录
          </Button>
        </Form>
      </Card>
    </div>
  );
}
