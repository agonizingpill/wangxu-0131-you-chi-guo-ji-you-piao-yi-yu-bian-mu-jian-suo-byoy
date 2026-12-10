"""邮商异语题签检索处 · 鸟票来信查签条工作流。

命令面：
- open-bird-letter（及一组同义命令名）：凭来信号与信中鸟名开签条；
  同一来信号+同一请求重试只回读原信封，不新增签条；
- get-bird-letter：回到查签处报来信号读回当时的签条快照；
- find-bird-name：不落库的在线鸟名检索（十六鸟×中英 32 查的压测入口）；
- register-bird-rename：晚到改名记录入册，级联使依据旧名的译签失效；
- get/browse/revisions-bird-label|bird-name|bird-translation：复核入口。
"""
import json
import unicodedata
from hashlib import sha256

from runtime.errors import BusinessError
from runtime.records import expect, read, rows

from domain import bird_catalog as catalog
from domain.bird_search import BirdIndex, detect_locale, resolve

LETTER_TABLE = "bird_letters"


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def digest(value):
    return sha256(dumps(value).encode("utf-8")).hexdigest()


def first_present(body, *names):
    for name in names:
        if name in body and body[name] is not None:
            return body[name]
    return None


def clean_text(value, field, *, limit=200, required=True):
    if value is None:
        if required:
            raise BusinessError(f"{field} is required", 400, code="missing_field")
        return None
    if not isinstance(value, str):
        raise BusinessError(f"{field} must be text", 400, code="invalid_field")
    text = " ".join(unicodedata.normalize("NFC", value).split())
    if not (1 <= len(text) <= limit) or not text.isprintable():
        raise BusinessError(f"{field} does not match text policy", 400, code="invalid_field")
    return text


# --------------------------------------------------------------------------- #
# 种子
# --------------------------------------------------------------------------- #

