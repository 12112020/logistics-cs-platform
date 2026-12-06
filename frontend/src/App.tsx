import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import { RequireAuth } from "./RequireAuth";
import { AppLayout } from "./layouts/AppLayout";
import { LoginPage } from "./pages/LoginPage";
import { DeskPage } from "./pages/DeskPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { KnowledgeDetailPage } from "./pages/KnowledgeDetailPage";
import { TicketsPage } from "./pages/TicketsPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { TrackPage } from "./pages/TrackPage";

export default function App() {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: "#3d8b7a",
          colorInfo: "#3d8b7a",
          colorText: "#4a5c54",
          colorTextSecondary: "#6b7c73",
          colorBgLayout: "#f3f7f5",
          colorBgContainer: "#f7faf8",
          colorBorder: "#d5e3dc",
          borderRadius: 10,
        },
      }}
    >
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            element={
              <RequireAuth>
                <AppLayout />
              </RequireAuth>
            }
          >
            <Route path="/desk" element={<DeskPage />} />
            <Route path="/tickets" element={<TicketsPage />} />
            <Route path="/knowledge" element={<KnowledgePage />} />
            <Route path="/knowledge/:id" element={<KnowledgeDetailPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/track" element={<TrackPage />} />
            <Route path="/" element={<Navigate to="/desk" replace />} />
          </Route>
          <Route path="*" element={<Navigate to="/desk" replace />} />
        </Routes>
      </BrowserRouter>
    </ConfigProvider>
  );
}
