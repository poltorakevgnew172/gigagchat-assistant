import io
import numpy as np
from pypdf import PdfReader
from gigachat import GigaChat
from app.config import settings
from app.database import db_save_chunks, db_get_all_chunks


class RAGService:
    def __init__(self):
        self.client = GigaChat(
            credentials=settings.gigachat_credentials,
            scope=settings.gigachat_scope,
            verify_ssl_certs=False,
            timeout=30.0,
        )

    def extract_text(self, filename: str, file_bytes: bytes) -> str:
        if filename.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(file_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        return file_bytes.decode("utf-8", errors="ignore")

    def split_text(self, text: str, chunk_size: int = 600, overlap: int = 100) -> list[str]:
        text = " ".join(text.split())
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunks.append(text[start:end])
            start += chunk_size - overlap
        return [c for c in chunks if len(c.strip()) > 20]

    async def index_document(self, session_id: str, filename: str, file_bytes: bytes) -> int:
        raw_text = self.extract_text(filename, file_bytes)
        chunks = self.split_text(raw_text)
        if not chunks:
            return 0

        chunks_with_vectors = []
        batch_size = 10
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i : i + batch_size]
            emb_response = await self.client.aembeddings(texts=batch, model="Embeddings")
            for text_chunk, emb_data in zip(batch, emb_response.data):
                chunks_with_vectors.append((text_chunk, emb_data.embedding))

        await db_save_chunks(session_id, filename, chunks_with_vectors)
        return len(chunks_with_vectors)

    async def search(self, session_id: str, query: str, top_k: int = 3) -> list[dict]:
        stored_chunks = await db_get_all_chunks(session_id)
        if not stored_chunks:
            return []

        q_resp = await self.client.aembeddings(texts=[query], model="Embeddings")
        q_vec = np.array(q_resp.data[0].embedding, dtype=np.float32)
        q_norm = np.linalg.norm(q_vec)

        scored = []
        for item in stored_chunks:
            doc_vec = np.array(item["embedding"], dtype=np.float32)
            doc_norm = np.linalg.norm(doc_vec)
            if q_norm == 0 or doc_norm == 0:
                score = 0.0
            else:
                score = float(np.dot(q_vec, doc_vec) / (q_norm * doc_norm))
            scored.append((score, item))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {"source": item["source"], "content": item["content"], "score": round(score, 3)}
            for score, item in scored[:top_k]
            if score >= 0.45
        ]


rag_service = RAGService()