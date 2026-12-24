"""Offline semantic search, book briefs, similar-book and recommendation engine."""
import re
import threading
import zlib

import numpy as np

from . import config, db

STOP = set("a an and are as at be by for from has have in is it of on or that the this to was were with".split())
TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text):
    return [t for t in TOKEN.findall((text or "").lower()) if t not in STOP]


def book_text(b):
    return f"{b['title']} by {b['author']}. Genre: {b['genre'] or ''}. Themes: {b['subjects'] or ''}. {b['description'] or ''}"


class MiniLMEmbedder:
    name = "minilm"

    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(config.MODEL_NAME)

    def encode(self, texts):
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True, batch_size=64,
                                            show_progress_bar=False), dtype=np.float32)


class HashEmbedder:
    """Lightweight fallback (keyword-style) used only if sentence-transformers is unavailable."""
    name = "hash-512"
    dim = 512

    def encode(self, texts):
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, t in enumerate(texts):
            toks = tokens(t)
            for f in toks + [a + "_" + b for a, b in zip(toks, toks[1:])]:
                h = zlib.crc32(f.encode())
                out[i, h % self.dim] += 1.0 if (h >> 16) & 1 else -1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


def load_embedder():
    try:
        return MiniLMEmbedder()
    except Exception as e:  # missing package or model not downloaded
        print(f"[AI] MiniLM unavailable ({type(e).__name__}: {e}); using fallback embedder.")
        return HashEmbedder()