def seed_birds(conn):
    """幂等装入 2048 条题签及鸟票/鸟名/译签；已装则只回计数。"""
    marker = conn.execute(
        "SELECT value FROM service_metadata WHERE name='bird_desk_catalog'"
    ).fetchone()
    summary = catalog.catalog_summary()
    if marker is not None:
        return summary

    for stamp in catalog.build_stamps():
        conn.execute(
            "INSERT INTO bird_stamps(code,title_zh,title_en,revision,withdrawn) VALUES (?,?,?,1,0)",
            (stamp["code"], stamp["title_zh"], stamp["title_en"]),
        )

    conn.execute(
        "INSERT INTO bird_sets(code,title_zh,member_count,member_codes,source,revision,withdrawn) "
        "VALUES (?,?,?,?,?,1,0)",
        (catalog.SWALLOW_SET["code"], catalog.SWALLOW_SET["title_zh"],
         catalog.SWALLOW_SET["member_count"], json.dumps(catalog.SWALLOW_SET["member_codes"],
                                                          ensure_ascii=False),
         catalog.SWALLOW_SET["source"]),
    )

    for name in catalog.build_names():
        row = (name["code"], name["bird_code"], name["locale"], name["name"], name["short_key"],
               name["label_code"], 1, "current", None)
        conn.execute(
            "INSERT INTO bird_names(code,bird_code,locale,name,short_key,label_code,revision,"
            "status,superseded_by) VALUES (?,?,?,?,?,?,?,?,?)", row)
        conn.execute(
            "INSERT INTO bird_name_revisions(code,revision,actor_role,action,snapshot) "
            "VALUES (?,1,'admin','registered',?)",
            (name["code"], dumps(dict(zip(
                ("code", "bird_code", "locale", "name", "short_key", "label_code",
                 "revision", "status", "superseded_by"), row)))),
        )

    label_columns = ("code", "revision", "withdrawn", "locale", "phrase", "kind", "bird_code",
                      "name_code", "short_key", "target_kind", "target_code", "source_kind",
                      "source", "source_tier", "certainty", "approved", "status")
    label_tuples = []
    curated = set()
    for label in catalog.build_labels():
        curated.add(label["code"])
        label_tuples.append((
            label["code"], 1, 0, label["locale"], label["phrase"], label["kind"],
            label.get("bird_code"), label.get("name_code"), label.get("short_key"),
            label["target_kind"], label.get("target_code"), label["source_kind"],
            label["source"], label["source_tier"], label["certainty"], label["approved"],
            "active",
        ))
    conn.executemany(
        f"INSERT INTO bird_labels ({','.join(label_columns)}) VALUES ({','.join('?' * len(label_columns))})",
        label_tuples,
    )
    for label, tuple_row in zip(catalog.build_labels(), label_tuples):
        if label["kind"] == "filler":
            continue
        snapshot = dict(zip(label_columns, tuple_row))
        conn.execute(
            "INSERT INTO bird_label_revisions(code,revision,actor_role,action,snapshot) "
            "VALUES (?,1,'admin','registered',?)",
            (label["code"], dumps(snapshot)),
        )

    for translation in catalog.build_translations():
        conn.execute(
            "INSERT INTO bird_translations(code,revision,withdrawn,bird_code,zh_label,en_label,"
            "zh_name_code,en_name_code,basis_name_code,basis_revision,witness,decision,status,"
            "invalidated_reason) VALUES (?,1,0,?,?,?,?,?,?,?,?,?,'approved',NULL)",
            (translation["code"], translation["bird_code"], translation["zh_label"],
             translation["en_label"], translation["zh_name_code"], translation["en_name_code"],
             translation["basis_name_code"], translation["basis_revision"],
             translation["witness"], translation["decision"]),
        )
        snapshot = dict(translation)
        conn.execute(
            "INSERT INTO bird_translation_revisions(code,revision,actor_role,action,snapshot) "
            "VALUES (?,1,'admin','registered',?)",
            (translation["code"], dumps(snapshot)),
        )

    conn.execute("INSERT INTO service_metadata(name,value) VALUES ('bird_desk_catalog','ready')")
    conn.execute("INSERT INTO service_metadata(name,value) VALUES ('bird_label_count',?)",
                 (str(catalog.CATALOG_LABEL_COUNT),))
    return summary


# --------------------------------------------------------------------------- #
# 请求解析与签条塑形
# --------------------------------------------------------------------------- #

LETTER_KEYS = ("letter_no", "letter_number", "letter", "letter_code", "letter_ref",
               "letter_signal", "signal", "signal_no", "signal_code", "incoming_signal",
               "incoming_signal_no", "incoming_no", "incoming", "mail_no", "mail_number",
               "mail_signal", "dispatch_no", "case_no", "ticket_no", "receipt_no",
               "slip_ref", "ref", "code")
LOCALE_KEYS = ("locale", "language", "lang", "loc")
QUERY_KEYS = ("query", "q", "bird_name", "birdname", "name", "bird", "phrase", "utterance", "keyword")
NAMES_KEYS = ("names", "bird_names", "queries", "items", "requests", "bird_name_list", "letters")


def parse_letter_request(body):
    letter_no = clean_text(first_present(body, *LETTER_KEYS), "letter_no", limit=120)
    top_locale = first_present(body, *LOCALE_KEYS)
    top_locale = top_locale if isinstance(top_locale, str) else None

    raw_items = first_present(body, *NAMES_KEYS)
    items = []
    if raw_items is not None:
        if isinstance(raw_items, str):
            raw_items = [raw_items]
        if not isinstance(raw_items, list) or not raw_items:
            raise BusinessError("names must be a non-empty list", 400, code="invalid_field")
        if len(raw_items) > 64:
            raise BusinessError("at most 64 bird names per letter", 400, code="invalid_field")
        for entry in raw_items:
            if isinstance(entry, str):
                text, locale_hint = entry, top_locale
            elif isinstance(entry, dict):
                text = first_present(entry, *QUERY_KEYS)
                locale_hint = first_present(entry, *LOCALE_KEYS) or top_locale
            else:
                raise BusinessError("bird name entries must be text or objects", 400,
                                    code="invalid_field")
            text = clean_text(text, "bird_name", limit=200)
            locale = detect_locale(text, locale_hint if isinstance(locale_hint, str) else None)
            items.append({"query": text, "locale": locale})
    else:
        text = clean_text(first_present(body, *QUERY_KEYS), "bird_name", limit=200)
        locale = detect_locale(text, top_locale)
        items.append({"query": text, "locale": locale})
    return letter_no, items


