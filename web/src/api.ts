export interface DocumentSummary {
  doc_id: string;
  kb_id: string | null;
  filename: string;
  file_type: string;
  chunk_count: number;
  total_tokens: number;
  created_at: string | null;
}

export interface KBStatus {
  kb_id: string | null;
  document_count: number;
  chunk_count: number;
  vector_count: number;
  collection: string;
  dim: number;
  index_ready: boolean;
  min_score: number;
  embedding_model: string;
  llm_model: string;
}

export interface CitationItem {
  index: number;
  doc_id: string | null;
  kb_id: string | null;
  chunk_id: number | null;
  chunk_index: number | null;
  filename: string | null;
  content: string;
  score: number;
}

export interface RAGAnswer {
  query: string;
  answer: string;
  citations: CitationItem[];
  refused: boolean;
  hit_count: number;
  top_score: number;
  citation_repaired: boolean;
  model: string;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  const body = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    throw new Error(body.message || body.detail || `请求失败 (${resp.status})`);
  }
  return body as T;
}

export const api = {
  getStatus(kbId?: string): Promise<KBStatus> {
    const qs = kbId ? `?kb_id=${encodeURIComponent(kbId)}` : "";
    return request<KBStatus>(`/api/v1/kb/status${qs}`);
  },
  listDocuments(kbId?: string): Promise<{ document_count: number; documents: DocumentSummary[] }> {
    const qs = kbId ? `?kb_id=${encodeURIComponent(kbId)}` : "";
    return request(`/api/v1/kb/documents${qs}`);
  },
  async upload(file: File, kbId?: string): Promise<{ doc_id: string; chunk_count: number }> {
    const form = new FormData();
    form.append("file", file);
    if (kbId) form.append("kb_id", kbId);
    return request("/api/v1/documents/parse", { method: "POST", body: form });
  },
  deleteDocument(docId: string): Promise<{ doc_id: string; deleted_chunks: number }> {
    return request(`/api/v1/kb/documents/${encodeURIComponent(docId)}`, { method: "DELETE" });
  },
  reindex(payload: { kb_id?: string; doc_id?: string; recreate?: boolean }): Promise<{
    document_count: number;
    chunk_count: number;
    indexed_count: number;
    collection: string;
    dim: number;
    recreated: boolean;
  }> {
    return request("/api/v1/kb/reindex", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  answer(payload: { query: string; top_k?: number; kb_id?: string }): Promise<RAGAnswer> {
    return request("/api/v1/rag/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
};
