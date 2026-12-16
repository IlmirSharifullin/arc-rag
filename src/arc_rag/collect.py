# Сбор сырых данных в data/raw: вики Fandom (MediaWiki API), JSON сообщества RaidTheory/arcraiders-data,
# API MetaForge и патчноуты с arcraiders.com. User-Agent без личных данных, паузы между запросами,
# ответы сохраняются как есть.

import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

USER_AGENT = "Mozilla/5.0 (compatible; arc-rag-course-bot/0.1; educational RAG project)"
PAUSE_SEC = 1.5

WIKI_API = "https://arc-raiders.fandom.com/api.php"
METAFORGE_API = "https://metaforge.app/api/arc-raiders"
COMMUNITY_REPO = "https://github.com/RaidTheory/arcraiders-data"
NEWS_BASE = "https://arcraiders.com"
NEWS_TAGS = ["/news/tag/patch-notes", "/news/tag/hotfix"]


def _session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _get(session: requests.Session, url: str, params: dict | None = None, retries: int = 3) -> requests.Response:
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=60)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 503):
                time.sleep(10 * (attempt + 1))
                continue
            r.raise_for_status()
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed: {url}")


# вики
def fetch_wiki(raw_dir: Path, pause: float = PAUSE_SEC) -> dict:
    # все статьи основного пространства (без редиректов): wikitext, категории, время правки
    out = raw_dir / "wiki"
    out.mkdir(parents=True, exist_ok=True)
    s = _session()

    titles: list[str] = []
    params = {"action": "query", "list": "allpages", "apnamespace": 0, "apfilterredir": "nonredirects",
              "aplimit": 500, "format": "json"}
    while True:
        d = _get(s, WIKI_API, params).json()
        titles += [p["title"] for p in d["query"]["allpages"]]
        if "continue" not in d:
            break
        params.update(d["continue"])
        time.sleep(pause)

    pages = []
    for i in range(0, len(titles), 50):
        batch = titles[i:i + 50]
        params = {"action": "query", "prop": "revisions|categories|info", "titles": "|".join(batch),
                  "rvprop": "content|timestamp|ids", "rvslots": "main", "cllimit": "max",
                  "inprop": "url", "format": "json", "formatversion": 2, "maxlag": 5}
        d = _get(s, WIKI_API, params).json()
        (out / f"batch_{i // 50:03d}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        pages += d["query"]["pages"]
        time.sleep(pause)

    meta = {"source": "fandom", "api": WIKI_API, "fetched_at": _now(), "pages": len(pages)}
    (out / "_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


# данные сообщества (git)
def fetch_community_repo(raw_dir: Path) -> dict:
    # неглубокий клон без картинок: нужны только JSON
    target = raw_dir / "arcraiders-data"
    if (target / ".git").exists():
        subprocess.run(["git", "-C", str(target), "pull", "--depth", "1", "-q"], check=True)
    else:
        subprocess.run(["git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", "-q",
                        COMMUNITY_REPO, str(target)], check=True)
        subprocess.run(["git", "-C", str(target), "sparse-checkout", "set", "--no-cone",
                        "/*.json", "/*.md", "/items/", "/quests/", "/hideout/", "/map-events/", "/LICENSE"],
                       check=True)
    commit = subprocess.run(["git", "-C", str(target), "log", "-1", "--format=%H %cI"],
                            capture_output=True, text=True, check=True).stdout.split()
    meta = {"source": "arcraiders-data", "repo": COMMUNITY_REPO, "commit": commit[0],
            "commit_date": commit[1], "fetched_at": _now()}
    (raw_dir / "arcraiders-data.meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


# MetaForge
METAFORGE_ENDPOINTS = {"items": True, "quests": True, "arcs": True, "traders": False}


def fetch_metaforge(raw_dir: Path, pause: float = PAUSE_SEC) -> dict:
    out = raw_dir / "metaforge"
    out.mkdir(parents=True, exist_ok=True)
    s = _session()
    counts = {}
    for name, paginated in METAFORGE_ENDPOINTS.items():
        if not paginated:
            d = _get(s, f"{METAFORGE_API}/{name}").json()
            (out / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            counts[name] = len(d.get("data", {}))
            time.sleep(pause)
            continue
        rows, page = [], 1
        while True:
            d = _get(s, f"{METAFORGE_API}/{name}", {"page": page, "limit": 100}).json()
            rows += d["data"]
            time.sleep(pause)
            if not d.get("pagination", {}).get("hasNextPage"):
                break
            page += 1
        (out / f"{name}.json").write_text(json.dumps({"data": rows}, ensure_ascii=False), encoding="utf-8")
        counts[name] = len(rows)
    meta = {"source": "metaforge", "api": METAFORGE_API, "fetched_at": _now(), "counts": counts}
    (out / "_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


# патчноуты
def fetch_patch_notes(raw_dir: Path, pause: float = PAUSE_SEC) -> dict:
    out = raw_dir / "patchnotes"
    out.mkdir(parents=True, exist_ok=True)
    s = _session()
    links: set[str] = set()
    for tag in NEWS_TAGS:
        html = _get(s, NEWS_BASE + tag).text
        links |= {l for l in re.findall(r'href="(/news/[^"#?]+)"', html) if "/tag/" not in l}
        time.sleep(pause)
    saved = []
    for link in sorted(links):
        slug = link.rsplit("/", 1)[-1]
        html = _get(s, NEWS_BASE + link).text
        (out / f"{slug}.html").write_text(html, encoding="utf-8")
        saved.append({"slug": slug, "url": NEWS_BASE + link})
        time.sleep(pause)
    meta = {"source": "arcraiders.com", "fetched_at": _now(), "pages": saved}
    (out / "_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def raw_data_version(raw_dir: Path) -> dict:
    # какой снимок каждого источника лежит в data/raw (коммит / дата скачивания)
    def read(path):
        p = raw_dir / path
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    community, wiki = read("arcraiders-data.meta.json"), read("wiki/_meta.json")
    metaforge, patches = read("metaforge/_meta.json"), read("patchnotes/_meta.json")
    return {
        "arcraiders-data": {"commit": community.get("commit", "")[:10], "commit_date": community.get("commit_date"),
                            "fetched_at": community.get("fetched_at")},
        "fandom": {"fetched_at": wiki.get("fetched_at"), "pages": wiki.get("pages")},
        "metaforge": {"fetched_at": metaforge.get("fetched_at")},
        "arcraiders.com": {"fetched_at": patches.get("fetched_at"), "pages": len(patches.get("pages", []))},
    }