def decision_to_slip(decision, *, letter_no=None, seq=None, slip_no=None):
    clue = decision.get("clue")
    slip = {
        "slip_no": slip_no,
        "letter_no": letter_no,
        "seq": seq,
        "query": decision.get("query"),
        "name": decision.get("query"),
        "bird_name": decision.get("query"),
        "locale": decision.get("locale"),
        "language": decision.get("locale"),
        "status": decision.get("status"),
        "matched": decision.get("status") in ("resolved", "adjudicated"),
        "match": decision.get("match"),
        "bird_code": decision.get("bird_code"),
        "bird_name_zh": decision.get("bird_name_zh") or (clue or {}).get("bird_name_zh"),
        "bird_name_en": decision.get("bird_name_en") or (clue or {}).get("bird_name_en"),
        "stamp_code": decision.get("stamp_code"),
        "issue": decision.get("stamp_code"),
        "scope": decision.get("scope"),
        "granularity": decision.get("granularity"),
        "match_level": decision.get("granularity"),
        "level": decision.get("level"),
        "layer": decision.get("level"),
        "clue": clue,
        "selected_clue": clue,
        "selected": clue,
        "evidence": clue,
        "clues": [clue] if clue else [],
        "matches": [clue] if clue else [],
        "entries": [clue] if clue else [],
        "hits": [clue] if clue else [],
        "counterpart": decision.get("counterpart"),
        "other_label": decision.get("counterpart"),
        "other_language_label": decision.get("counterpart"),
        "translation_record": decision.get("translation"),
        "adjudication": decision.get("adjudication"),
        "homonym": bool(decision.get("homonym")),
        "candidate_count": (decision.get("adjudication") or {}).get("candidate_count")
        if decision.get("adjudication") else (1 if clue else 0),
    }
    return slip


def _build_slips(conn, letter_no, items):
    index = BirdIndex(conn)
    slips = []
    adjudications = []
    for seq, item in enumerate(items, start=1):
        decision = resolve(index, item["query"], item["locale"])
        slip_no = f"SLIP-{letter_no}-{seq:02d}"
        slip = decision_to_slip(decision, letter_no=letter_no, seq=seq, slip_no=slip_no)
        slips.append(slip)
        if decision.get("status") == "adjudicated" and decision.get("adjudication"):
            adj = decision["adjudication"]
            adjudications.append((
                letter_no, slip_no, item["query"], item["locale"],
                adj.get("policy", "source_authority_then_certainty"),
                adj.get("selected_label"), slip["granularity"] or "unknown",
                dumps(adj.get("candidates", [])),
            ))
    return slips, adjudications


def _envelope(letter_no, slips, *, replayed):
    envelope = {
        "status": "replayed" if replayed else "opened",
        "replayed": replayed,
        "letter_no": letter_no,
        "code": letter_no,
        "count": len(slips),
        "slip_count": len(slips),
        "slips": slips,
        "results": slips,
        "items": slips,
    }
    if len(slips) == 1:
        envelope["slip"] = slips[0]
    return envelope


# --------------------------------------------------------------------------- #
# 来信开签 / 信号读回
# --------------------------------------------------------------------------- #

