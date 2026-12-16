# Разбор сырых данных в документы (занятие 3). У каждого документа: doc_id, source, format, parser, title,
# text (markdown, заголовки сохранены), metadata (entity_id — общий для одной сущности из разных источников,
# entity_type, url, даты, patch_version, related — связи с другими сущностями) и blocks (структура текста).
# naive_documents — читалка «как в занятии 2» по тем же сырым данным, чтобы было видно, что дал разбор.

import html as html_lib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ENTITY_TYPES = ["quest", "item", "arc", "map", "trader", "workbench", "patch", "topic"]

COSMETIC_TYPES = {"Cosmetic", "Outfits", "Furniture", "Design", "Stencil"}

WIKI_BASE = "https://arc-raiders.fandom.com/wiki/"
COMMUNITY_URL = "https://github.com/RaidTheory/arcraiders-data/blob/main/"
ARCTRACKER_URL = "https://arctracker.io"
METAFORGE_URL = "https://metaforge.app/arc-raiders"


# общие функции
def slugify(name: str) -> str:
    s = name.lower().replace("’", "'").replace("'", "")
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def entity_id(entity_type: str, name: str) -> str:
    return f"{entity_type}:{slugify(name)}"


def en(value) -> str:
    # в данных сообщества переводы хранятся как {"en": ..., "ru": ...}
    if isinstance(value, dict):
        return value.get("en") or ""
    return value or ""


def parse_date(value: str | None) -> str | None:
    # дата -> YYYY-MM-DD
    if not value:
        return None
    value = value.strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value[:10], fmt).date().isoformat()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return None


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _fetched_at(path: Path) -> str:
    if path.exists():
        return _read_json(path).get("fetched_at")
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _doc(doc_id, source, fmt, parser, title, text, blocks=None, **metadata) -> dict:
    return {
        "doc_id": doc_id,
        "source": source,
        "format": fmt,
        "parser": parser,
        "title": title,
        "text": text.strip(),
        "metadata": metadata,
        "blocks": blocks or [],
    }


class Builder:
    # собирает markdown-текст и параллельно список блоков

    def __init__(self, title: str):
        self.lines = [f"# {title}"]
        self.blocks = [{"type": "heading", "level": 1, "text": title}]

    def heading(self, text: str, level: int = 2):
        self.lines += ["", "#" * level + " " + text]
        self.blocks.append({"type": "heading", "level": level, "text": text})

    def para(self, text: str):
        text = (text or "").strip()
        if text:
            self.lines += ["", text]
            self.blocks.append({"type": "paragraph", "text": text})

    def fields(self, pairs: list[tuple[str, object]]):
        rows = [(k, v) for k, v in pairs if v not in (None, "", [], {})]
        if rows:
            self.lines += [""] + [f"{k}: {v}" for k, v in rows]
            self.blocks.append({"type": "fields", "rows": [[k, str(v)] for k, v in rows]})

    def items(self, heading: str | None, values: list[str], level: int = 2):
        values = [v for v in values if v]
        if not values:
            return
        if heading:
            self.heading(heading, level)
        self.lines += [""] + [f"- {v}" for v in values]
        self.blocks.append({"type": "list", "items": values})

    def table(self, rows: list[list[str]]):
        if rows:
            self.lines += [""] + [" | ".join(r) for r in rows]
            self.blocks.append({"type": "table", "rows": rows})

    def text(self) -> str:
        return "\n".join(self.lines)


# версии патчей
def load_patches(raw_dir: Path) -> list[dict]:
    meta_path = raw_dir / "patchnotes" / "_meta.json"
    if not meta_path.exists():
        return []
    patches = []
    for page in _read_json(meta_path)["pages"]:
        html = (raw_dir / "patchnotes" / f"{page['slug']}.html").read_text(encoding="utf-8")
        m = re.search(r'article:published_time" content="([^"]+)"', html)
        t = re.search(r'og:title" content="([^"|]+)', html)
        title = html_lib.unescape(t.group(1).strip()) if t else page["slug"]
        v = re.search(r"(\d+\.\d+(?:\.\d+)?)", title)
        patches.append({"slug": page["slug"], "url": page["url"], "title": title,
                        "version": v.group(1) if v else None,
                        "date": parse_date(m.group(1)) if m else None})
    return sorted(patches, key=lambda p: p["date"] or "")


def infer_patch(date: str | None, patches: list[dict]) -> str | None:
    # последний патч, вышедший не позже date
    if not date:
        return None
    best = None
    for p in patches:
        if p["version"] and p["date"] and p["date"] <= date:
            best = p["version"]
    return best


