import hashlib
import os
from django.core.cache import cache
import chromadb
from dotenv import load_dotenv
from google import genai
from google.genai import errors
from sentence_transformers import SentenceTransformer

load_dotenv()

_embed_model = None
_chroma_client = None
_collection = None
_genai_client = None

CACHE_TTLS = {
    "topheadlines": 180,
    "top headlines": 180,
}
DEFAULT_CACHE_TTL = 900
GEMINI_MODEL = os.getenv("GEMINI_RAG_MODEL", "gemini-3.5-flash-lite")


def get_rag_components():
  global _embed_model, _chroma_client, _collection, _genai_client
  if _embed_model is None:
    print("Loading local embedding model for WebSocket RAG...")
    _embed_model = SentenceTransformer("all-MiniLM-L6-v2")
  if _chroma_client is None:
    _chroma_client = chromadb.Client()
    _collection = _chroma_client.get_or_create_collection(
        name="news_knowledge_base"
    )
  if _genai_client is None:
    _genai_client = genai.Client()
  return _embed_model, _collection, _genai_client


def ingest_combined_news_to_rag(combined_news_list):
  """Takes the combined news list from newsapp and syncs them into ChromaDB."""
  if not combined_news_list:
    return False

  embed_model, collection, _ = get_rag_components()

  for i, item in enumerate(combined_news_list):
    doc_id = f"news_{item.get('section_type', 'general')}_{i}"
    title = item.get("title", "")
    description = item.get("description", "") or item.get("content", "")
    text = f"{title}\n\n{description}"

    chunks = [c.strip() for c in text.split("\n\n") if c.strip()]
    if not chunks:
      continue

    embeddings = embed_model.encode(chunks).tolist()
    ids = [f"{doc_id}_chunk_{j}" for j in range(len(chunks))]

    collection.upsert(documents=chunks, embeddings=embeddings, ids=ids)

  # Invalidate cached headline responses when fresh news is ingested
  for headline_key in CACHE_TTLS:
    digest = hashlib.sha256(headline_key.encode("utf-8")).hexdigest()
    cache.delete(f"rag_resp:{digest}")

  print(
      f"✅ Successfully synced {len(combined_news_list)} articles into chat RAG"
      " knowledge base."
  )
  return True


def query_rag_assistant(user_question: str) -> str:
  embed_model, collection, genai_client = get_rag_components()

  doc_count = collection.count()
  if doc_count == 0:
    retrieved_chunks = []
  else:
    query_vector = embed_model.encode([user_question]).tolist()
    results = collection.query(
        query_embeddings=query_vector,
        n_results=min(3, doc_count),
    )
    retrieved_chunks = (
        results["documents"][0]
        if results.get("documents") and results["documents"][0]
        else []
    )

  context_str = (
      "\n\n".join(retrieved_chunks)
      if retrieved_chunks
      else "No relevant context found."
  )

  prompt = f"""You are a helpful AI news assistant for The People's Era. Answer the user question using ONLY the provided context. If the answer cannot be found in the context, state that you don't have enough recent information.and provide with serial number if required with new line

Context:
{context_str}

User Question: {user_question}
"""
  try:
    response = genai_client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
    )
    return response.text or "No response generated."
  except errors.APIError as e:
    return f"❌ Gemini API error: {e.message}"
  except Exception as e:
    return f"❌ Error generating response: {e}"


def get_cached_rag_response(user_question: str) -> str:
  """Caches RAG answers for repeated queries like 'topheadlines'."""
  normalized = " ".join(user_question.lower().split())
  digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
  cache_key = f"rag_resp:{digest}"

  cached = cache.get(cache_key)
  if cached is not None:
    return cached

  answer = query_rag_assistant(user_question)
  if answer and not answer.startswith(("❌", "⚠️")):
    ttl = CACHE_TTLS.get(normalized, DEFAULT_CACHE_TTL)
    cache.set(cache_key, answer, timeout=ttl)

  return answer


def query_django_rag(user_question: str) -> str:
  return get_cached_rag_response(user_question)