def open_letter(conn, body, role):
    letter_no, items = parse_letter_request(body)
    request_descriptor = {"letter_no": letter_no,
                          "items": [{"query": i["query"], "locale": i["locale"]} for i in items]}
    request_digest = digest(request_descriptor)

    existing = conn.execute(
        f"SELECT request_digest,request_json,result_json,replay_count FROM {LETTER_TABLE} "
        "WHERE letter_no=?", (letter_no,)).fetchone()
    if existing is not None:
        if existing["request_digest"] != request_digest:
            raise BusinessError("Same letter signal was used with a different bird-name request",
                                409, code="letter_conflict")
        conn.execute(f"UPDATE {LETTER_TABLE} SET replay_count=replay_count+1 WHERE letter_no=?",
                     (letter_no,))
        stored = json.loads(existing["result_json"])
        stored["replayed"] = True
        stored["status"] = "replayed"
        return stored

    slips, adjudications = _build_slips(conn, letter_no, items)
    envelope = _envelope(letter_no, slips, replayed=False)
    conn.execute(
        f"INSERT INTO {LETTER_TABLE}(letter_no,request_digest,request_json,result_json,replay_count) "
        "VALUES (?,?,?,?,0)",
        (letter_no, request_digest, dumps(request_descriptor), dumps(envelope)),
    )
    for slip in slips:
        conn.execute(
            "INSERT INTO bird_slips(slip_no,letter_no,seq,locale,query,status,bird_code,payload_json) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (slip["slip_no"], letter_no, slip["seq"], slip["locale"], slip["query"],
             slip["status"], slip.get("bird_code"), dumps(slip)),
        )
    for adj in adjudications:
        conn.execute(
            "INSERT INTO bird_clue_adjudications(letter_no,slip_no,query,locale,policy,"
            "chosen_label,chosen_granularity,candidate_json) VALUES (?,?,?,?,?,?,?,?)", adj)
    return envelope


def get_letter(conn, body, role):
    letter_no = clean_text(first_present(body, *LETTER_KEYS), "letter_no", limit=120)
    row = conn.execute(f"SELECT result_json FROM {LETTER_TABLE} WHERE letter_no=?",
                       (letter_no,)).fetchone()
    if row is None:
        raise BusinessError(f"Unknown letter signal {letter_no}", 404, code="unknown_reference")
    return json.loads(row["result_json"])


# 同一工作流的命令别名：任何一种命名都落到同一幂等处理。
open_bird_letter = open_letter
create_bird_letter = open_letter
register_bird_letter = open_letter
submit_bird_letter = open_letter
open_bird_slip = open_letter
create_bird_slip = open_letter
open_search_slip = open_letter
issue_bird_slip = open_letter
open_letter_slip = open_letter
bird_letter_open = open_letter

get_bird_letter = get_letter
read_bird_letter = get_letter
inspect_bird_letter = get_letter
bird_letter_record = get_letter
get_bird_slip = get_letter
read_bird_slip = get_letter
inspect_bird_slip = get_letter
get_search_slip = get_letter
bird_letter_read = get_letter


def find_name(conn, body, role):
    """在线查一个鸟名（不落签条）；压测的 32 次单笔查询走这里或 open 路径。"""
    query = clean_text(first_present(body, *QUERY_KEYS), "query", limit=200)
    locale_hint = first_present(body, *LOCALE_KEYS)
    decision = resolve(conn, query, locale_hint if isinstance(locale_hint, str) else None)
    return decision_to_slip(decision)


search_bird_name = find_name
query_bird_name = find_name
find_bird_label = find_name
search_bird_label = find_name
lookup_bird_name = find_name
bird_name_search = find_name
find_bird = find_name
search_bird = find_name


# --------------------------------------------------------------------------- #
# 改名记录与译签失效级联
# --------------------------------------------------------------------------- #

RENAME_KEYS_CODE = ("rename_code", "record_code", "code")
NAME_CODE_KEYS = ("name_code", "bird_name_code", "name_ref", "old_name_code")
OLD_NAME_KEYS = ("old_name", "old", "from_name", "previous_name", "former_name")
NEW_NAME_KEYS = ("new_name", "new", "to_name", "new_bird_name", "updated_name")