# JSON сообщества (данные arctracker)
class Community:
    def __init__(self, raw_dir: Path):
        root = raw_dir / "arcraiders-data"
        self.root = root
        self.items = {d["id"]: d for d in (_read_json(p) for p in sorted((root / "items").glob("*.json")))}
        self.quests = {d["id"]: d for d in (_read_json(p) for p in sorted((root / "quests").glob("*.json")))}
        self.hideout = {d["id"]: d for d in (_read_json(p) for p in sorted((root / "hideout").glob("*.json")))}
        self.bots = _read_json(root / "bots.json")
        self.maps = {m["id"]: m for m in _read_json(root / "maps.json")}
        self.trades = _read_json(root / "trades.json")
        ev = root / "map-events" / "map-events.json"
        self.map_events = _read_json(ev) if ev.exists() else {}
        meta_path = raw_dir / "arcraiders-data.meta.json"
        self.meta = _read_json(meta_path) if meta_path.exists() else {}

    def item_name(self, item_id: str) -> str:
        it = self.items.get(item_id)
        return en(it["name"]) if it else item_id.replace("_", " ").title()

    def map_name(self, map_id: str) -> str:
        m = self.maps.get(map_id)
        return en(m["name"]) if m else map_id.replace("_", " ").title()

    def bench_name(self, bench_id: str) -> str:
        h = self.hideout.get(bench_id)
        return en(h["name"]) if h else bench_id.replace("_", " ").title()

    def item_eid(self, item_id: str) -> str:
        return entity_id("item", self.item_name(item_id))

    def qty_list(self, entries) -> list[str]:
        if isinstance(entries, dict):
            entries = [{"itemId": k, "quantity": v} for k, v in entries.items()]
        return [f"{e.get('quantity', 1)}x {self.item_name(e['itemId'])}" for e in entries or []]


