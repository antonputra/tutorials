"""The help articles: kept in the support team's Postgres for a search by words, and in Qdrant for a search by meaning.

    python -m desk.help_index build                  load help/articles.json into both
    python -m desk.help_index words "<question>"     Postgres full-text search: every word must match, then any word
    python -m desk.help_index meaning "<question>"   Qdrant: the question's vector against the articles' vectors
    python -m desk.help_index both "<question>"      the two, one after the other
    python -m desk.help_index info                   the collection as Qdrant describes it, and the embedding model

The embedding model is nomic-embed-text on Ollama: 768 numbers for each text. Its makers ask for a few words in
front of every text: "search_document: " for a stored article and "search_query: " for a question. Ollama adds
nothing, so this file does.
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx
import psycopg

from desk.tools import COLLECTION, EMBEDDING_MODEL, EMBEDDING_URL, QDRANT_URL, embed, search_by_meaning

SUPPORT_DB = os.environ["SUPPORT_DB_URL"]
ARTICLES = json.loads((Path(__file__).parent.parent / "help" / "articles.json").read_text())


def build():
    with psycopg.connect(SUPPORT_DB, autocommit=True) as db:
        db.execute("TRUNCATE articles")
        for a in ARTICLES:
            db.execute("INSERT INTO articles (id, title, body) VALUES (%s, %s, %s)", (a["id"], a["title"], a["body"]))
    print(f"Postgres: {len(ARTICLES)} articles in the table articles, with a tsvector column and a GIN index")
    t = time.monotonic()
    vectors = embed([f"search_document: {a['title']}. {a['body']}" for a in ARTICLES])
    print(f"Ollama ({EMBEDDING_MODEL}): {len(vectors)} vectors of {len(vectors[0])} numbers in {time.monotonic() - t:.2f} s")
    httpx.delete(f"{QDRANT_URL}/collections/{COLLECTION}", timeout=30)
    r = httpx.put(f"{QDRANT_URL}/collections/{COLLECTION}",
                  json={"vectors": {"size": len(vectors[0]), "distance": "Cosine"}}, timeout=30)
    r.raise_for_status()
    points = [{"id": a["id"], "vector": v, "payload": {"title": a["title"], "body": a["body"]}}
              for a, v in zip(ARTICLES, vectors)]
    r = httpx.put(f"{QDRANT_URL}/collections/{COLLECTION}/points?wait=true", json={"points": points}, timeout=60)
    r.raise_for_status()
    print(f"Qdrant: collection '{COLLECTION}', {len(points)} points, Cosine distance: {r.json()['result']['status']}")


def words(question: str):
    with psycopg.connect(SUPPORT_DB) as db:
        for label, make in (("every word (websearch_to_tsquery)", "websearch_to_tsquery('english', %(q)s)"),
                            ("any word (the same words joined with OR)",
                             "to_tsquery('english', replace(plainto_tsquery('english', %(q)s)::text, '&', '|'))")):
            query = db.execute(f"SELECT {make}::text", {"q": question}).fetchone()[0]
            rows = db.execute(f"SELECT id, title, round(ts_rank(words, q)::numeric, 4) FROM articles, {make} q"
                              " WHERE words @@ q ORDER BY 3 DESC, id LIMIT 3", {"q": question}).fetchall()
            print(f"  Postgres, {label}: the query is {query}")
            if not rows:
                print("    no article found")
            for i, (aid, title, rank) in enumerate(rows, 1):
                print(f"    {i}. article {aid:>2} \"{title}\"  rank {rank}")


def meaning(question: str):
    t = time.monotonic()
    hits = search_by_meaning(question)
    print(f"  Qdrant, by meaning ({EMBEDDING_MODEL}, cosine similarity, {time.monotonic() - t:.2f} s with the embedding):")
    for i, h in enumerate(hits, 1):
        print(f"    {i}. article {h['id']:>2} \"{h['title']}\"  score {h['score']:.4f}")


def table():
    """Every question of the emails: the article written for it, the first by meaning, and the first by words."""
    from desk.check import EXPECTED
    right = 0
    print("want = the article written for the question (- when none answers it); by meaning: the first three, with scores;"
          "\nby words: how many articles match every word, and the first of them")
    with psycopg.connect(SUPPORT_DB) as db:
        for q, want in EXPECTED.items():
            hits = search_by_meaning(q)
            found = db.execute("SELECT id FROM articles, websearch_to_tsquery('english', %(q)s) q WHERE words @@ q"
                               " ORDER BY ts_rank(words, q) DESC, id", {"q": q}).fetchall()
            ok = hits[0]["id"] == want
            right += ok
            print(f"{'right' if ok else 'WRONG' if want else 'none '} want {want or '-':>2} | by meaning "
                  + "  ".join(f"{h['id']:>2} {h['score']:.3f}" for h in hits)
                  + f" | by words {len(found)}{' first ' + str(found[0][0]) if found else ''} | {q}")
    print(f"\nby meaning, the first article is the right one for {right} of {sum(1 for w in EXPECTED.values() if w)} "
          f"questions that have one; the {sum(1 for w in EXPECTED.values() if not w)} with none still get three articles")


def info():
    r = httpx.get(f"{QDRANT_URL}/collections/{COLLECTION}", timeout=30).json()["result"]
    print("Qdrant collection:", json.dumps({k: r[k] for k in ("status", "points_count", "indexed_vectors_count")}),
          json.dumps(r["config"]["params"]["vectors"]), "hnsw:", json.dumps(r["config"]["hnsw_config"]))
    shown = httpx.post(f"{EMBEDDING_URL}/api/show", json={"model": EMBEDDING_MODEL}, timeout=30).json()
    details = shown.get("details", {})
    print("embedding model:", EMBEDDING_MODEL, json.dumps({k: details.get(k) for k in ("family", "parameter_size", "quantization_level")}),
          "license:", (shown.get("license") or "").strip().splitlines()[0] if shown.get("license") else "(none shown)")
    tags = httpx.get(f"{EMBEDDING_URL}/api/tags", timeout=30).json()["models"]
    for m in tags:
        print(f"  on Ollama: {m['name']}  {m['size'] / 1e6:.0f} MB")
    print("dimensions:", len(embed(["search_query: test"])[0]))


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    q = sys.argv[2] if len(sys.argv) > 2 else ""
    if command == "build":
        build()
    elif command == "words":
        print(f"question: \"{q}\""); words(q)
    elif command == "meaning":
        print(f"question: \"{q}\""); meaning(q)
    elif command == "both":
        print(f"question: \"{q}\""); words(q); meaning(q)
    elif command == "table":
        table()
    elif command == "info":
        info()
    else:
        sys.exit(__doc__)