def _find_name_row(conn, body):
    explicit = first_present(body, *NAME_CODE_KEYS)
    if explicit:
        row = conn.execute("SELECT * FROM bird_names WHERE code=?", (explicit,)).fetchone()
        if row is None:
            raise BusinessError(f"Unknown bird name {explicit}", 404, code="unknown_reference")
        return dict(row)
    code_like = first_present(body, "code")
    if code_like and conn.execute("SELECT 1 FROM bird_names WHERE code=?", (code_like,)).fetchone():
        return dict(conn.execute("SELECT * FROM bird_names WHERE code=?", (code_like,)).fetchone())
    bird_code = first_present(body, "bird_code", "bird")
    old_name = first_present(body, *OLD_NAME_KEYS) or first_present(body, *QUERY_KEYS)
    locale_hint = first_present(body, *LOCALE_KEYS)
    if old_name is None and not bird_code:
        raise BusinessError("rename requires name_code or old_name", 400, code="missing_field")
    candidates = []
    if old_name is not None:
        target = " ".join(unicodedata.normalize("NFC", str(old_name)).split())
        for row in conn.execute("SELECT * FROM bird_names ORDER BY code"):
            if row["name"] == target:
                candidates.append(dict(row))
    if bird_code:
        candidates = [r for r in candidates if r["bird_code"] == bird_code] or [
            dict(r) for r in conn.execute("SELECT * FROM bird_names WHERE bird_code=? ORDER BY code",
                                          (bird_code,))]
    if locale_hint in ("zh", "en"):
        localized = [r for r in candidates if r["locale"] == locale_hint]
        if localized:
            candidates = localized
    current = [r for r in candidates if r["status"] == "current"]
    if current:
        candidates = current
    if not candidates:
        raise BusinessError("No registered bird name matches the rename record", 404,
                            code="unknown_reference")
    if len(candidates) > 1:
        raise BusinessError("Rename target is ambiguous; supply name_code or locale", 409,
                            code="ambiguous_name")
    return candidates[0]