def community_documents(raw_dir: Path, patches: list[dict]) -> list[dict]:
    c = Community(raw_dir)
    fetched = c.meta.get("fetched_at")
    docs = []

    # обратные связи
    used_in_quests, rewarded_by, dropped_by, used_in_recipes, bench_upgrades, traded_by = ({} for _ in range(6))
    for q in c.quests.values():
        for e in q.get("requiredItemIds") or []:
            used_in_quests.setdefault(e["itemId"], []).append(en(q["name"]))
        for e in q.get("rewardItemIds") or []:
            rewarded_by.setdefault(e["itemId"], []).append(en(q["name"]))
    for b in c.bots:
        for item_id in b.get("drops") or []:
            dropped_by.setdefault(item_id, []).append(b["name"].title())
    for it in c.items.values():
        for ing in (it.get("recipe") or {}):
            used_in_recipes.setdefault(ing, []).append(en(it["name"]))
    for h in c.hideout.values():
        for lvl in h.get("levels") or []:
            for e in lvl.get("requirementItemIds") or []:
                bench_upgrades.setdefault(e["itemId"], []).append(f"{en(h['name'])} level {lvl['level']}")
    for t in c.trades:
        traded_by.setdefault(t["itemId"], []).append(t)

    # предметы
    for item_id, it in c.items.items():
        name = en(it["name"])
        b = Builder(f"Item: {name}")
        b.fields([("Type", it.get("type")), ("Rarity", it.get("rarity")), ("Sell value", it.get("value")),
                  ("Weight (kg)", it.get("weightKg")), ("Stack size", it.get("stackSize")),
                  ("Found in", it.get("foundIn")), ("Added in", it.get("addedIn"))])
        b.para(en(it.get("description")))
        if it.get("tip"):
            b.para("Tip: " + it["tip"])
        effects = it.get("effects") or {}
        b.items("Effects", [f"{en(v) or k}: {v.get('value')}" for k, v in effects.items() if isinstance(v, dict)])
        stats = [(k.title(), it[k]) for k in ("damage", "fireRate", "range", "stability", "agility", "stealth")
                 if it.get(k) is not None]
        if stats:
            b.heading("Weapon stats")
            b.fields(stats)
        if it.get("recipe"):
            b.heading("Crafting")
            benches = it.get("craftBench") or []
            benches = [benches] if isinstance(benches, str) else benches
            bench = " or ".join(c.bench_name(x) for x in benches) or None
            b.fields([("Crafted at", bench), ("Bench level required", it.get("stationLevelRequired")),
                      ("Crafted quantity", it.get("craftQuantity")),
                      ("Requires blueprint", "yes" if it.get("blueprintLocked") else None)])
            b.items(None, c.qty_list(it["recipe"]))
        if it.get("upgradeCost"):
            b.items("Upgrade cost", c.qty_list(it["upgradeCost"]))
        if it.get("recyclesInto"):
            b.items("Recycles into", c.qty_list(it["recyclesInto"]))
        if it.get("salvagesInto"):
            b.items("Salvages into", c.qty_list(it["salvagesInto"]))
        vendors = [f"{v['trader']} for {', '.join(f'{q} {k}' for k, q in (v.get('cost') or {}).items())}"
                   for v in it.get("vendors") or []]
        vendors += [f"{t['trader']} (barter: {t['cost']['quantity']}x {c.item_name(t['cost']['itemId'])}"
                    f"{', daily limit ' + str(t['dailyLimit']) if t.get('dailyLimit') else ''})"
                    for t in traded_by.get(item_id, [])]
        b.items("Sold by traders", vendors)
        b.items("Dropped by ARC", sorted(set(dropped_by.get(item_id, []))))
        b.items("Needed for quests", sorted(set(used_in_quests.get(item_id, []))))
        b.items("Quest reward from", sorted(set(rewarded_by.get(item_id, []))))
        b.items("Used to craft", sorted(set(used_in_recipes.get(item_id, [])))[:30])
        b.items("Needed for workbench upgrades", bench_upgrades.get(item_id, []))
        if it.get("compatibleWith"):
            b.items("Compatible with", it["compatibleWith"])

        related = {c.item_eid(i) for i in list(it.get("recipe") or {}) + list(it.get("recyclesInto") or {})}
        related |= {entity_id("quest", q) for q in used_in_quests.get(item_id, []) + rewarded_by.get(item_id, [])}
        related |= {entity_id("arc", a) for a in dropped_by.get(item_id, [])}
        related |= {entity_id("trader", v["trader"]) for v in it.get("vendors") or []}
        updated = parse_date(it.get("updatedAt"))
        docs.append(_doc(f"community:item:{item_id}", "arcraiders-data", "json", "json-template", name, b.text(),
                         b.blocks, entity_id=entity_id("item", name), entity_type="item",
                         url=f"{ARCTRACKER_URL}/items/{item_id}", raw_path=f"items/{item_id}.json",
                         fetched_at=fetched, updated_at=updated,
                         patch_version=infer_patch(updated, patches), patch_version_inferred=True,
                         related=sorted(related)))

    # квесты
    for qid, q in c.quests.items():
        name = en(q["name"])
        b = Builder(f"Quest: {name}")
        maps = [c.map_name(m) for m in q.get("map") or []]
        b.fields([("Quest giver (trader)", q.get("trader")), ("Maps", ", ".join(maps) or "any map"),
                  ("XP", q.get("xp") or None)])
        b.heading("Description")
        b.para(en(q.get("description")))
        b.items("Objectives", [en(o) for o in q.get("objectives") or []])
        if q.get("objectivesOneRound"):
            b.para("All objectives must be completed in one round.")
        b.items("Required items (to deliver)", c.qty_list(q.get("requiredItemIds")))
        b.items("Rewards", c.qty_list(q.get("rewardItemIds")))
        b.items("Items granted at start", c.qty_list(q.get("grantedItemIds")))
        if q.get("otherRequirements"):
            b.items("Other requirements", [en(o) if not isinstance(o, str) else o for o in q["otherRequirements"]])
        prev = [en(c.quests[i]["name"]) for i in q.get("previousQuestIds") or [] if i in c.quests]
        nxt = [en(c.quests[i]["name"]) for i in q.get("nextQuestIds") or [] if i in c.quests]
        b.heading("Quest chain")
        b.fields([("Previous quest", ", ".join(prev) or "none"), ("Next quest", ", ".join(nxt) or "none")])

        related = {c.item_eid(e["itemId"]) for e in (q.get("requiredItemIds") or []) + (q.get("rewardItemIds") or [])}
        related |= {entity_id("map", m) for m in maps} | {entity_id("trader", q.get("trader") or "")}
        related |= {entity_id("quest", n) for n in prev + nxt}
        updated = parse_date(q.get("updatedAt"))
        docs.append(_doc(f"community:quest:{qid}", "arcraiders-data", "json", "json-template", name, b.text(),
                         b.blocks, entity_id=entity_id("quest", name), entity_type="quest",
                         url=f"{ARCTRACKER_URL}/quests/{qid}", raw_path=f"quests/{qid}.json",
                         fetched_at=fetched, updated_at=updated,
                         patch_version=infer_patch(updated, patches), patch_version_inferred=True,
                         related=sorted(related - {"trader:"})))

    # враги ARC
    for bot in c.bots:
        name = bot["name"].title()
        b = Builder(f"ARC enemy: {name}")
        b.fields([("Class", bot.get("type")), ("Threat level", bot.get("threat")),
                  ("XP for destroying", bot.get("destroyXp")), ("XP for looting", bot.get("lootXp"))])
        b.para(bot.get("description"))
        if bot.get("weakness"):
            b.heading("Weakness")
            b.para(bot["weakness"])
        maps = [c.map_name(m) for m in bot.get("maps") or []]
        b.items("Found on maps", maps)
        b.items("Drops (loot)", [c.item_name(i) for i in bot.get("drops") or []])
        related = {c.item_eid(i) for i in bot.get("drops") or []} | {entity_id("map", m) for m in maps}
        docs.append(_doc(f"community:arc:{bot['id']}", "arcraiders-data", "json", "json-template", name, b.text(),
                         b.blocks, entity_id=entity_id("arc", name), entity_type="arc",
                         url=f"{ARCTRACKER_URL}/arcs", raw_path="bots.json", fetched_at=fetched,
                         updated_at=parse_date(c.meta.get("commit_date")), patch_version=None,
                         related=sorted(related)))

    # карты (собираются из квестов, ботов и событий)
    event_names = sorted(v.get("displayName") for k, v in (c.map_events.get("eventTypes") or {}).items()
                         if k != "none" and isinstance(v, dict))
    for map_id, m in c.maps.items():
        name = en(m["name"])
        b = Builder(f"Map: {name}")
        arcs = sorted(bt["name"].title() for bt in c.bots if map_id in (bt.get("maps") or []))
        quests = sorted(en(q["name"]) for q in c.quests.values() if map_id in (q.get("map") or []))
        b.items("ARC enemies on this map", arcs)
        b.items("Quests on this map", quests)
        related = {entity_id("arc", a) for a in arcs} | {entity_id("quest", q) for q in quests}
        docs.append(_doc(f"community:map:{map_id}", "arcraiders-data", "json", "json-template", name, b.text(),
                         b.blocks, entity_id=entity_id("map", name), entity_type="map",
                         url=f"{ARCTRACKER_URL}/maps", raw_path="maps.json", fetched_at=fetched,
                         updated_at=parse_date(c.meta.get("commit_date")), patch_version=None,
                         related=sorted(related)))

    if event_names:
        b = Builder("Map events and map conditions")
        b.para("Map events (map conditions) that can be active on a map in a round:")
        b.items(None, event_names)
        docs.append(_doc("community:topic:map_events", "arcraiders-data", "json", "json-template",
                         "Map events", b.text(), b.blocks, entity_id="topic:map_events", entity_type="topic",
                         url=f"{ARCTRACKER_URL}/maps", raw_path="map-events/map-events.json", fetched_at=fetched,
                         updated_at=parse_date(c.meta.get("commit_date")), patch_version=None, related=[]))

    # торговцы
    traders = sorted({q["trader"] for q in c.quests.values() if q.get("trader")} | {t["trader"] for t in c.trades})
    for trader in traders:
        b = Builder(f"Trader: {trader}")
        quests = sorted(en(q["name"]) for q in c.quests.values() if q.get("trader") == trader)
        offers = [(en(it["name"]), v) for it in c.items.values()
                  for v in it.get("vendors") or [] if v["trader"] == trader]
        sells = [f"{it_name} for {', '.join(f'{q} {k}' for k, q in (v.get('cost') or {}).items())}"
                 for it_name, v in sorted(offers, key=lambda x: x[0])]
        barter = [f"{t['quantity']}x {c.item_name(t['itemId'])} for {t['cost']['quantity']}x "
                  f"{c.item_name(t['cost']['itemId'])}" for t in c.trades if t["trader"] == trader]
        b.items("Quests given", quests)
        b.items("Sells for coins", sells)
        b.items("Barter trades", barter)
        related = {entity_id("quest", q) for q in quests}
        docs.append(_doc(f"community:trader:{slugify(trader)}", "arcraiders-data", "json", "json-template", trader,
                         b.text(), b.blocks, entity_id=entity_id("trader", trader), entity_type="trader",
                         url=f"{ARCTRACKER_URL}/traders", raw_path="trades.json", fetched_at=fetched,
                         updated_at=parse_date(c.meta.get("commit_date")), patch_version=None,
                         related=sorted(related)))

    # верстаки
    for hid, h in c.hideout.items():
        name = en(h["name"])
        b = Builder(f"Workbench: {name}")
        b.fields([("Max level", h.get("maxLevel"))])
        rows = [["Level", "Effect", "Upgrade cost"]]
        for lvl in h.get("levels") or []:
            cost = c.qty_list(lvl.get("requirementItemIds")) + [en(o) if not isinstance(o, str) else o
                                                                 for o in lvl.get("otherRequirements") or []]
            rows.append([str(lvl["level"]), en(lvl.get("description")) or "-", ", ".join(cost) or "none"])
        if len(rows) > 1:
            b.heading("Levels and upgrade costs")
            b.table(rows)
        crafted = sorted(en(it["name"]) for it in c.items.values()
                         if hid in ([it["craftBench"]] if isinstance(it.get("craftBench"), str) else it.get("craftBench") or []))
        b.items("Items crafted here", crafted)
        related = {c.item_eid(e["itemId"]) for lvl in h.get("levels") or [] for e in lvl.get("requirementItemIds") or []}
        docs.append(_doc(f"community:workbench:{hid}", "arcraiders-data", "json", "json-template", name, b.text(),
                         b.blocks, entity_id=entity_id("workbench", name), entity_type="workbench",
                         url=f"{ARCTRACKER_URL}/hideout", raw_path=f"hideout/{hid}.json", fetched_at=fetched,
                         updated_at=parse_date(c.meta.get("commit_date")), patch_version=None,
                         related=sorted(related)))
    return docs


