<template>
  <div class="layout">
    <header class="topbar">
      <div>
        <div class="brand-name">企业知识库 RAG 问答 · 管理后台</div>
        <div class="brand-sub">B-F05 带引用回答 / B-F07 知识库后台 CRUD</div>
      </div>
      <div class="topbar-controls">
        <label for="kb-id">知识库 ID</label>
        <input id="kb-id" v-model="kbId" type="text" placeholder="如 demo-kb（留空为全部）" style="width: 190px" />
        <button @click="refreshAll">刷新</button>
      </div>
    </header>

    <nav class="tabs">
      <button class="tab" :class="{ active: tab === 'docs' }" @click="tab = 'docs'">文档管理</button>
      <button class="tab" :class="{ active: tab === 'qa' }" @click="tab = 'qa'">带引用问答</button>
    </nav>

    <main class="content">
      <section class="stats">
        <div class="stat-card">
          <div class="stat-label">文档数</div>
          <div class="stat-value">{{ status?.document_count ?? '-' }}</div>
          <div class="stat-hint">{{ kbId || '全部知识库' }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">切片数</div>
          <div class="stat-value">{{ status?.chunk_count ?? '-' }}</div>
          <div class="stat-hint">chunks 表聚合</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">向量数</div>
          <div class="stat-value">{{ status?.vector_count ?? '-' }}</div>
          <div class="stat-hint">{{ status?.collection || 'rag_chunks' }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">索引状态</div>
          <div class="stat-value" :class="status?.index_ready ? 'ok' : 'warn'">
            {{ status ? (status.index_ready ? '就绪' : '未就绪') : '-' }}
          </div>
          <div class="stat-hint">门禁阈值 {{ status?.min_score ?? '-' }}</div>
        </div>
      </section>

      <div v-if="error" class="banner error">{{ error }}</div>
      <div v-if="notice" class="banner info">{{ notice }}</div>

      <section v-if="tab === 'docs'" class="page-card">
        <div class="toolbar">
          <div class="toolbar-title">文档与索引</div>
          <div class="toolbar-actions">
            <input ref="fileInput" type="file" accept=".pdf,.docx,.txt,.md" />
            <button class="primary" :disabled="busy" @click="uploadAndParse">上传并解析切片</button>
            <button :disabled="busy" @click="reindex(false)">重建当前范围索引</button>
            <button :disabled="busy" @click="reindex(true)">全量重建（recreate）</button>
          </div>
        </div>
        <p class="muted">支持 PDF / Word(docx) / TXT / MD，单文件 ≤10MB；point id = chunk_id，重复重建幂等。</p>

        <table>
          <thead>
            <tr>
              <th>文件名</th>
              <th>类型</th>
              <th>知识库</th>
              <th>切片数</th>
              <th>Tokens</th>
              <th>入库时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="doc in documents" :key="doc.doc_id">
              <td>{{ doc.filename }}<div class="code">{{ doc.doc_id.slice(0, 12) }}</div></td>
              <td>{{ doc.file_type }}</td>
              <td>{{ doc.kb_id || '-' }}</td>
              <td>{{ doc.chunk_count }}</td>
              <td>{{ doc.total_tokens }}</td>
              <td class="muted">{{ formatTime(doc.created_at) }}</td>
              <td><button class="danger" :disabled="busy" @click="removeDoc(doc)">删除</button></td>
            </tr>
            <tr v-if="!documents.length"><td colspan="7" class="empty">暂无文档，先上传一份或核对知识库 ID</td></tr>
          </tbody>
        </table>
      </section>

      <section v-else class="page-card">
        <div class="toolbar">
          <div class="toolbar-title">带引用问答（无依据兜底拒答）</div>
          <div class="toolbar-actions">
            <label class="muted" for="top-k">Top-K</label>
            <input id="top-k" v-model.number="topK" type="number" min="1" max="20" style="width: 72px" />
          </div>
        </div>
        <div class="qa-input-row">
          <input v-model="question" type="text" placeholder="例如：年假有几天？/ 公司如何发射火箭？" @keyup.enter="ask" />
          <button class="primary" :disabled="busy || !question.trim()" @click="ask">提问</button>
        </div>

        <template v-if="answer">
          <div class="answer-box" :class="{ refused: answer.refused }">
            <template v-for="(part, idx) in answerParts(answer.answer)" :key="idx">
              <span v-if="part.cite" class="cite" @click="scrollToCitation(part.cite)">{{ part.text }}</span>
              <span v-else>{{ part.text }}</span>
            </template>
          </div>
          <p class="muted" style="margin-top: 8px">
            拒答：{{ answer.refused ? '是（无依据不编造）' : '否' }} · 命中：{{ answer.hit_count }} ·
            最高分：{{ answer.top_score.toFixed(3) }} · 模型：{{ answer.model }}
            <span v-if="answer.citation_repaired"> · 服务端已补挂 [1]</span>
          </p>
          <div v-if="answer.citations.length" class="citation-list">
            <div v-for="c in answer.citations" :id="`cite-${c.index}`" :key="c.index" class="citation-item">
              <div class="citation-head">
                <span><b>[{{ c.index }}]</b> {{ c.filename || '未知文档' }} · #{{ c.chunk_index }}</span>
                <span>score {{ c.score.toFixed(3) }}</span>
              </div>
              <div class="citation-body">{{ c.content }}</div>
            </div>
          </div>
        </template>
        <div v-else class="empty">输入问题，验证 [1][2] 引用角标与无依据拒答</div>
      </section>
    </main>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type DocumentSummary, type KBStatus, type RAGAnswer } from "./api";

const tab = ref<"docs" | "qa">("docs");
const kbId = ref("demo-kb");
const topK = ref(5);
const question = ref("");
const status = ref<KBStatus | null>(null);
const documents = ref<DocumentSummary[]>([]);
const answer = ref<RAGAnswer | null>(null);
const error = ref("");
const notice = ref("");
const busy = ref(false);
const fileInput = ref<HTMLInputElement | null>(null);

async function refreshAll(): Promise<void> {
  error.value = "";
  try {
    const [s, d] = await Promise.all([api.getStatus(kbId.value), api.listDocuments(kbId.value)]);
    status.value = s;
    documents.value = d.documents;
  } catch (e) {
    error.value = String(e);
  }
}

async function uploadAndParse(): Promise<void> {
  const file = fileInput.value?.files?.[0];
  if (!file) { error.value = "请先选择文件"; return; }
  busy.value = true;
  error.value = "";
  notice.value = "";
  try {
    const result = await api.upload(file, kbId.value || undefined);
    notice.value = `已解析 ${result.chunk_count} 个切片，doc_id=${result.doc_id.slice(0, 12)}；点击「重建当前范围索引」写入向量。`;
    await refreshAll();
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}

async function reindex(recreate: boolean): Promise<void> {
  busy.value = true;
  error.value = "";
  notice.value = "";
  try {
    const stats = await api.reindex(recreate ? { recreate: true } : { kb_id: kbId.value || undefined });
    notice.value = `重建完成：文档 ${stats.document_count} / 切片 ${stats.chunk_count} / 向量 ${stats.indexed_count}，集合 ${stats.collection}`;
    await refreshAll();
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}

async function removeDoc(doc: DocumentSummary): Promise<void> {
  if (!confirm(`删除文档「${doc.filename}」及其 ${doc.chunk_count} 个切片和向量？`)) return;
  busy.value = true;
  error.value = "";
  notice.value = "";
  try {
    const result = await api.deleteDocument(doc.doc_id);
    notice.value = `已删除 ${result.deleted_chunks} 个切片与对应向量点`;
    await refreshAll();
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}

async function ask(): Promise<void> {
  busy.value = true;
  error.value = "";
  answer.value = null;
  try {
    answer.value = await api.answer({
      query: question.value.trim(),
      top_k: topK.value,
      kb_id: kbId.value || undefined,
    });
  } catch (e) {
    error.value = String(e);
  } finally {
    busy.value = false;
  }
}

function answerParts(text: string): Array<{ text: string; cite?: number }> {
  return text.split(/(\[\d+\])/g).filter(Boolean).map((part) => {
    const match = part.match(/^\[(\d+)\]$/);
    return match ? { text: part, cite: Number(match[1]) } : { text: part };
  });
}

function scrollToCitation(index: number): void {
  document.getElementById(`cite-${index}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  return value.replace("T", " ").slice(0, 19);
}

onMounted(refreshAll);
</script>