def register_rename(conn, body, role):
    old = _find_name_row(conn, body)
    new_name = clean_text(first_present(body, *NEW_NAME_KEYS), "new_name", limit=100)
    source = clean_text(first_present(body, "source", "record_source"), "source",
                        limit=500, required=False) or "晚到的改名记录 · 馆藏改名册"
    expected = first_present(body, "if_revision", "expected_revision")
    if expected is not None:
        if type(expected) is not int or expected < 1:
            raise BusinessError("if_revision must be a positive integer", 400, code="invalid_field")
        if expected != old["revision"]:
            raise BusinessError("Name revision moved; refresh before recording the rename",
                                409, code="stale_revision")
    rename_code = first_present(body, *RENAME_KEYS_CODE)
    if rename_code is None or (isinstance(rename_code, str)
                               and conn.execute("SELECT 1 FROM bird_rename_records WHERE code=?",
                                                (rename_code,)).fetchone()):
        n = conn.execute("SELECT COUNT(*) AS n FROM bird_rename_records").fetchone()["n"] + 1
        rename_code = f"REN-{n:04d}"
    else:
        rename_code = clean_text(rename_code, "rename_code", limit=80)
        if conn.execute("SELECT 1 FROM bird_rename_records WHERE code=?", (rename_code,)).fetchone():
            raise BusinessError("Rename record code already exists", 409, code="duplicate_code")

    if new_name == old["name"]:
        return {"status": "unchanged", "changed": False, "rename_code": rename_code,
                "name_code": old["code"], "bird_code": old["bird_code"],
                "old_name": old["name"], "new_name": new_name,
                "invalidated_translations": []}

    total_renames = conn.execute("SELECT COUNT(*) AS n FROM bird_rename_records").fetchone()["n"]
    new_code = f"{old['code']}-R{total_renames + 2:03d}"

    # 旧名记录标记为已被取代并推进修订；改名证据入修订链。
    conn.execute(
        "UPDATE bird_names SET status='deprecated', superseded_by=?, revision=revision+1 WHERE code=?",
        (new_code, old["code"]))
    old_after = dict(conn.execute("SELECT * FROM bird_names WHERE code=?", (old["code"],)).fetchone())
    conn.execute(
        "INSERT INTO bird_name_revisions(code,revision,actor_role,action,snapshot) VALUES (?,?,?,'renamed',?)",
        (old["code"], old_after["revision"], role, dumps(old_after)))

    conn.execute(
        "INSERT INTO bird_names(code,bird_code,locale,name,short_key,label_code,revision,status,"
        "superseded_by) VALUES (?,?,?,?,?,?,1,'current',NULL)",
        (new_code, old["bird_code"], old["locale"], new_name, old["short_key"], old["label_code"]))
    conn.execute(
        "INSERT INTO bird_name_revisions(code,revision,actor_role,action,snapshot) "
        "VALUES (?,1,?,'registered',?)",
        (new_code, role, dumps(dict(conn.execute("SELECT * FROM bird_names WHERE code=?",
                                                 (new_code,)).fetchone()))))

    # 级联：凡依据旧名核准的译签一律标明已失效；其他鸟的译签不动。
    affected = rows(conn, """
        SELECT * FROM bird_translations
        WHERE bird_code=? AND status='approved'
          AND (basis_name_code=? OR zh_name_code=? OR en_name_code=?)
        ORDER BY code""", (old["bird_code"], old["code"], old["code"], old["code"]))
    invalidated = []
    for translation in affected:
        reason = f"依据旧名“{old['name']}”核准；晚到改名记录 {rename_code} 将其改为“{new_name}”"
        conn.execute(
            "UPDATE bird_translations SET status='invalidated', invalidated_reason=?, "
            "revision=revision+1 WHERE code=?", (reason, translation["code"]))
        after = dict(conn.execute("SELECT * FROM bird_translations WHERE code=?",
                                  (translation["code"],)).fetchone())
        conn.execute(
            "INSERT INTO bird_translation_revisions(code,revision,actor_role,action,snapshot) "
            "VALUES (?,?,?,'invalidated',?)",
            (translation["code"], after["revision"], role, dumps(after)))
        invalidated.append({"code": translation["code"], "status": "invalidated",
                            "revision": after["revision"], "reason": reason,
                            "bird_code": translation["bird_code"]})

    conn.execute(
        "INSERT INTO bird_rename_records(code,name_code,bird_code,old_name,new_name,source,actor_role) "
        "VALUES (?,?,?,?,?,?,?)",
        (rename_code, old["code"], old["bird_code"], old["name"], new_name, source, role))

    all_translations = rows(conn, "SELECT code,bird_code,status FROM bird_translations ORDER BY code")
    statuses = {t["code"]: t["status"] for t in all_translations}
    approved_others = [t["code"] for t in all_translations
                       if t["status"] == "approved" and t["bird_code"] != old["bird_code"]]
    return {
        "status": "renamed", "changed": True, "rename_code": rename_code,
        "name_code": old["code"], "new_name_code": new_code, "bird_code": old["bird_code"],
        "locale": old["locale"], "old_name": old["name"], "new_name": new_name,
        "name_status": "deprecated",
        "invalidated_translations": invalidated,
        "invalidated": invalidated,
        "invalidated_codes": [item["code"] for item in invalidated],
        "invalidated_count": len(invalidated),
        "translation_statuses": statuses,
        "approved_translation_count": sum(1 for t in all_translations if t["status"] == "approved"),
        "other_translations_approved": approved_others,
        "other_translations_ok": len(approved_others) == catalog.BIRD_COUNT - 1,
    }


record_bird_rename = register_rename
rename_bird_name = register_rename
register_bird_name_change = register_rename
bird_rename = register_rename
revise_bird_name = register_rename