# вики
_TABLE_RE = re.compile(r"^\{\|.*?^\|\}", re.S | re.M)


def _wikitable_rows(table: str) -> list[list[str]]:
    import mwparserfromhell as mwp

    rows, cur = [], []
    for line in table.splitlines()[1:]:
        line = line.strip()
        if line.startswith("|}"):
            break
        if line.startswith("|-") or line.startswith("|+"):
            if cur:
                rows.append(cur)
            cur = []
            continue
        if line.startswith(("!", "|")):
            sep = "!!" if line.startswith("!") else "||"
            for cell in line[1:].split(sep):
                if "|" in cell and "[[" not in cell and "{{" not in cell:  # атрибуты ячейки: style="..." | значение
                    cell = cell.split("|")[-1]
                cur.append(mwp.parse(cell).strip_code().strip())
        elif cur:
            cur[-1] = (cur[-1] + " " + mwp.parse(line).strip_code().strip()).strip()
    if cur:
        rows.append(cur)
    return [r for r in rows if any(re.search(r"[A-Za-z0-9]", c) for c in r)]


def _clean_inline(text: str) -> str:
    import mwparserfromhell as mwp

    text = re.sub(r"<br\s*/?>", ", ", text, flags=re.I)
    text = re.sub(r"\[\[(?:File|Image|Category):[^\]]*\]\]", "", text, flags=re.I)
    out = mwp.parse(text).strip_code(normalize=True, collapse=True)
    out = re.sub(r"<[^>]+>", "", out)
    return re.sub(r"\s+", " ", html_lib.unescape(out)).strip()


