#!/usr/bin/env python3

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter, defaultdict

SCHEMA_VERSION = 2

# --------------------------------------------------------------------------
# text normalisation
# --------------------------------------------------------------------------

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
}
_PUNCT_RE = re.compile(r"[^a-z0-9]+")
_WS_RE = re.compile(r"\s+")

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "was", "were", "are",
    "has", "had", "have", "been", "its", "their", "which", "who", "whom", "not",
    "but", "also", "such", "they", "them", "there", "these", "those", "into",
    "than", "then", "thus", "could", "would", "should", "may", "might", "can",
    "all", "any", "more", "most", "only", "other", "others", "some", "well",
    "about", "after", "before", "between", "being", "both", "each", "even",
    "many", "much", "over", "under", "while", "where", "what", "when", "how",
    "whether", "because", "however", "therefore", "within", "without", "upon",
    "very", "own", "one", "two", "per", "cent", "percent", "said", "says",
}


def clean_text(s: str) -> str:
    """Light cleanup kept for display: unify quotes/dashes, trim, de-wrap."""
    if not isinstance(s, str):
        return ""
    for a, b in _QUOTES.items():
        s = s.replace(a, b)
    s = _WS_RE.sub(" ", s).strip()
    s = s.strip('"').strip("'").strip()
    return s


def normalize_text(s: str) -> str:
    """Aggressive normalisation used for matching only."""
    s = clean_text(s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = _PUNCT_RE.sub(" ", s)
    return _WS_RE.sub(" ", s).strip()


def shingles(toks: list[str], n: int = 3) -> set[str]:
    if not toks:
        return set()
    if len(toks) < n:
        return {" ".join(toks)}
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


# --------------------------------------------------------------------------
# union-find
# --------------------------------------------------------------------------

class DSU:
    def __init__(self, n: int):
        self.p = list(range(n))
        self.r = [0] * n

    def find(self, x: int) -> int:
        p = self.p
        while p[x] != x:
            p[x] = p[p[x]]
            x = p[x]
        return x

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.r[ra] < self.r[rb]:
            ra, rb = rb, ra
        self.p[rb] = ra
        if self.r[ra] == self.r[rb]:
            self.r[ra] += 1
        return True


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------

def iter_json_files(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "_backup"))]
        for fn in sorted(filenames):
            if fn.lower().endswith(".json") and not fn.startswith("."):
                yield os.path.join(dirpath, fn)


def _get(d, *path, default=None):
    cur = d
    for k in path:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return default
    return cur


def load_members(root: str, out_path: str, min_tokens: int, verbose: bool):
    """Return (members dict keyed by member_key, stats dict)."""
    members: dict[str, dict] = {}
    stats = Counter()
    out_abs = os.path.abspath(out_path)
    skipped_short = []

    for path in iter_json_files(root):
        if os.path.abspath(path) == out_abs:
            continue
        rel = os.path.relpath(path, root)
        stats["files_seen"] += 1
        try:
            with open(path, "r", encoding="utf-8") as fh:
                doc = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            stats["files_failed"] += 1
            print(f"  ! skip {rel}: {exc}", file=sys.stderr)
            continue
        if not isinstance(doc, dict):
            stats["files_not_object"] += 1
            continue

        refs = doc.get("refs")
        if not isinstance(refs, list):
            stats["files_without_refs"] += 1
            continue
        stats["files_with_refs"] += 1

        doc_meta = {
            "doc_title": _get(doc, "meta", "title", default="") or "",
            "doc_url": _get(doc, "meta", "url", default="") or "",
            "doc_category": doc.get("category", "") or "",
            "doc_authors": _get(doc, "meta", "authors", default=[]) or [],
            "doc_score": _get(doc, "executive_summary", "final_score"),
        }
        cat_names = doc.get("categories") if isinstance(doc.get("categories"), dict) else {}

        for i, ref in enumerate(refs):
            if not isinstance(ref, dict):
                continue
            raw = ref.get("text", "")
            text = clean_text(raw)
            stats["refs_seen"] += 1
            if not text:
                stats["refs_empty"] += 1
                continue
            norm = normalize_text(text)
            toks = norm.split()
            if len(toks) < min_tokens:
                stats["refs_too_short"] += 1
                skipped_short.append((rel, text))
                continue

            ref_id = str(ref.get("id", "")) or f"#{i}"
            key = f"{rel}::{ref_id}"
            if key in members:  # duplicate ids inside one file
                key = f"{rel}::{ref_id}#{i}"

            cats = ref.get("categories") or []
            cat_labels = [cat_names.get(str(c), str(c)) for c in cats] if isinstance(cats, list) else []

            members[key] = {
                "key": key,
                "file": rel,
                "ref_id": ref_id,
                "ref_index": i,
                "text": text,
                "norm": norm,
                "score": ref.get("score"),
                "method_code": ref.get("method_code", ""),
                "method_name": ref.get("method_name", ""),
                "topic_id": str(ref.get("topic_id", "")),
                "topic_name": ref.get("topic_name", ""),
                "reasoning": ref.get("reasoning", ""),
                "rebuttal": ref.get("rebuttal", ""),
                "rebuttal_source": ref.get("rebuttal_source", ""),
                "categories": cats if isinstance(cats, list) else [],
                "category_labels": cat_labels,
                "excluded": False,
                "manual_cluster": None,
                **doc_meta,
            }
            stats["refs_loaded"] += 1

        if verbose and stats["files_seen"] % 100 == 0:
            print(f"  .. {stats['files_seen']} files, {stats['refs_loaded']} refs")

    if skipped_short and verbose:
        print(f"  (dropped {len(skipped_short)} refs shorter than --min-tokens)")
    return members, stats