class Engine:
    def __init__(self):
        self.embedder = None
        self.ids, self.matrix, self.hay = [], None, {}
        self.ready = threading.Event()
        self.pending = set()
        self._lock = threading.Lock()

    # ---------------------------------------------------------- loading
    def start(self):
        threading.Thread(target=self.load_sync, daemon=True).start()

    def load_sync(self):
        try:
            self.embedder = load_embedder()
            c = db.connect()
            self._build(c)
            if self.pending:
                self._build(c)
            c.close()
        except Exception as e:
            print(f"[AI] failed to start: {e}")
        finally:
            self.ready.set()

    @property
    def backend(self):
        return self.embedder.name if self.embedder else "none"

    def _build(self, c):
        backend = self.embedder.name
        stored = c.execute("SELECT value FROM meta WHERE key='backend'").fetchone()
        if stored is None or stored[0] != backend:
            c.execute("DELETE FROM embeddings")
            c.execute("INSERT OR REPLACE INTO meta VALUES('backend', ?)", (backend,))
            c.commit()
        missing = c.execute("SELECT * FROM books WHERE id NOT IN (SELECT book_id FROM embeddings)").fetchall()
        for i in range(0, len(missing), 128):
            chunk = missing[i:i + 128]
            vecs = self.embedder.encode([book_text(b) for b in chunk])
            c.executemany("INSERT OR REPLACE INTO embeddings VALUES(?,?)",
                          [(b["id"], v.tobytes()) for b, v in zip(chunk, vecs)])
            c.commit()
        self._reload(c)

    def _reload(self, c):
        data = c.execute("SELECT book_id, vec FROM embeddings ORDER BY book_id").fetchall()
        ids = [r[0] for r in data]
        matrix = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in data]) if data else None
        hay = {b["id"]: set(tokens(f"{b['title']} {b['author']} {b['genre'] or ''} {b['subjects'] or ''}"))
               for b in c.execute("SELECT id, title, author, genre, subjects FROM books")}
        with self._lock:
            self.ids, self.matrix, self.hay = ids, matrix, hay

    def refresh_book(self, book_id):
        """Re-embed one book after it was added/edited/deleted."""
        if not self.ready.is_set():
            self.pending.add(book_id)
            db.run("DELETE FROM embeddings WHERE book_id=?", (book_id,))
            return
        if self.embedder is None:
            return
        b = db.row("SELECT * FROM books WHERE id=?", (book_id,))
        if b:
            vec = self.embedder.encode([book_text(b)])[0]
            db.run("INSERT OR REPLACE INTO embeddings VALUES(?,?)", (book_id, vec.tobytes()))
        self._reload(db.conn())

    @property
    def usable(self):
        return self.ready.is_set() and self.matrix is not None and self.embedder is not None

    # ---------------------------------------------------------- search
    def search(self, query="", genre=None, author=None, year_from=None, year_to=None,
               available_only=False, limit=200):
        """Returns (list of (book, score), semantic_used)."""
        q = (query or "").strip()
        qt = set(tokens(q))
        scores, semantic = {}, False
        if q and self.usable:
            sims = self.matrix @ self.embedder.encode([q])[0]
            for bid, s in zip(self.ids, sims):
                kw = len(qt & self.hay.get(bid, set())) / len(qt) if qt else 0.0
                scores[bid] = float(s) + 0.3 * kw
            semantic = True
        elif q:
            for b in db.rows("SELECT id, title, author, genre, subjects, description FROM books"):
                words = set(tokens(f"{b['title']} {b['author']} {b['genre'] or ''} {b['subjects'] or ''} {b['description'] or ''}"))
                scores[b["id"]] = len(qt & words) / len(qt) if qt else 0.0

        hits = []
        for b in db.rows("SELECT * FROM books"):
            if genre and (b["genre"] or "").lower() != genre.lower():
                continue
            if author and author.lower() not in b["author"].lower():
                continue
            if year_from is not None and (b["year"] is None or b["year"] < year_from):
                continue
            if year_to is not None and (b["year"] is None or b["year"] > year_to):
                continue
            if available_only and b["available"] < 1:
                continue
            hits.append((b, scores.get(b["id"], 0.0)))
        if q:
            hits.sort(key=lambda x: -x[1])
            top = hits[0][1] if hits else 0
            floor = max(0.15, 0.5 * top) if semantic else 0.0001
            hits = [h for h in hits if h[1] >= floor]
        else:
            hits.sort(key=lambda x: x[0]["title"].lower())
        return hits[:limit], semantic

    # ---------------------------------------------------------- brief / similar / recommend
    def similar(self, book_id, n=3):
        if not self.usable or book_id not in self.ids:
            return []
        i = self.ids.index(book_id)
        sims = self.matrix @ self.matrix[i]
        out = []
        for j in np.argsort(-sims):
            if self.ids[j] != book_id:
                b = db.row("SELECT * FROM books WHERE id=?", (self.ids[j],))
                if b:
                    out.append(b)
            if len(out) >= n:
                break
        return out

    def recommend(self, member_id, n=8):
        read = {r["book_id"] for r in db.rows("SELECT book_id FROM loans WHERE member_id=?", (member_id,))}
        idx = [i for i, bid in enumerate(self.ids) if bid in read]
        if not self.usable or not idx:
            return []
        profile = self.matrix[idx].mean(axis=0)
        sims = self.matrix @ profile
        out = []
        for j in np.argsort(-sims):
            if self.ids[j] not in read:
                b = db.row("SELECT * FROM books WHERE id=?", (self.ids[j],))
                if b:
                    out.append((b, float(sims[j])))
            if len(out) >= n:
                break
        return out

    def brief(self, book_id):
        b = db.row("SELECT * FROM books WHERE id=?", (book_id,))
        if not b:
            return ""
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (b["description"] or "").strip()) if len(s.strip()) > 20]
        if len(sentences) > 2 and self.usable and book_id in self.ids:
            sims = self.embedder.encode(sentences) @ self.matrix[self.ids.index(book_id)]
            keep = sorted(np.argsort(-sims)[:2])
            sentences = [sentences[i] for i in keep]
        summary = " ".join(sentences[:2]) or "No description is available for this title."
        year = f" ({b['year']})" if b["year"] else ""
        lines = [f"\"{b['title']}\" by {b['author']}{year}",
                 f"Genre: {b['genre'] or 'n/a'}   |   Copies available: {b['available']} of {b['copies']}",
                 "", f"Summary: {summary}"]
        if b["subjects"]:
            lines.append(f"Key themes: {b['subjects']}")
        sim = self.similar(book_id, 3)
        if sim:
            lines += ["", "Readers may also like: " + "; ".join(f"{s['title']} ({s['author']})" for s in sim)]
        return "\n".join(lines)


engine = Engine()