def parse_wikitext(title: str, wikitext: str) -> tuple[str, list[dict], dict]:
    # wikitext -> (markdown, блоки, поля инфобокса)
    import mwparserfromhell as mwp

    wikitext = wikitext.replace("{{PAGENAME}}", title)
    infobox = {}
    code = mwp.parse(wikitext)
    templates = code.filter_templates(recursive=False)
    if templates and wikitext.lstrip().startswith("{{"):
        tpl = templates[0]
        for p in tpl.params:
            key = str(p.name).strip()
            val = _clean_inline(str(p.value))
            if val and key not in {"image", "name", "caption"} and not key.startswith("image"):
                infobox[key] = val
        wikitext = wikitext.replace(str(tpl), "", 1)

    b = Builder(title)
    if infobox:
        b.fields([(k.replace("_", " ").capitalize(), v) for k, v in infobox.items()])

    # таблицы заменяются метками, потом выводятся строками
    tables = []

    def _tab(m):
        tables.append(_wikitable_rows(m.group(0)))
        return f"\n@@TABLE{len(tables) - 1}@@\n"

    wikitext = _TABLE_RE.sub(_tab, wikitext)
    wikitext = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", "", wikitext, flags=re.S | re.I)
    # в оставшихся многострочных шаблонах (InfoGridCards) текст лежит в параметрах
    for tpl in mwp.parse(wikitext).filter_templates(recursive=False):
        raw_tpl = str(tpl)
        if "\n" in raw_tpl:
            values = [_clean_inline(str(par.value)) for par in tpl.params]
            values = [v for v in values if len(v.split()) >= 2]
            wikitext = wikitext.replace(raw_tpl, "\n" + "\n".join(f"* {v}" for v in values) + "\n", 1)

    para, items = [], []

    def flush():
        if para:
            b.para(" ".join(para))
            para.clear()
        if items:
            b.items(None, list(items))
            items.clear()

    for line in wikitext.splitlines():
        s = line.strip()
        h = re.match(r"^(=+)\s*(.*?)\s*\1\s*$", s)
        if h:
            flush()
            heading = _clean_inline(h.group(2))
            if heading:
                b.heading(heading, min(len(h.group(1)), 4))
            continue
        t = re.match(r"^@@TABLE(\d+)@@$", s)
        if t:
            flush()
            b.table(tables[int(t.group(1))])
            continue
        if re.match(r"^[*#:;]+", s):
            if para:
                b.para(" ".join(para))
                para.clear()
            item = _clean_inline(re.sub(r"^[*#:;]+", "", s))
            if item:
                items.append(item)
            continue
        if not s:
            flush()
            continue
        cleaned = _clean_inline(s)
        if cleaned:
            if items:
                b.items(None, list(items))
                items.clear()
            para.append(cleaned)
    flush()
    return b.text(), b.blocks, infobox


WIKI_CATEGORY_TYPES = {"Quests": "quest", "ARC": "arc", "Traders": "trader", "Maps": "map", "Items": "item",
                       "Weapons": "item", "Ammunition": "item", "Medical": "item", "Gadgets": "item",
                       "Grenades & Explosives": "item", "Augments": "item", "Shields": "item"}
WIKI_TEMPLATE_TYPES = {"ItemCard": "item", "ARC": "arc", "Infobox quest": "quest"}
# страницы-списки и обзоры — это topic, даже если у них категория сущности
WIKI_TOPIC_TITLES = {"Items", "Quests", "ARC", "Traders", "Maps", "Weapons", "Ammunition", "Medical", "Gadgets",
                     "Grenades", "Augments", "Shields", "Keys", "Blueprints", "Trinkets", "Attachments",
                     "Gear & Items", "Arc Raiders Wiki", "ARC Raiders", "Projects", "Skill Tree"}