# --------------------------------------------------------------------------
# semantic stage (embeddings)
# --------------------------------------------------------------------------

GEMINI_URL = ("https://generativelanguage.googleapis.com/v1beta/"
              "models/{model}:batchEmbedContents?key={key}")


def load_dotenv(path: str, verbose: bool = False) -> int:
    """Read KEY=VALUE lines from a .env file into os.environ.

    A non-empty environment variable wins, so `export GEMINI_API_KEY=...` still
    overrides the file -- but an EMPTY one (`export GEMINI_API_KEY=`) does not,
    since that is nearly always an accident rather than an intentional blank.
    Handles `export KEY=v`, quotes, blank lines and # comments. No dependency
    on python-dotenv.
    """
    if not path or not os.path.exists(path):
        return 0
    loaded = 0
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            if key and not os.environ.get(key):
                os.environ[key] = val
                loaded += 1
    if verbose and loaded:
        print(f"  loaded {loaded} variable(s) from {path}")
    return loaded


def ssl_context():
    """A verifying TLS context that works on a stock macOS python.org build.

    Those builds ship without the system CA bundle wired up, which is what the
    'CERTIFICATE_VERIFY_FAILED / unable to get local issuer certificate' error
    means. certifi's bundle fixes it; verification stays ON either way.
    """
    override = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if override and os.path.exists(override):
        return ssl.create_default_context(cafile=override), override
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where()), certifi.where()
    except ImportError:
        return ssl.create_default_context(), "system default store (certifi not installed)"