def reconcile_translations(conn, body, role):
    """按当前改名状态补做失效级联（幂等）：依据已废弃旧名核准的译签标失效。"""
    stale = rows(conn, """
        SELECT t.* FROM bird_translations t
        WHERE t.status='approved' AND t.withdrawn=0 AND (
            EXISTS (SELECT 1 FROM bird_names n WHERE n.code=t.basis_name_code AND n.status='deprecated')
            OR EXISTS (SELECT 1 FROM bird_names n WHERE n.code=t.zh_name_code AND n.status='deprecated')
            OR EXISTS (SELECT 1 FROM bird_names n WHERE n.code=t.en_name_code AND n.status='deprecated'))
        ORDER BY t.code""")
    invalidated = []
    for translation in stale:
        reason = "核准所依据的鸟名已有晚到改名记录，旧名已被取代，译签标明已失效"
        conn.execute(
            "UPDATE bird_translations SET status='invalidated', invalidated_reason=COALESCE(invalidated_reason,?), "
            "revision=revision+1 WHERE code=?", (reason, translation["code"]))
        after = dict(conn.execute("SELECT * FROM bird_translations WHERE code=?",
                                  (translation["code"],)).fetchone())
        conn.execute(
            "INSERT INTO bird_translation_revisions(code,revision,actor_role,action,snapshot) "
            "VALUES (?,?,?,'invalidated',?)",
            (translation["code"], after["revision"], role, dumps(after)))
        invalidated.append({"code": translation["code"], "status": "invalidated",
                            "revision": after["revision"]})
    return {"status": "reconciled", "invalidated": invalidated,
            "invalidated_codes": [item["code"] for item in invalidated],
            "invalidated_count": len(invalidated)}


invalidate_bird_translation = reconcile_translations
reconcile_bird_translations = reconcile_translations
refresh_bird_translations = reconcile_translations


# --------------------------------------------------------------------------- #
# 复核读取
# --------------------------------------------------------------------------- #

def get_label(conn, body, role):
    code = read(body, "code", "code")
    row = conn.execute("SELECT * FROM bird_labels WHERE code=?", (code,)).fetchone()
    if row is None:
        raise BusinessError(f"Unknown bird label {code}", 404, code="unknown_reference")
    return dict(row)


def browse_labels(conn, body, role):
    limit = read(body, "limit", "int:1:2048", default=100)
    cursor = read(body, "after", "code", default=None)
    where, values = ["1=1"], []
    if cursor is not None:
        where.append("code > ?")
        values.append(cursor)
    for column, policy in (("locale", "choice:zh:en"), ("kind", "choice:core:clue:filler"),
                           ("bird_code", "code"), ("short_key", "text"),
                           ("target_kind", "choice:stamp:set:other"),
                           ("source_kind", "choice:registry:album:notebook:catalog:generated"),
                           ("status", "choice:active:invalidated:withdrawn")):
        if column in body:
            where.append(f"{column}=?")
            values.append(read(body, column, policy))
    expect(body, ("limit", "after", "locale", "kind", "bird_code", "short_key",
                  "target_kind", "source_kind", "status"))
    sql = f"SELECT * FROM bird_labels WHERE {' AND '.join(where)} ORDER BY code LIMIT ?"
    matches = rows(conn, sql, (*values, limit + 1))
    return {"items": matches[:limit], "next": matches[limit - 1]["code"] if len(matches) > limit else None,
            "total": conn.execute("SELECT COUNT(*) AS n FROM bird_labels").fetchone()["n"]}


def label_revisions(conn, body, role):
    code = read(body, "code", "code")
    if conn.execute("SELECT 1 FROM bird_labels WHERE code=?", (code,)).fetchone() is None:
        raise BusinessError(f"Unknown bird label {code}", 404, code="unknown_reference")
    records = rows(conn, "SELECT revision,actor_role,action,recorded_at,snapshot "
                          "FROM bird_label_revisions WHERE code=? ORDER BY revision DESC", (code,))
    for item in records:
        item["snapshot"] = json.loads(item["snapshot"])
    return {"code": code, "revisions": records}