def _known_entities(docs: list[dict]) -> dict[str, str]:
    # slug названия -> entity_id из структурированных источников (тип для страниц вики без категорий)
    out = {}
    for d in docs:
        eid = d["metadata"]["entity_id"]
        out.setdefault(eid.split(":", 1)[1], eid)
    return out


def wiki_documents(raw_dir: Path, patches: list[dict], known: dict[str, str]) -> list[dict]:
    wiki_dir = raw_dir / "wiki"
    fetched = _fetched_at(wiki_dir / "_meta.json")
    docs = []
    for f in sorted(wiki_dir.glob("batch_*.json")):
        for p in _read_json(f)["query"]["pages"]:
            if p.get("missing") or not p.get("revisions"):
                continue
            title = p["title"]
            if title in {"Test"}:
                continue
            rev = p["revisions"][0]
            wikitext = rev["slots"]["main"]["content"]
            if wikitext.lstrip().lower().startswith("#redirect"):
                continue
            cats = [c["title"].split(":", 1)[1] for c in p.get("categories", [])]
            m = re.match(r"\s*\{\{\s*([^|}\n]+)", wikitext)
            template = m.group(1).strip() if m else None

            etype = None
            if title in WIKI_TOPIC_TITLES:
                etype = "topic"
            elif template in WIKI_TEMPLATE_TYPES:
                etype = WIKI_TEMPLATE_TYPES[template]
            else:
                for cat in cats:
                    if cat in WIKI_CATEGORY_TYPES:
                        etype = WIKI_CATEGORY_TYPES[cat]
                        break
            slug = slugify(title)
            if etype is None and slug in known:
                etype = known[slug].split(":")[0]
            etype = etype or "topic"
            eid = known.get(slug) if known.get(slug, "").startswith(etype + ":") else entity_id(etype, title)

            text, blocks, infobox = parse_wikitext(title, wikitext)
            links = {l.split("|")[0].split("#")[0].strip() for l in re.findall(r"\[\[([^\]]+)\]\]", wikitext)}
            related = sorted({known[slugify(l)] for l in links if slugify(l) in known} - {eid})
            updated = parse_date(rev["timestamp"])
            body_words = len(re.findall(r"[A-Za-z]{2,}", text.split("\n", 1)[-1]))
            docs.append(_doc(f"wiki:{title}", "fandom", "wikitext", "mwparserfromhell", title, text, blocks,
                             entity_id=eid, entity_type=etype, url=p.get("fullurl") or WIKI_BASE + title.replace(" ", "_"),
                             fetched_at=fetched, updated_at=updated, revid=rev.get("revid"),
                             patch_version=infer_patch(updated, patches), patch_version_inferred=True,
                             categories=cats, related=related, license="CC BY-SA 3.0",
                             stub=body_words < 25))
    return docs


# MetaForge
def _strip_html(text: str) -> str:
    from bs4 import BeautifulSoup

    return BeautifulSoup(text or "", "html.parser").get_text(" ", strip=True)


