import { Button, Typography, message } from "antd";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api";

type Article = {
  id: number;
  title: string;
  content: string;
  source: string;
  category?: string;
  keywords?: string;
};

export function KnowledgeDetailPage() {
  const { id } = useParams();
  const [article, setArticle] = useState<Article | null>(null);

  useEffect(() => {
    if (!id) return;
    api<Article>(`/api/knowledge/${id}`)
      .then(setArticle)
      .catch((e: unknown) => message.error(e instanceof Error ? e.message : "加载失败"));
  }, [id]);

  if (!article) {
    return (
      <div className="page-wrap">
        <Typography.Text type="secondary">加载中…</Typography.Text>
      </div>
    );
  }

  return (
    <div className="page-wrap">
      <Link to="/knowledge">
        <Button style={{ marginBottom: 12 }}>← 返回知识手册</Button>
      </Link>
      <h1 className="page-title">{article.title}</h1>
      <p className="page-desc">
        {article.category || "通用"} · 出处：{article.source}
        {article.keywords ? ` · 关键词：${article.keywords}` : ""}
      </p>
      <article className="kb-full">
        <pre className="kb-full-body">{article.content}</pre>
      </article>
    </div>
  );
}