def text_hash(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def load_cache(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return {}


def save_cache(path: str, cache: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh)
    os.replace(tmp, path)


def embed_missing(items, cache, model, api_key, batch, dim, verbose):
    """items: list of (hash, text). Fills `cache` in place. Returns n embedded."""
    todo = [(h, t) for h, t in items if h not in cache]
    if not todo:
        if verbose:
            print(f"  embeddings: all {len(items)} texts already cached")
        return 0
    if not api_key:
        raise SystemExit(
            "error: --embed needs an API key. Set GEMINI_API_KEY (or pass --api-key), "
            f"or run with --embed-cache-only to use the {len(cache)} cached vectors.")
    ctx, ca_path = ssl_context()
    if verbose:
        print(f"  embeddings: {len(items) - len(todo)} cached, embedding {len(todo)} new "
              f"with {model} (dim {dim})")
        print(f"  TLS trust store: {ca_path}")

    done = 0
    i = 0
    size = batch
    while i < len(todo):
        chunk = todo[i:i + size]
        body = {"requests": [{
            "model": f"models/{model}",
            "content": {"parts": [{"text": t}]},
            "taskType": "SEMANTIC_SIMILARITY",
            "outputDimensionality": dim,
        } for _h, t in chunk]}
        req = urllib.request.Request(
            GEMINI_URL.format(model=model, key=api_key),
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                out = json.load(resp)
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:400].decode("utf-8", "replace")
            if exc.code in (400, 413) and size > 1:          # batch too large
                size = max(1, size // 2)
                if verbose:
                    print(f"    batch rejected ({exc.code}), retrying with batch {size}")
                continue
            if exc.code in (429, 500, 503):                   # throttled / transient
                if verbose:
                    print(f"    {exc.code} from API, waiting 20s")
                time.sleep(20)
                continue
            raise SystemExit(f"error: embedding request failed ({exc.code}): {detail}")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise SystemExit(
                    "error: TLS certificate verification failed.\n"
                    f"  Trust store in use: {ca_path}\n"
                    "  Most likely causes, in order:\n"
                    "    1. certifi missing -> pip install certifi\n"
                    "    2. macOS python.org build with no CA bundle wired up ->\n"
                    "       run 'Install Certificates.command' in /Applications/Python 3.x/\n"
                    "    3. a VPN or corporate proxy re-signing TLS (Zscaler, Netskope and\n"
                    "       the like). Then the fix is to trust ITS root certificate:\n"
                    "       export SSL_CERT_FILE=/path/to/corp-root.pem\n"
                    "       (this script honours SSL_CERT_FILE and REQUESTS_CA_BUNDLE)\n"
                    "  Diagnose with:  python3 -c \"import ssl,socket;"
                    "ssl.create_default_context().wrap_socket("
                    "socket.socket(),server_hostname='generativelanguage.googleapis.com')"
                    ".connect(('generativelanguage.googleapis.com',443))\"\n"
                    "  Cached embeddings are kept, so a re-run re-pays for nothing.")
            raise SystemExit(f"error: could not reach the embedding API: {reason}")

        vecs = out.get("embeddings") or []
        if len(vecs) != len(chunk):
            raise SystemExit(f"error: API returned {len(vecs)} vectors for {len(chunk)} texts")
        for (h, _t), v in zip(chunk, vecs):
            cache[h] = v.get("values") or v.get("value")
        done += len(chunk)
        i += len(chunk)
        if verbose and (done % 500 < size):
            print(f"    .. {done}/{len(todo)}")
    return done


def semantic_pairs(uniq_hashes, cache, threshold, chunk_rows, verbose):
    """All pairs of distinct texts with cosine >= threshold. Needs numpy."""
    try:
        import numpy as np
    except ImportError:
        raise SystemExit("error: the semantic stage needs numpy — pip install numpy")

    have = [i for i, h in enumerate(uniq_hashes) if cache.get(h)]
    if len(have) < 2:
        return {}
    mat = np.asarray([cache[uniq_hashes[i]] for i in have], dtype="float32")
    mat /= (np.linalg.norm(mat, axis=1, keepdims=True) + 1e-9)

    pairs: dict[tuple[int, int], float] = {}
    for start in range(0, len(have), chunk_rows):
        block = mat[start:start + chunk_rows] @ mat.T
        rows, cols = np.where(block >= threshold)
        for r, c in zip(rows.tolist(), cols.tolist()):
            gi, gj = have[start + r], have[c]
            if gi >= gj:
                continue
            pairs[(gi, gj)] = round(float(block[r, c]), 4)
    if verbose:
        print(f"  semantic: {len(have)} vectors · {len(pairs)} pairs at cosine >= {threshold}")
    return pairs


# --------------------------------------------------------------------------
# clustering
# --------------------------------------------------------------------------

def cluster_members(members: dict, jaccard_th: float, containment_th: float,
                    block_tokens: int, max_bucket: int, verbose: bool,
                    bands: int = 8, rows: int = 2,
                    sem_fn=None, sem_merge: float = 0.92,
                    floor: float | None = None, vec_fn=None):
    """Cluster on DISTINCT normalised texts (fast, and makes token rarity
    meaningful), then expand each group back to its member keys.

    Two kinds of link join texts:
      lexical  — shared word trigrams (same sentence, re-quoted or truncated)
      semantic — embedding cosine (same assertion, different words), only when
                 sem_fn is given; >= sem_merge merges, below that it is kept
                 as a suggestion for you to accept in the review UI.

    floor (hybrid linkage): links still join groups through chains, strongest
    first, but a join is refused when the merged group would contain a pair of
    texts whose similarity is below `floor` (lexical link = 1.0, otherwise the
    embedding cosine from vec_fn). Without it this is plain single linkage.
    """
    if not members:
        return [], []

    # --- distinct texts ----------------------------------------------------
    by_norm: dict[str, list[str]] = defaultdict(list)
    for key, m in members.items():
        by_norm[m["norm"]].append(key)
    uniq = sorted(by_norm.keys())
    n = len(uniq)
    tokens = [u.split() for u in uniq]
    shing = [shingles(t) for t in tokens]

    dsu = DSU(n)
    link_sims: dict[tuple[int, int], tuple[float, float]] = {}
    candidates: set[tuple[int, int]] = set()

    def add_bucket(bucket):
        for a in range(len(bucket)):
            ia = bucket[a]
            for b in range(a + 1, len(bucket)):
                ib = bucket[b]
                candidates.add((ia, ib) if ia < ib else (ib, ia))

    # --- blocking A: rare content tokens (catches containment / nesting) ---
    content = []
    df = Counter()
    for t in tokens:
        c = {w for w in t if len(w) > 2 and w not in STOPWORDS}
        content.append(c)
        df.update(c)

    index = defaultdict(list)
    for i, c in enumerate(content):
        if not c:
            c = set(tokens[i])
        rare = sorted(c, key=lambda w: (df.get(w, 0), w))[:block_tokens]
        for w in rare:
            index[w].append(i)

    big_buckets = 0
    for w, bucket in index.items():
        if len(bucket) < 2:
            continue
        if len(bucket) > max_bucket:
            big_buckets += 1
            continue
        add_bucket(bucket)
    tok_pairs = len(candidates)

    # --- blocking B: MinHash LSH bands (catches high-Jaccard pairs) --------
    lsh = defaultdict(list)
    for i, sh in enumerate(shing):
        if not sh:
            continue
        sig = [min(hash((r, s)) for s in sh) for r in range(bands * rows)]
        for b in range(bands):
            lsh[(b, tuple(sig[b * rows:(b + 1) * rows]))].append(i)
    for bucket in lsh.values():
        if 1 < len(bucket) <= max_bucket:
            add_bucket(bucket)

    if verbose:
        print(f"  {n} distinct texts · {len(candidates)} candidate pairs "
              f"({tok_pairs} from rare tokens, {len(candidates) - tok_pairs} extra from LSH)"
              f"{f' · {big_buckets} token buckets skipped (> {max_bucket})' if big_buckets else ''}")

    # --- verify candidates -------------------------------------------------
    linked = 0
    for ia, ib in candidates:
        sa, sb = shing[ia], shing[ib]
        if not sa or not sb:
            continue
        inter = len(sa & sb)
        if not inter:
            continue
        jac = inter / len(sa | sb)
        cont = inter / min(len(sa), len(sb))
        if jac >= jaccard_th or (cont >= containment_th and min(len(sa), len(sb)) >= 3):
            link_sims[(ia, ib)] = (round(jac, 3), round(cont, 3))
            if dsu.union(ia, ib):
                linked += 1

    if verbose:
        dupes = sum(1 for v in by_norm.values() if len(v) > 1)
        print(f"  {linked} lexical links joined distinct texts "
              f"({dupes} texts repeat verbatim across files)")

    # --- semantic pass: same assertion, different wording ------------------
    sem_links: dict[tuple[int, int], float] = {}
    suggestions: list[tuple[str, str, float]] = []
    if sem_fn is not None:
        reps = [members[by_norm[u][0]]["text"] for u in uniq]   # display text per distinct norm
        sem = sem_fn(uniq, reps)
        sem_merged = 0
        for (ia, ib), score in sem.items():
            if score >= sem_merge:
                sem_links[(ia, ib)] = score
                if dsu.union(ia, ib):
                    sem_merged += 1
            else:
                suggestions.append((text_hash(uniq[ia]), text_hash(uniq[ib]), score))
        if verbose:
            print(f"  {sem_merged} semantic links merged (cosine >= {sem_merge}), "
                  f"{len(suggestions)} kept as suggestions for review")

    # --- hybrid: redo the joins with a cohesion floor ----------------------
    if floor is not None:
        if vec_fn is None:
            raise SystemExit("error: --floor needs the embedding stage (--embed or --embed-cache-only)")
        import numpy as np
        sim = vec_fn(uniq)                                    # n x n cosine
        for ia, ib in link_sims:
            sim[ia, ib] = sim[ib, ia] = 1.0
        links = [(1.0, ia, ib) for ia, ib in link_sims] + [(s, ia, ib) for (ia, ib), s in sem_links.items()]
        links.sort(key=lambda t: (-t[0], t[1], t[2]))
        group = {i: [i] for i in range(n)}                 # text -> its group's member list
        dsu = DSU(n)
        joined = refused = 0
        for _s, ia, ib in links:
            ga, gb = group[ia], group[ib]
            if ga is gb:
                continue
            if float(sim[np.ix_(ga, gb)].min()) < floor:   # would put two different claims together
                refused += 1
                continue
            merged = ga + gb
            for i in merged:
                group[i] = merged
            dsu.union(ia, ib)
            joined += 1
        if verbose:
            print(f"  hybrid floor {floor}: {joined} joins kept, {refused} refused (chains cut)")

    # --- build groups ------------------------------------------------------
    groups = defaultdict(list)
    for i in range(n):
        groups[dsu.find(i)].append(i)

    clusters = []
    for _root, idxs in groups.items():
        member_keys = [k for i in idxs for k in by_norm[uniq[i]]]
        texts = [members[k]["text"] for k in member_keys]
        # canonical = most common exact text, ties broken by longest
        counts = Counter(texts)
        top = max(counts.items(), key=lambda kv: (kv[1], len(kv[0])))[0]
        iset = set(idxs)
        sims = [v for p, v in link_sims.items() if p[0] in iset and p[1] in iset]
        min_sim = round(min((s[0] for s in sims), default=1.0), 3) if sims else 1.0
        n_sem = sum(1 for p in sem_links if p[0] in iset and p[1] in iset)
        clusters.append({
            "id": "",                       # assigned after sorting
            "canonical_text": top,
            "label": top[:120],
            "member_keys": sorted(member_keys),
            "tags": [],
            "status": "pending",            # pending | approved | rejected
            "notes": "",
            "suggested": [],                # filled in below: likely same assertion
            "auto": {
                "size": len(member_keys),
                "distinct_texts": len(counts),
                "files": len({members[k]["file"] for k in member_keys}),
                "min_link_jaccard": min_sim,
                "lexical_links": len(sims) - n_sem,
                "semantic_links": n_sem,
            },
        })

    clusters.sort(key=lambda c: (-len(c["member_keys"]), c["label"].lower()))
    for i, c in enumerate(clusters, 1):
        c["id"] = f"C{i:05d}"
    return clusters, suggestions


# --------------------------------------------------------------------------
# merging previous review state
# --------------------------------------------------------------------------

def merge_previous(clusters: list, members: dict, prev: dict, verbose: bool, keep_review: bool = False):
    prev_members = prev.get("members") or {}
    prev_clusters = prev.get("clusters") or []

    # 1. member-level manual state
    kept = 0
    for key, pm in prev_members.items():
        m = members.get(key)
        if not m:
            continue
        if pm.get("excluded"):
            m["excluded"] = True
            kept += 1
        if pm.get("manual_cluster"):
            m["manual_cluster"] = pm["manual_cluster"]
            kept += 1

    # 2. map old clusters -> new clusters by member overlap
    new_by_key = {}
    for c in clusters:
        for k in c["member_keys"]:
            new_by_key[k] = c
    # old id -> new id, by member overlap (used to translate dismissals)
    id_map: dict[str, str] = {}
    for pc in prev_clusters:
        votes_all = Counter()
        for k in pc.get("member_keys", []):
            nc = new_by_key.get(k)
            if nc is not None:
                votes_all[nc["id"]] += 1
        if votes_all:
            id_map[pc.get("id", "")] = votes_all.most_common(1)[0][0]

    claimed = set()
    restored = 0
    dismissals = 0
    for pc in prev_clusters:
        has_manual = (pc.get("tags") or pc.get("notes")
                      or pc.get("status", "pending") != "pending"
                      or pc.get("canonical_edited") or pc.get("dismissed"))
        if not has_manual:
            continue
        votes = Counter()
        for k in pc.get("member_keys", []):
            nc = new_by_key.get(k)
            if nc is not None:
                votes[nc["id"]] += 1
        if not votes:
            continue
        target_id = votes.most_common(1)[0][0]
        if target_id in claimed:
            continue
        claimed.add(target_id)
        target = next(c for c in clusters if c["id"] == target_id)
        target["tags"] = list(pc.get("tags") or [])
        target["status"] = pc.get("status", "pending")
        target["notes"] = pc.get("notes", "")
        if pc.get("canonical_edited"):
            target["canonical_text"] = pc.get("canonical_text", target["canonical_text"])
            target["canonical_edited"] = True
        target["prev_id"] = pc.get("id", "")
        old_dis = [id_map.get(d) for d in (pc.get("dismissed") or [])]
        old_dis = sorted({d for d in old_dis if d and d != target_id})
        if old_dis:
            target["dismissed"] = old_dis
            dismissals += len(old_dis)
        restored += 1

    # 3. apply manual moves (member pinned to a cluster). A pin names an OLD cluster
    #    id, and ids are renumbered on every rebuild, so translate it. Every previous
    #    cluster claims ONE new cluster — the one holding most of its own (unpinned)
    #    members, largest first — and no two previous clusters share a destination,
    #    so a manual split survives even if the algorithm re-joins the claims.
    #    keep_review: treat every member of every previous 2+ claim cluster as pinned,
    #    so reviewed groupings come back exactly; new claims can still join them.
    pinned_to = defaultdict(set)
    for key, m in members.items():
        if m.get("manual_cluster"):
            pinned_to[m["manual_cluster"]].add(key)
    if keep_review:
        for pc in prev_clusters:
            if len(pc.get("member_keys", [])) >= 2:
                for k in pc["member_keys"]:
                    if k in members and not members[k].get("manual_cluster"):
                        members[k]["manual_cluster"] = pc["id"]
                        pinned_to[pc["id"]].add(k)
    next_num = max((int(c["id"][1:]) for c in clusters if c["id"][1:].isdigit()), default=0) + 1
    by_id = {c["id"]: c for c in clusters}
    dest_of: dict[str, dict] = {}
    taken: set[str] = set()
    for pc in sorted(prev_clusters, key=lambda pc: -len(pc.get("member_keys", []))):
        old, keys = pc.get("id", ""), pc.get("member_keys", [])
        if len(keys) < 2 and old not in pinned_to:
            continue
        own = [k for k in keys if k not in pinned_to[old] or keep_review]
        anchor = own or list(pinned_to[old])
        votes = Counter(new_by_key[k]["id"] for k in anchor if k in new_by_key)
        target = next((cid for cid, _ in votes.most_common() if cid not in taken), None)
        if target is None:
            if old not in pinned_to:
                continue                      # nothing pinned here: no need for a cluster of its own
            fresh = {"id": f"C{next_num:05d}", "label": "", "canonical_text": "", "member_keys": [],
                     "tags": [], "status": "pending", "notes": "", "suggested": [],
                     "auto": {"size": 0, "manual": True, "from_review": old}}
            next_num += 1
            clusters.append(fresh)
            by_id[fresh["id"]] = fresh
            target = fresh["id"]
        taken.add(target)
        dest_of[old] = by_id[target]

    moved = 0
    for key, m in members.items():
        tgt = m.get("manual_cluster")
        if not tgt:
            continue
        dest = dest_of.get(tgt)
        if dest is None:
            m["manual_cluster"] = None
            continue
        m["manual_cluster"] = dest["id"]
        for c in clusters:
            if key in c["member_keys"] and c is not dest:
                c["member_keys"].remove(key)
        if key not in dest["member_keys"]:
            dest["member_keys"].append(key)
            moved += 1
    clusters[:] = [c for c in clusters if c["member_keys"]]
    for c in clusters:                       # fresh clusters made for a reviewed group
        if not c.get("canonical_text"):
            text = members[c["member_keys"][0]]["text"]
            c["canonical_text"], c["label"] = text, text[:120]

    if verbose:
        print(f"  merged previous review state: {restored} clusters, "
              f"{kept} member flags, {moved} manual moves, {dismissals} dismissals")
        if any(pc.get("suggested") for pc in prev_clusters):
            print("  note: semantic suggestions were dropped (cluster ids changed) — "
                  "re-run suggest_semantic.py, the embedding cache makes it cheap")


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", required=True, help="folder containing the entity JSON files")
    ap.add_argument("--out", default="clusters.json", help="output file (default clusters.json)")
    ap.add_argument("--jaccard", type=float, default=0.55,
                    help="word-trigram Jaccard threshold to link two claims (default 0.55)")
    ap.add_argument("--containment", type=float, default=0.80,
                    help="containment threshold — catches a short claim nested in a longer "
                         "version of itself (default 0.80)")
    ap.add_argument("--min-tokens", type=int, default=5,
                    help="ignore refs whose text has fewer tokens (default 5)")
    ap.add_argument("--block-tokens", type=int, default=12,
                    help="rarest tokens per claim used for blocking (default 8)")
    ap.add_argument("--max-bucket", type=int, default=600,
                    help="skip blocking buckets larger than this (default 600)")
    ap.add_argument("--lsh-bands", type=int, default=8,
                    help="MinHash LSH bands; more = more recall, slower (default 8)")
    sem = ap.add_argument_group("semantic stage (same assertion, different wording)")
    sem.add_argument("--embed", action="store_true",
                     help="also link claims by meaning, using Gemini embeddings")
    sem.add_argument("--embed-model", default="gemini-embedding-001")
    sem.add_argument("--embed-dim", type=int, default=768,
                     help="embedding dimensionality (default 768)")
    sem.add_argument("--embed-batch", type=int, default=50,
                     help="texts per API call; shrinks automatically if rejected")
    sem.add_argument("--api-key", default="",
                     help="defaults to $GEMINI_API_KEY / $GOOGLE_API_KEY, or a .env file")
    sem.add_argument("--env-file", default=".env",
                     help="file to read the API key from (default ./.env)")
    sem.add_argument("--embed-cache-only", action="store_true",
                     help="use only already-cached vectors, never call the API")
    sem.add_argument("--semantic", type=float, default=0.84,
                     help="cosine at or above which a pair becomes a SUGGESTION (default 0.84)")
    sem.add_argument("--semantic-merge", type=float, default=0.92,
                     help="cosine at or above which a pair is MERGED outright (default 0.92)")
    sem.add_argument("--floor", type=float, default=None,
                     help="hybrid linkage: refuse any join that would put two texts with similarity "
                          "below this in one cluster (e.g. 0.85; see experiment/README.md). "
                          "Default: off = plain single linkage")
    ap.add_argument("--keep-review", action="store_true",
                    help="keep every previously reviewed 2+ claim cluster exactly as it was; the "
                         "clustering method then only decides where NEW or unclustered claims go")
    sem.add_argument("--max-suggestions", type=int, default=8,
                     help="suggestions kept per cluster (default 8)")
    ap.add_argument("--rebuild", action="store_true",
                    help="discard any previous review state instead of merging it")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    verbose = not args.quiet
    t0 = time.time()
    load_dotenv(args.env_file, verbose and args.embed)
    root = os.path.abspath(os.path.expanduser(args.root))
    if not os.path.isdir(root):
        print(f"error: --root is not a directory: {root}", file=sys.stderr)
        return 2

    if verbose:
        print(f"scanning {root}")
    members, stats = load_members(root, args.out, args.min_tokens, verbose)
    if verbose:
        print(f"  {stats['files_with_refs']} files with refs, "
              f"{stats['refs_loaded']} claims loaded "
              f"({stats['refs_too_short']} too short, {stats['refs_empty']} empty, "
              f"{stats['files_failed']} unreadable)")

    if not members:
        print("no claims found — nothing to cluster", file=sys.stderr)
        return 1

    # --- optional semantic stage ------------------------------------------
    sem_fn = None
    cache_path = os.path.splitext(args.out)[0] + ".embcache.json"
    cache = {}
    if args.embed:
        if args.semantic_merge < args.semantic:
            print("error: --semantic-merge must be >= --semantic", file=sys.stderr)
            return 2
        cache = load_cache(cache_path)
        api_key = (args.api_key or os.environ.get("GEMINI_API_KEY")
                   or os.environ.get("GOOGLE_API_KEY") or "")

        def sem_fn(uniq, reps, _c=cache, _k=api_key):
            hashes = [text_hash(u) for u in uniq]
            if not args.embed_cache_only:
                added = embed_missing(list(zip(hashes, reps)), _c, args.embed_model,
                                      _k, args.embed_batch, args.embed_dim, verbose)
                if added:
                    save_cache(cache_path, _c)
                    if verbose:
                        print(f"  embeddings cached in {os.path.basename(cache_path)}")
            elif verbose:
                print(f"  embeddings: cache-only, {len(_c)} vectors available")
            return semantic_pairs(hashes, _c, args.semantic, 512, verbose)

    def vec_fn(uniq, _c=cache):
        """Full cosine matrix of the distinct texts (rows without a vector stay 0)."""
        import numpy as np
        mat = np.zeros((len(uniq), args.embed_dim), dtype="float32")
        for i, u in enumerate(uniq):
            v = _c.get(text_hash(u))
            if v:
                mat[i] = v
        mat /= (np.linalg.norm(mat, axis=1, keepdims=True) + 1e-9)
        return mat @ mat.T

    if args.floor is not None and not args.embed:
        print("error: --floor needs --embed (add --embed-cache-only to avoid API calls)", file=sys.stderr)
        return 2

    if verbose:
        print("clustering" + (f" (hybrid: single linkage + floor {args.floor})" if args.floor is not None else ""))
    clusters, suggestions = cluster_members(
        members, args.jaccard, args.containment, args.block_tokens, args.max_bucket,
        verbose, bands=args.lsh_bands, sem_fn=sem_fn, sem_merge=args.semantic_merge,
        floor=args.floor, vec_fn=vec_fn if args.embed else None)

    prev = None
    if not args.rebuild and os.path.exists(args.out):
        try:
            with open(args.out, "r", encoding="utf-8") as fh:
                prev = json.load(fh)
        except Exception as exc:  # noqa: BLE001
            print(f"  ! could not read previous {args.out}: {exc}", file=sys.stderr)
    if prev:
        merge_previous(clusters, members, prev, verbose, keep_review=args.keep_review)
        for c in clusters:
            c["auto"]["size"] = len(c["member_keys"])

    dismissed = set(prev.get("dismissed_pairs") or []) if prev else set()

    # --- attach cross-cluster suggestions ----------------------------------
    if suggestions:
        hash_to_cluster = {}
        for c in clusters:
            for k in c["member_keys"]:
                hash_to_cluster[text_hash(members[k]["norm"])] = c["id"]
        by_cluster = defaultdict(dict)
        for ha, hb, score in suggestions:
            ca, cb = hash_to_cluster.get(ha), hash_to_cluster.get(hb)
            if not ca or not cb or ca == cb:
                continue                      # already in one cluster
            pair = "|".join(sorted((ha, hb)))
            if pair in dismissed:
                continue
            for src, dst in ((ca, cb), (cb, ca)):
                cur = by_cluster[src].get(dst)
                if cur is None or score > cur["score"]:
                    by_cluster[src][dst] = {"id": dst, "score": score, "pair": pair}
        for c in clusters:
            picks = sorted(by_cluster.get(c["id"], {}).values(),
                           key=lambda x: -x["score"])
            c["suggested"] = picks[:args.max_suggestions]
        if verbose:
            n_with = sum(1 for c in clusters if c["suggested"])
            print(f"  {n_with} clusters carry merge suggestions "
                  f"(cosine {args.semantic}-{args.semantic_merge})")

    tags = sorted({t for c in clusters for t in c.get("tags", [])})
    multi = [c for c in clusters if len(c["member_keys"]) > 1]

    out = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "source_dir": root,
        "params": {
            "jaccard": args.jaccard,
            "containment": args.containment,
            "min_tokens": args.min_tokens,
            "block_tokens": args.block_tokens,
            "max_bucket": args.max_bucket,
            "lsh_bands": args.lsh_bands,
            "embed": bool(args.embed),
            "embed_model": args.embed_model if args.embed else "",
            "semantic": args.semantic if args.embed else None,
            "semantic_merge": args.semantic_merge if args.embed else None,
            "floor": args.floor,
            "linkage": "hybrid (single + floor)" if args.floor is not None else "single",
        },
        "stats": {
            "files_seen": stats["files_seen"],
            "files_with_refs": stats["files_with_refs"],
            "files_failed": stats["files_failed"],
            "claims": len(members),
            "clusters": len(clusters),
            "multi_member_clusters": len(multi),
            "singletons": len(clusters) - len(multi),
            "suggestions": sum(len(c.get("suggested") or []) for c in clusters),
        },
        "dismissed_pairs": sorted(dismissed),
        "tags": tags,
        "clusters": clusters,
        "members": members,
    }

    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, args.out)

    if verbose:
        print(f"\nwrote {args.out}")
        print(f"  {len(members)} claims -> {len(clusters)} clusters "
              f"({len(multi)} with 2+ members, {len(clusters) - len(multi)} singletons)")
        for c in clusters[:8]:
            print(f"   {c['id']}  x{len(c['member_keys']):<3} {c['label'][:88]}")
        print(f"  done in {time.time() - t0:.1f}s")
        print(f"\nnext:  python3 review_server.py --data {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