def metaforge_documents(raw_dir: Path, patches: list[dict]) -> list[dict]:
    mf = raw_dir / "metaforge"
    if not mf.exists():
        return []
    fetched = _fetched_at(mf / "_meta.json")
    docs = []
    items = _read_json(mf / "items.json")["data"]
    for it in items:
        if it["item_type"] in COSMETIC_TYPES:
            continue
        name = it["name"]
        b = Builder(f"Item: {name}")
        b.fields([("Type", it.get("item_type")), ("Subcategory", it.get("subcategory")),
                  ("Rarity", it.get("rarity")), ("Sell value", it.get("value")),
                  ("Crafted at", it.get("workbench")), ("Loot area", it.get("loot_area")),
                  ("Ammo type", it.get("ammo_type")), ("Shield type", it.get("shield_type"))])
        b.para(it.get("description"))
        b.para(it.get("flavor_text"))
        stats = {k: v for k, v in (it.get("stat_block") or {}).items() if v not in (0, "", None)}
        if stats:
            b.heading("Stats")
            b.fields([(re.sub(r"(?<!^)(?=[A-Z])", " ", k).capitalize(), v) for k, v in stats.items()])
        if it.get("article"):
            b.heading("Overview")
            b.para(_strip_html(it["article"]))
        updated = parse_date(it.get("updated_at"))
        docs.append(_doc(f"metaforge:item:{it['id']}", "metaforge", "json", "json-template", name, b.text(), b.blocks,
                         entity_id=entity_id("item", name), entity_type="item",
                         url=f"{METAFORGE_URL}/database/item/{it['id']}", fetched_at=fetched, updated_at=updated,
                         patch_version=infer_patch(updated, patches), patch_version_inferred=True, related=[]))

    for q in _read_json(mf / "quests.json")["data"]:
        name = q["name"]
        b = Builder(f"Quest: {name}")
        tname = "Tian Wen" if q.get("trader_name") == "TianWen" else q.get("trader_name")
        b.fields([("Quest giver (trader)", tname), ("XP", q.get("xp") or None)])
        b.items("Objectives", q.get("objectives") or [])
        req = [f"{e.get('quantity', 1)}x {(e.get('item') or {}).get('name', e.get('item_id'))}"
               for e in q.get("required_items") or []]
        rew = [f"{e.get('quantity', 1)}x {(e.get('item') or {}).get('name', e.get('item_id'))}"
               for e in q.get("rewards") or []]
        b.items("Required items (to deliver)", req)
        b.items("Rewards", rew)
        b.items("Items granted at start", [f"{e.get('quantity', 1)}x {(e.get('item') or {}).get('name', e.get('item_id'))}"
                                           for e in q.get("granted_items") or []])
        related = {entity_id("item", (e.get("item") or {}).get("name", "")) for e in
                   (q.get("required_items") or []) + (q.get("rewards") or [])}
        related.add(entity_id("trader", tname or ""))
        updated = parse_date(q.get("updated_at"))
        docs.append(_doc(f"metaforge:quest:{q['id']}", "metaforge", "json", "json-template", name, b.text(), b.blocks,
                         entity_id=entity_id("quest", name), entity_type="quest",
                         url=METAFORGE_URL + (q.get("guide_url") or "").replace("/arc-raiders", "", 1),
                         fetched_at=fetched, updated_at=updated,
                         patch_version=infer_patch(updated, patches), patch_version_inferred=True,
                         related=sorted(related - {"item:", "trader:"})))

    for a in _read_json(mf / "arcs.json")["data"]:
        if "placeholder" in (a.get("description") or "").lower():
            continue
        name = a["name"].replace("ARC ", "") if a["name"].startswith("ARC ") else a["name"]
        b = Builder(f"ARC enemy: {name}")
        b.para(a.get("description"))
        updated = parse_date(a.get("updated_at"))
        docs.append(_doc(f"metaforge:arc:{a['id']}", "metaforge", "json", "json-template", name, b.text(), b.blocks,
                         entity_id=entity_id("arc", name), entity_type="arc",
                         url=f"{METAFORGE_URL}/arcs/{a['id']}", fetched_at=fetched, updated_at=updated,
                         patch_version=infer_patch(updated, patches), patch_version_inferred=True, related=[]))

    traders = _read_json(mf / "traders.json")["data"]
    for trader, stock in traders.items():
        tname = "Tian Wen" if trader == "TianWen" else trader
        b = Builder(f"Trader: {tname}")
        b.items("Sells (MetaForge shop data)", [f"{s['name']} ({s.get('rarity') or '-'}, {s.get('item_type')}) — "
                                               f"price {s.get('trader_price')} coins" for s in stock])
        docs.append(_doc(f"metaforge:trader:{slugify(tname)}", "metaforge", "json", "json-template", tname, b.text(),
                         b.blocks, entity_id=entity_id("trader", tname), entity_type="trader",
                         url=f"{METAFORGE_URL}/traders", fetched_at=fetched, updated_at=parse_date(fetched),
                         patch_version=None, related=sorted({entity_id("item", s["name"]) for s in stock})))
    return docs


# патчноуты (HTML)
def container_by_headings(soup):
    # первая версия: общий предок всех h2/h3. Ломается на хотфиксах без заголовков —
    # там единственный h2 это «More articles», и текст статьи теряется
    heads = soup.find_all(["h2", "h3"])
    container = heads[0].parent if heads else soup.body
    while container is not None and container.parent is not None and \
            len(container.find_all(["h2", "h3"])) < len(heads):
        container = container.parent
    return container


def _content_len(el) -> int:
    return sum(len(x.get_text(" ", strip=True)) for x in el.find_all(["p", "li"]))


def find_article_container(soup, share: float = 0.9):
    # исправленная версия: убираем блок «More articles» и спускаемся от <body>, пока один потомок
    # содержит не меньше share всего текста абзацев и списков
    for h in soup.find_all(["h2", "h3"]):
        if h.get_text(strip=True).lower().startswith("more articles"):
            (h.parent or h).decompose()
    node = soup.body or soup
    total = _content_len(node)
    while True:
        children = [c for c in node.find_all(recursive=False) if getattr(c, "name", None)]
        best = max(children, key=_content_len, default=None)
        if best is None or _content_len(best) < share * total:
            return node
        node = best


def parse_patch_html(html: str) -> tuple[str, list[dict], dict]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
        tag.decompose()
    title_m = soup.find("meta", property="og:title")
    title = (title_m["content"].split("|")[0].strip() if title_m else soup.title.get_text()).strip()
    pub = soup.find("meta", property="article:published_time")
    meta = {"published": pub["content"] if pub else None}

    container = find_article_container(soup)

    b = Builder(title)
    seen = set()
    for el in container.find_all(["h2", "h3", "h4", "p", "li", "table"]):
        if el.name in ("p", "li") and el.find_parent("table"):
            continue
        if el.name == "p" and el.find_parent("li"):
            continue
        txt = el.get_text(" ", strip=True)
        if not txt or (el.name != "table" and txt in seen):
            continue
        seen.add(txt)
        if el.name in ("h2", "h3", "h4"):
            b.heading(txt, int(el.name[1]))
        elif el.name == "li":
            b.items(None, [txt])
        elif el.name == "table":
            b.table([[c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])] for tr in el.find_all("tr")])
        else:
            b.para(txt)
    # одиночные пункты списков уже попали в lines
    return b.text(), b.blocks, meta


