import { Alert, Button, Input, Space, Steps, Tag, Typography, message } from "antd";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";

type Point = { name: string; time?: string; status?: string; lng?: number; lat?: number };
type Track = {
  trackingNumber: string;
  status: string;
  currentLocation: Point;
  route: Point[];
  eta: string;
  mock?: boolean;
};

const nodeIcon = L.divIcon({
  className: "track-marker",
  html: '<span class="track-marker-dot"></span>',
  iconSize: [16, 16],
  iconAnchor: [8, 8],
});

const currentIcon = L.divIcon({
  className: "track-marker track-marker-current",
  html: '<span class="track-marker-pulse"></span><span class="track-marker-dot current"></span>',
  iconSize: [22, 22],
  iconAnchor: [11, 11],
});

function RouteMap({ route, current }: { route: Point[]; current: Point }) {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);

  useEffect(() => {
    if (!boxRef.current) return;

    const points = route.filter(
      (p): p is Point & { lng: number; lat: number } =>
        typeof p.lng === "number" && typeof p.lat === "number",
    );
    if (!points.length) return;

    if (mapRef.current) {
      mapRef.current.remove();
      mapRef.current = null;
    }

    const map = L.map(boxRef.current, {
      zoomControl: true,
      attributionControl: true,
    });
    mapRef.current = map;

    // 国内可访问的街道底图（演示用）；轨迹节点坐标仍是种子数据
    L.tileLayer(
      "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
      {
        maxZoom: 18,
        subdomains: "1234",
        attribution: "街道底图 · 轨迹为演示数据",
      },
    ).addTo(map);

    const latlngs = points.map((p) => L.latLng(p.lat, p.lng));
    const line = L.polyline(latlngs, {
      color: "#3d8b7a",
      weight: 4,
      opacity: 0.9,
      dashArray: "8 6",
    }).addTo(map);

    const curIdx = points.findIndex(
      (p) =>
        (typeof current.lng === "number" &&
          typeof current.lat === "number" &&
          Math.abs(p.lng - current.lng) < 0.01 &&
          Math.abs(p.lat - current.lat) < 0.01) ||
        (current.name && p.name === current.name),
    );
    const activeIdx = curIdx >= 0 ? curIdx : points.length - 1;

    points.forEach((p, i) => {
      const marker = L.marker([p.lat, p.lng], {
        icon: i === activeIdx ? currentIcon : nodeIcon,
      }).addTo(map);
      marker.bindPopup(
        `<strong>${p.name}</strong><br/>${p.status || ""} ${p.time || ""}`.trim(),
      );
    });

    map.fitBounds(line.getBounds().pad(0.25));

    // Leaflet 在容器刚挂载时有时需要延后刷新尺寸
    const t = window.setTimeout(() => map.invalidateSize(), 80);
    return () => {
      window.clearTimeout(t);
      map.remove();
      mapRef.current = null;
    };
  }, [route, current]);

  return (
    <div className="track-map">
      <div className="track-map-caption">真实街道底图 · 运单轨迹为演示</div>
      <div ref={boxRef} className="track-map-canvas" />
    </div>
  );
}

export function TrackPage() {
  const nav = useNavigate();
  const [numbers, setNumbers] = useState<string[]>([]);
  const [trackingNumber, setTrackingNumber] = useState("SF123456789");
  const [track, setTrack] = useState<Track | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api<{ numbers: string[] }>("/api/track")
      .then((d) => setNumbers(d.numbers))
      .catch((e: unknown) => message.error(e instanceof Error ? e.message : "加载失败"));
  }, []);

  async function search(no: string) {
    const text = no.trim();
    if (!text) {
      message.error("请输入运单号");
      return;
    }
    setLoading(true);
    try {
      const data = await api<Track>(`/api/track/${encodeURIComponent(text)}`);
      setTrack(data);
    } catch (e) {
      setTrack(null);
      message.error(e instanceof Error ? e.message : "查询失败");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page-wrap">
      <h1 className="page-title">物流追踪</h1>
      <p className="page-desc">真实街道底图 + 演示运单轨迹。不接真实承运商 API。</p>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="底图是真街道；节点/ETA 仍是演示数据。可点下方演示单号一键查询。"
      />
      <Space wrap style={{ marginBottom: 12 }}>
        <Input
          style={{ width: 220 }}
          value={trackingNumber}
          onChange={(e) => setTrackingNumber(e.target.value)}
          placeholder="运单号"
        />
        <Button type="primary" loading={loading} onClick={() => void search(trackingNumber)}>
          查询
        </Button>
        <Button onClick={() => nav("/desk")}>回客服台</Button>
      </Space>
      <Space wrap style={{ marginBottom: 16 }}>
        {numbers.map((n) => (
          <Tag
            key={n}
            className="tag-soft-jade"
            style={{ cursor: "pointer" }}
            onClick={() => {
              setTrackingNumber(n);
              void search(n);
            }}
          >
            {n}
          </Tag>
        ))}
      </Space>
      {!track && <Typography.Text type="secondary">暂无轨迹，请输入或点演示单号。</Typography.Text>}
      {track && (
        <>
          <Space style={{ marginBottom: 12 }} wrap>
            <Tag color="processing">{track.status}</Tag>
            <Typography.Text>ETA：{track.eta}</Typography.Text>
            <Typography.Text type="secondary">演示数据</Typography.Text>
            <Typography.Text>当前位置：{track.currentLocation?.name || "—"}</Typography.Text>
          </Space>
          <RouteMap route={track.route} current={track.currentLocation} />
          <Steps
            style={{ marginTop: 16 }}
            direction="vertical"
            size="small"
            current={Math.max(0, track.route.length - 2)}
            items={track.route.map((p) => ({
              title: p.name,
              description: `${p.status || ""} ${p.time || ""}`.trim(),
            }))}
          />
        </>
      )}
    </div>
  );
}
