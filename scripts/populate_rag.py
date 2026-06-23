import os
os.environ.setdefault("USER_AGENT", "SOS-AuxilioBot-RAG/1.0")

from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from supabase import create_client
from dotenv import load_dotenv
import time

load_dotenv()

supabase   = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_SECRET_KEY"))
embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

# MSD Manuals pages covering first aid, emergencies, and trauma topics
URLS = [
    "https://www.msdmanuals.com/es/hogar/trastornos-otorrinolaringol%C3%B3gicos/s%C3%ADntomas-de-las-enfermedades-de-la-nariz-y-la-garganta/hemorragia-nasal",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/ahogamiento/ahogamiento",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/esguinces-y-otras-lesiones-de-partes-blandas/introducci%C3%B3n-a-los-esguinces-y-otras-lesiones-de-tejidos-blandos",
    "https://www.msdmanuals.com/es/hogar/trastornos-del-coraz%C3%B3n-y-los-vasos-sangu%C3%ADneos/paro-card%C3%ADaco-y-reanimaci%C3%B3n-cardiorrespiratoria/paro-card%C3%ADaco-y-reanimaci%C3%B3n-cardiorrespiratoria",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/primeros-auxilios/material-b%C3%A1sico-de-primeros-auxilios",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/mordeduras-y-picaduras/introducci%C3%B3n-a-las-mordeduras-y-picaduras",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/fracturas/introducci%C3%B3n-a-las-fracturas",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/quemaduras/quemaduras",
    "https://www.msdmanuals.com/es/hogar/traumatismos-y-envenenamientos/intoxicaciones-o-envenenamientos/introducci%C3%B3n-a-las-intoxicaciones-o-envenenamientos",
]

# Full browser headers — MSD Manuals blocks requests with incomplete headers
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-CO,es;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

DELAY_BETWEEN_PAGES   = 3   # seconds between URL fetches — avoids rate limiting
DELAY_BETWEEN_CHUNKS  = 0.1 # seconds between Supabase inserts


def load_url(url: str, retries: int = 3) -> list:
    """Load a single URL with retry logic. Returns list of documents."""
    for attempt in range(1, retries + 1):
        try:
            loader = WebBaseLoader([url])
            loader.requests_kwargs = {"headers": HEADERS, "timeout": 20}
            docs = loader.load()
            return docs
        except Exception as e:
            print(f"    Attempt {attempt}/{retries} failed: {e}")
            if attempt < retries:
                time.sleep(DELAY_BETWEEN_PAGES * attempt)  # back-off
    return []


def populate():
    print("Starting RAG population...\n")

    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    total_chunks = 0
    failed_urls  = []

    for i, url in enumerate(URLS, 1):
        slug = url.split("/")[-1][:50]
        print(f"[{i}/{len(URLS)}] Loading: {slug}")

        docs = load_url(url)
        if not docs:
            print(f"  SKIP — could not load after retries\n")
            failed_urls.append(url)
            continue

        chars = sum(len(d.page_content) for d in docs)
        print(f"  Loaded {len(docs)} page(s) — {chars} chars")

        chunks = splitter.split_documents(docs)
        print(f"  {len(chunks)} chunks generated — saving to Supabase...")

        for j, chunk in enumerate(chunks):
            vector = embeddings.embed_query(chunk.page_content)
            supabase.table("rag_documents").insert({
                "content":    chunk.page_content,
                "embedding":  vector,
                "source_url": chunk.metadata.get("source", url)
            }).execute()
            time.sleep(DELAY_BETWEEN_CHUNKS)

        total_chunks += len(chunks)
        print(f"  Done ({len(chunks)} chunks saved)\n")

        # Pause between pages to avoid server-side rate limiting
        if i < len(URLS):
            time.sleep(DELAY_BETWEEN_PAGES)

    print(f"RAG populated — {total_chunks} chunks total from {len(URLS) - len(failed_urls)}/{len(URLS)} pages")

    if failed_urls:
        print(f"\nFailed URLs ({len(failed_urls)}) — re-run the script to retry:")
        for u in failed_urls:
            print(f"  {u}")


if __name__ == "__main__":
    populate()