def patch_documents(raw_dir: Path, patches: list[dict]) -> list[dict]:
    pdir = raw_dir / "patchnotes"
    fetched = _fetched_at(pdir / "_meta.json")
    docs = []
    for p in patches:
        html = (pdir / f"{p['slug']}.html").read_text(encoding="utf-8")
        text, blocks, _ = parse_patch_html(html)
        version = p["version"] or p["slug"]
        docs.append(_doc(f"patch:{p['slug']}", "arcraiders.com", "html", "beautifulsoup", p["title"], text, blocks,
                         entity_id=f"patch:{version}", entity_type="patch", url=p["url"], fetched_at=fetched,
                         updated_at=p["date"], published_at=p["date"], patch_version=p["version"],
                         patch_version_inferred=False, related=[]))
    return docs


# все источники вместе
def build_documents(raw_dir: Path) -> list[dict]:
    raw_dir = Path(raw_dir)
    patches = load_patches(raw_dir)
    community = community_documents(raw_dir, patches)
    metaforge = metaforge_documents(raw_dir, patches)
    known = _known_entities(community + metaforge)
    wiki = wiki_documents(raw_dir, patches, known)
    patch = patch_documents(raw_dir, patches)
    docs = community + metaforge + wiki + patch
    _link_patch_mentions(docs, patch)
    return docs


def _link_patch_mentions(docs: list[dict], patch_docs: list[dict]) -> None:
    # патчноуты упоминают сущности по названию: связи патч <-> сущность в обе стороны
    names = {}
    for d in docs:
        if d["metadata"]["entity_type"] in {"item", "arc", "quest", "map", "trader"} and len(d["title"]) > 3:
            names.setdefault(d["title"], d["metadata"]["entity_id"])
    by_entity = {}
    for d in docs:
        by_entity.setdefault(d["metadata"]["entity_id"], []).append(d)
    for p in patch_docs:
        mentioned = {eid for name, eid in names.items() if re.search(r"\b" + re.escape(name) + r"\b", p["text"])}
        p["metadata"]["related"] = sorted(mentioned)
        for eid in mentioned:
            for d in by_entity.get(eid, []):
                d["metadata"].setdefault("mentioned_in_patches", []).append(p["metadata"]["entity_id"])


# наивная читалка как в занятии 2
def naive_documents(raw_dir: Path) -> list[dict]:
    # то, что получила бы читалка v0: без разбора и метаданных; doc_id те же, что у build_documents
    from bs4 import BeautifulSoup

    raw_dir = Path(raw_dir)
    docs = []
    root = raw_dir / "arcraiders-data"

    def flat(rec: dict) -> str:
        return "\n".join(f"{k}: {v}" for k, v in rec.items())

    for kind, folder in (("item", "items"), ("quest", "quests"), ("workbench", "hideout")):
        for p in sorted((root / folder).glob("*.json")):
            rec = _read_json(p)
            docs.append({"doc_id": f"community:{kind}:{rec['id']}", "title": en(rec.get("name")), "text": flat(rec)})
    for rec in _read_json(root / "bots.json"):
        docs.append({"doc_id": f"community:arc:{rec['id']}", "title": rec["name"], "text": flat(rec)})
    for rec in _read_json(root / "maps.json"):
        docs.append({"doc_id": f"community:map:{rec['id']}", "title": en(rec["name"]), "text": flat(rec)})
    mf = raw_dir / "metaforge"
    for kind in ("items", "quests", "arcs"):
        for rec in _read_json(mf / f"{kind}.json")["data"]:
            if kind == "items" and rec["item_type"] in COSMETIC_TYPES:
                continue
            docs.append({"doc_id": f"metaforge:{kind[:-1]}:{rec['id']}", "title": rec["name"], "text": flat(rec)})
    for trader, stock in _read_json(mf / "traders.json")["data"].items():
        tname = "Tian Wen" if trader == "TianWen" else trader
        docs.append({"doc_id": f"metaforge:trader:{slugify(tname)}", "title": tname,
                     "text": json.dumps(stock, ensure_ascii=False)})
    for f in sorted((raw_dir / "wiki").glob("batch_*.json")):
        for p in _read_json(f)["query"]["pages"]:
            if p.get("revisions"):
                docs.append({"doc_id": f"wiki:{p['title']}", "title": p["title"],
                             "text": p["revisions"][0]["slots"]["main"]["content"]})
    for p in sorted((raw_dir / "patchnotes").glob("*.html")):
        text = BeautifulSoup(p.read_text(encoding="utf-8"), "html.parser").get_text(" ", strip=True)
        docs.append({"doc_id": f"patch:{p.stem}", "title": p.stem, "text": text})
    for d in docs:
        d["source"] = d["doc_id"].split(":")[0]
        d["metadata"] = {}
    return docs
