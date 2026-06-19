import sys
import json
from datetime import datetime, timezone, timedelta
from DeskOsSupport import readInputParams, writeOutput


# ============================================================
# LOCAL + DESKOS OUTPUT WRAPPER
# ============================================================

def writeOutputWithFile(output, filename="output.json"):
    """
    - Writes output to STDOUT (DeskOS requirement)
    - Also writes output.json for local debugging
    """
    writeOutput(output)

    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(output, f, indent=2)
    except Exception:
        pass


# ============================================================
# HELPERS
# ============================================================

def parse_dt(x):
    if x is None:
        return None
    if isinstance(x, datetime):
        return x.replace(tzinfo=timezone.utc) if x.tzinfo is None else x.astimezone(timezone.utc)
    if isinstance(x, str):
        s = x.strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            except Exception:
                continue
    return None


def normalize(txt: str) -> str:
    return (txt or "").lower()


# ============================================================
# READ INPUT
# ============================================================

data = readInputParams(sys.argv[1])

# ---- From Component 2 ----
eligible_symbols = data.get("eligible_symbols", []) or []
bars_by_symbol = data.get("bars_by_symbol", {}) or {}

# ---- From Component 1 ----
run_context = data.get("run_context") or {}
aliases = run_context.get("aliases", {}) or {}
params = run_context.get("params", {}) or {}

NEWS_TTL_HOURS = int(params.get("news_ttl_hours", 36))

# ---- From SQL ----
pub_times = data.get("published_time", []) or []
titles = data.get("title", []) or []
summaries = data.get("summary", []) or []
urls = data.get("url", []) or []


# ============================================================
# FILTER NEWS BY TTL
# ============================================================

now_utc = datetime.now(timezone.utc)
cutoff = now_utc - timedelta(hours=NEWS_TTL_HOURS)

articles = []
for pt, t, s, u in zip(pub_times, titles, summaries, urls):
    dt = parse_dt(pt)
    if not dt or dt < cutoff:
        continue
    articles.append({
        "ts": dt,
        "title": t or "",
        "summary": s or "",
        "url": u or ""
    })


# ============================================================
# MATCH ARTICLES → DIRTY SYMBOLS
# ============================================================

dirty_symbols = set()
dirty_reasons = {}

for sym in eligible_symbols:
    sym_aliases = aliases.get(sym, [sym])
    sym_aliases_norm = [normalize(a) for a in sym_aliases if a]

    for art in articles:
        blob = normalize(art["title"] + " " + art["summary"])

        matched_alias = None
        for a in sym_aliases_norm:
            if a and a in blob:
                matched_alias = a
                break

        if matched_alias:
            dirty_symbols.add(sym)
            dirty_reasons.setdefault(sym, []).append({
                "matched": matched_alias,
                "title": art["title"],
                "ts": art["ts"].isoformat(),
                "url": art["url"]
            })


# ============================================================
# FINAL CLEAN / DIRTY
# ============================================================

clean_symbols = [s for s in eligible_symbols if s not in dirty_symbols]
dirty_symbols = sorted(dirty_symbols)

# Limit payload size
for sym in list(dirty_reasons.keys()):
    dirty_reasons[sym] = dirty_reasons[sym][:3]


# ============================================================
# OUTPUT
# ============================================================

output = [{
    "clean_symbols": clean_symbols,
    "dirty_symbols": dirty_symbols,
    "dirty_reasons": dirty_reasons,
    "bars_by_symbol": bars_by_symbol,
    "run_context": run_context,
    "debug": {
        "news_ttl_hours": NEWS_TTL_HOURS,
        "articles_used": len(articles)
    }
}]

writeOutputWithFile(output)