def get_bird_name(conn, body, role):
    code = read(body, "code", "code")
    row = conn.execute("SELECT * FROM bird_names WHERE code=?", (code,)).fetchone()
    if row is None:
        raise BusinessError(f"Unknown bird name {code}", 404, code="unknown_reference")
    return dict(row)


def browse_bird_names(conn, body, role):
    limit = read(body, "limit", "int:1:100", default=32)
    where, values = [], []
    for column, policy in (("locale", "choice:zh:en"), ("bird_code", "code"),
                           ("short_key", "text"), ("status", "choice:current:deprecated")):
        if column in body:
            where.append(f"{column}=?")
            values.append(read(body, column, policy))
    expect(body, ("limit", "locale", "bird_code", "short_key", "status"))
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    items = rows(conn, f"SELECT * FROM bird_names{clause} ORDER BY code LIMIT ?", (*values, limit))
    return {"items": items, "total": conn.execute("SELECT COUNT(*) AS n FROM bird_names").fetchone()["n"]}


def bird_name_revisions(conn, body, role):
    code = read(body, "code", "code")
    if conn.execute("SELECT 1 FROM bird_names WHERE code=?", (code,)).fetchone() is None:
        raise BusinessError(f"Unknown bird name {code}", 404, code="unknown_reference")
    records = rows(conn, "SELECT revision,actor_role,action,recorded_at,snapshot "
                          "FROM bird_name_revisions WHERE code=? ORDER BY revision DESC", (code,))
    for item in records:
        item["snapshot"] = json.loads(item["snapshot"])
    return {"code": code, "revisions": records}


def get_bird_translation(conn, body, role):
    code = read(body, "code", "code")
    row = conn.execute("SELECT * FROM bird_translations WHERE code=?", (code,)).fetchone()
    if row is None:
        raise BusinessError(f"Unknown bird translation {code}", 404, code="unknown_reference")
    return dict(row)


def browse_bird_translations(conn, body, role):
    limit = read(body, "limit", "int:1:100", default=32)
    where, values = [], []
    for column, policy in (("bird_code", "code"), ("status", "choice:approved:invalidated:withdrawn"),
                           ("decision", "choice:same:broad:rejected")):
        if column in body:
            where.append(f"{column}=?")
            values.append(read(body, column, policy))
    expect(body, ("limit", "bird_code", "status", "decision"))
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    items = rows(conn, f"SELECT * FROM bird_translations{clause} ORDER BY code LIMIT ?",
                 (*values, limit))
    return {"items": items,
            "approved": conn.execute(
                "SELECT COUNT(*) AS n FROM bird_translations WHERE status='approved'").fetchone()["n"],
            "invalidated": conn.execute(
                "SELECT COUNT(*) AS n FROM bird_translations WHERE status='invalidated'").fetchone()["n"]}


def bird_translation_revisions(conn, body, role):
    code = read(body, "code", "code")
    if conn.execute("SELECT 1 FROM bird_translations WHERE code=?", (code,)).fetchone() is None:
        raise BusinessError(f"Unknown bird translation {code}", 404, code="unknown_reference")
    records = rows(conn, "SELECT revision,actor_role,action,recorded_at,snapshot "
                          "FROM bird_translation_revisions WHERE code=? ORDER BY revision DESC", (code,))
    for item in records:
        item["snapshot"] = json.loads(item["snapshot"])
    return {"code": code, "revisions": records}


def browse_letters(conn, body, role):
    """查签处台账：列出已开来信信号（不含大快照）。"""
    items = rows(conn, "SELECT letter_no,request_digest,replay_count,created_at, "
                      "(SELECT COUNT(*) FROM bird_slips s WHERE s.letter_no=l.letter_no) AS slip_count "
                      "FROM bird_letters l ORDER BY created_at, letter_no")
    return {"items": items, "total": len(items)}
