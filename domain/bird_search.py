"""鸟名查签的内存索引、跨语解析与同名裁决（纯领域逻辑，便于压测）。

索引只装载十六鸟相关的 32 条核准题签与 2 条同名线索；2014 条馆藏杂题签
留在表中由索引支撑全库规模，绝不参与鸟名候选，保证 32 次查询都在毫秒内。
"""
from unicodedata import normalize
import json
import re

from runtime.records import terms  # 复用既有 NFKD/词元折叠（英文重音等）

LOCALES = ("zh", "en")
_CJK = re.compile(r"[一-鿿]")
_PUNCT = re.compile(r"[^\w一-鿿]+", re.UNICODE)


def canon(text, locale=None):
    """统一大小写、空白与连字符，得到可比较的查询键。"""
    if not isinstance(text, str):
        return ""
    value = normalize("NFC", text).casefold().strip()
    if locale == "zh" or (locale is None and _CJK.search(value)):
        return re.sub(r"\s+", "", value)
    value = re.sub(r"[\s\-_]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def compact(text):
    return re.sub(r"\s+", "", canon(text))


def detect_locale(query, hint=None):
    if hint in ("zh", "zh-CN", "zh-Hans", "chinese", "中文", "汉语"):
        return "zh"
    if hint in ("en", "en-US", "en-GB", "english", "英文"):
        return "en"
    if hint in LOCALES:
        return hint
    return "zh" if _CJK.search(query or "") else "en"


def has_content(query):
    return bool(_PUNCT.sub("", normalize("NFC", query or "")))


def granularity_of(target_kind):
    if target_kind == "set":
        return "set", "series", "whole_set", "只能查到整套套票"
    return "stamp", "issue", "single_stamp", "能查到具体单枚邮票"


def clue_view(label, index):
    """把一条题签整理成签条上的“一条有出处的线索”，层别如实标注。"""
    gran, scope, level, layer = granularity_of(label["target_kind"])
    view = {
        "label_code": label["code"],
        "code": label["code"],
        "locale": label["locale"],
        "phrase": label["phrase"],
        "text": label["phrase"],
        "kind": label["kind"],
        "target_kind": label["target_kind"],
        "scope": scope,
        "granularity": gran,
        "level": level,
        "match_level": gran,
        "layer": level,
        "layer_description": layer,
        "target_code": label["target_code"],
        "stamp_code": label["target_code"] if label["target_kind"] == "stamp" else None,
        "set_code": label["target_code"] if label["target_kind"] == "set" else None,
        "source_kind": label["source_kind"],
        "provenance": label["source_kind"],
        "source": label["source"],
        "source_text": label["source"],
        "source_tier": label["source_tier"],
        "certainty": round(label["certainty"], 4),
        "approved": int(label["approved"]),
        "status": label["status"],
    }
    if label["target_kind"] == "set":
        set_row = index.sets.get(label["target_code"])
        if set_row:
            view["set_title"] = set_row["title_zh"]
            view["member_count"] = set_row["member_count"]
            view["member_codes"] = json.loads(set_row["member_codes"])
    if label["bird_code"]:
        stamp = index.stamps.get(label["bird_code"])
        if stamp:
            view["bird_code"] = label["bird_code"]
            view["bird_name_zh"] = stamp["title_zh"]
            view["bird_name_en"] = stamp["title_en"]
    return view


class BirdIndex:
    def __init__(self, conn):
        self.stamps = {r["code"]: dict(r) for r in conn.execute(
            "SELECT code,title_zh,title_en,revision,withdrawn FROM bird_stamps")}
        self.sets = {r["code"]: dict(r) for r in conn.execute(
            "SELECT code,title_zh,member_count,member_codes,source,revision,withdrawn FROM bird_sets")}
        self.names = [dict(r) for r in conn.execute(
            "SELECT code,bird_code,locale,name,short_key,label_code,revision,status,superseded_by "
            "FROM bird_names ORDER BY code")]
        self.labels = [dict(r) for r in conn.execute(
            "SELECT code,revision,withdrawn,locale,phrase,kind,bird_code,name_code,short_key,"
            "target_kind,target_code,source_kind,source,source_tier,certainty,approved,status "
            "FROM bird_labels WHERE kind IN ('core','clue') ORDER BY code")]
        self.translations = [dict(r) for r in conn.execute(
            "SELECT code,revision,withdrawn,bird_code,zh_label,en_label,zh_name_code,en_name_code,"
            "basis_name_code,basis_revision,witness,decision,status,invalidated_reason "
            "FROM bird_translations ORDER BY code")]
        self.labels_by_code = {row["code"]: row for row in self.labels}
        self.names_by_key = {}
        for row in self.names:
            self.names_by_key.setdefault((row["locale"], canon(row["name"], row["locale"])), []).append(row)
        self.names_by_short = {}
        for row in self.names:
            self.names_by_short.setdefault(row["short_key"], []).append(row)
        self.phrase_index = {}
        for row in self.labels:
            self.phrase_index.setdefault((row["locale"], canon(row["phrase"], row["locale"])), []).append(row)
        self.clues_by_short = {}
        for row in self.labels:
            if row["kind"] == "clue":
                self.clues_by_short.setdefault(row["short_key"], []).append(row)
        self.translation_by_bird = {}
        for row in self.translations:
            self.translation_by_bird.setdefault(row["bird_code"], []).append(row)
        self.names_by_code = {row["code"]: row for row in self.names}

    def name_by_code(self, code):
        return self.names_by_code.get(code)

    def translation_for(self, bird_code):
        rows = [t for t in self.translation_by_bird.get(bird_code, []) if not t["withdrawn"]]
        return sorted(rows, key=lambda t: t["code"])[0] if rows else None

    def counterpart(self, label, translation):
        if translation is None:
            return None
        other_code = translation["en_label"] if label["locale"] == "zh" else translation["zh_label"]
        other = self.labels_by_code.get(other_code)
        if other is None:
            return None
        valid = translation["status"] == "approved" and not translation["withdrawn"]
        return {
            "code": other["code"],
            "label_code": other["code"],
            "locale": other["locale"],
            "phrase": other["phrase"],
            "text": other["phrase"],
            "kind": other["kind"],
            "target_kind": other["target_kind"],
            "target_code": other["target_code"],
            "stamp_code": other["target_code"] if other["target_kind"] == "stamp" else None,
            "source_kind": other["source_kind"],
            "source": other["source"],
            "certainty": round(other["certainty"], 4),
            "approved": int(other["approved"]),
            "translation_code": translation["code"],
            "translation_status": translation["status"],
            "approval_status": translation["status"],
            "invalidated": 0 if valid else 1,
            "valid": bool(valid),
            "status": "approved" if valid else "invalidated",
            "invalidated_reason": translation["invalidated_reason"],
        }

    def adjudicate(self, clue_rows):
        active = [r for r in clue_rows if r["status"] == "active" and not r["withdrawn"]]
        ranked = sorted(active, key=lambda r: (-r["source_tier"], -r["certainty"], r["code"]))
        views = [clue_view(r, self) for r in ranked]
        winner = views[0] if views else None
        return winner, views, "source_authority_then_certainty"


def _resolved_decision(index, query, locale, name_row, core_label, match):
    translation = index.translation_for(core_label["bird_code"])
    slip_clue = clue_view(core_label, index)
    counterpart = index.counterpart(core_label, translation)
    stamp = index.stamps.get(core_label["bird_code"])
    return {
        "status": "resolved",
        "match": match,
        "query": query,
        "locale": locale,
        "bird_code": core_label["bird_code"],
        "bird_name_zh": stamp["title_zh"] if stamp else None,
        "bird_name_en": stamp["title_en"] if stamp else None,
        "stamp_code": core_label["target_code"],
        "scope": "issue",
        "granularity": "stamp",
        "level": "single_stamp",
        "clue": slip_clue,
        "matched_label": clue_view(core_label, index),
        "counterpart": counterpart,
        "translation": dict(translation) if translation else None,
        "name_row": dict(name_row) if name_row else None,
        "homonym": False,
        "adjudication": None,
    }


def resolve(conn_or_index, query, locale_hint=None):
    """返回一次鸟名查询的裁决结果；conn_or_index 可为连接或已建索引。"""
    index = conn_or_index if isinstance(conn_or_index, BirdIndex) else BirdIndex(conn_or_index)
    raw = query if isinstance(query, str) else ""
    locale = detect_locale(raw, locale_hint)
    if not has_content(raw):
        return {"status": "dirty_label", "query": raw, "locale": locale,
                "clue": None, "counterpart": None, "candidates": []}
    key = canon(raw, locale)

    # 1) 来信鸟名（短名）精确命中登记的鸟名。
    name_matches = index.names_by_key.get((locale, key)) or []
    if not name_matches:
        other = "en" if locale == "zh" else "zh"
        name_matches = index.names_by_key.get((other, canon(raw, other))) or []
        if name_matches:
            locale = other
    if name_matches:
        # 改名后旧名与新名可能各有一条记录；取该 short_key 下的当前名优先，
        # 但候选同名线索按 short_key 聚合（燕子冲突与改名无关）。
        name_row = sorted(name_matches, key=lambda r: (r["status"] != "current", r["code"]))[0]
        clues = index.clues_by_short.get(name_row["short_key"], [])
        if clues:
            winner, ranked, policy = index.adjudicate(clues)
            return {
                "status": "adjudicated", "match": "bird_name_homonym",
                "query": raw, "locale": locale,
                "bird_code": winner.get("bird_code") if winner else name_row["bird_code"],
                "bird_name_zh": winner.get("bird_name_zh") if winner else None,
                "bird_name_en": winner.get("bird_name_en") if winner else None,
                "stamp_code": winner["stamp_code"] if winner else None,
                "scope": winner["scope"] if winner else None,
                "granularity": winner["granularity"] if winner else None,
                "level": winner["level"] if winner else None,
                "clue": winner, "matched_label": winner,
                "counterpart": None, "translation": None,
                "name_row": dict(name_row), "homonym": True,
                "adjudication": {
                    "policy": policy,
                    "candidate_count": len(ranked),
                    "candidates": [{"label_code": c["label_code"], "source_kind": c["source_kind"],
                                   "source": c["source"], "certainty": c["certainty"],
                                   "scope": c["scope"], "granularity": c["granularity"],
                                   "target_code": c["target_code"]} for c in ranked],
                    "selected_label": winner["label_code"] if winner else None,
                    "reason": "同名线索只放回一条；按出处权威层级与把握度裁决，"
                              "中选线索保持其原有可达层别，套票不得写成单枚",
                },
                "candidates": ranked,
            }
        core = index.labels_by_code.get(name_row["label_code"])
        if core is not None:
            return _resolved_decision(index, raw, locale, name_row, core, "bird_name")

    # 2) 照抄整条题签精确命中（如“枝头燕子”）。
    phrase_matches = index.phrase_index.get((locale, key)) or []
    if not phrase_matches:
        other = "en" if locale == "zh" else "zh"
        phrase_matches = index.phrase_index.get((other, canon(raw, other))) or []
        if phrase_matches:
            locale = other
    core_matches = [r for r in phrase_matches if r["kind"] == "core" and r["status"] == "active"]
    if core_matches:
        core = sorted(core_matches, key=lambda r: r["code"])[0]
        name_row = index.name_by_code(core["name_code"])
        return _resolved_decision(index, raw, locale, name_row, core, "full_phrase")
    clue_matches = [r for r in phrase_matches if r["kind"] == "clue" and r["status"] == "active"]
    if clue_matches:
        winner, ranked, policy = index.adjudicate(
            index.clues_by_short.get(clue_matches[0]["short_key"], clue_matches))
        return {
            "status": "adjudicated", "match": "full_phrase_clue", "query": raw, "locale": locale,
            "bird_code": winner.get("bird_code") if winner else None,
            "stamp_code": winner["stamp_code"] if winner else None,
            "scope": winner["scope"] if winner else None,
            "granularity": winner["granularity"] if winner else None,
            "level": winner["level"] if winner else None,
            "clue": winner, "matched_label": winner, "counterpart": None,
            "translation": None, "name_row": None, "homonym": True,
            "adjudication": {"policy": policy, "candidate_count": len(ranked),
                             "candidates": [c["label_code"] for c in ranked],
                             "selected_label": winner["label_code"] if winner else None,
                             "reason": "整条同名题签仍经裁决只放一条有出处线索"},
            "candidates": ranked,
        }

    # 3) 兜底：中文子串包含 / 英文词元覆盖，仅在鸟票题签范围内。
    return _fuzzy(index, raw, locale)


def _fuzzy(index, query, locale):
    qcompact = compact(query)
    qterms = terms(query)
    scored = []
    for row in index.labels:
        if row["status"] != "active" or row["kind"] == "filler":
            continue
        score = 0.0
        if locale == "zh" and qcompact and qcompact in compact(row["phrase"]):
            score += 1.0 + len(qcompact) / max(1, len(compact(row["phrase"])))
        elif locale == "en":
            shared = qterms & terms(row["phrase"])
            if shared:
                score += len(shared) / max(1, len(qterms))
        if score:
            scored.append((score, row))
    if not scored:
        return {"status": "unmatched", "match": None, "query": query, "locale": locale,
                "clue": None, "counterpart": None, "candidates": []}
    scored.sort(key=lambda item: (-item[0], item[1]["code"]))
    row = scored[0][1]
    if row["kind"] == "clue":
        winner, ranked, policy = index.adjudicate(index.clues_by_short.get(row["short_key"], [row]))
        return {"status": "adjudicated", "match": "fuzzy", "query": query, "locale": locale,
                "clue": winner, "stamp_code": winner["stamp_code"] if winner else None,
                "scope": winner["scope"] if winner else None,
                "granularity": winner["granularity"] if winner else None,
                "level": winner["level"] if winner else None,
                "counterpart": None, "homonym": True, "candidates": ranked,
                "adjudication": {"policy": policy, "selected_label": winner["label_code"]}}
    name_row = index.name_by_code(row["name_code"])
    return _resolved_decision(index, query, locale, name_row, row, "fuzzy")
