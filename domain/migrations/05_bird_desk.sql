-- 鸟票异语题签查签处：2048 条题签、十六种鸟票、来信查签条与改名失效链。
-- 所有修订证据只追加；来信签条保存当时选出的线索快照，改名不回写旧签。

-- 十六种鸟票（单枚邮票层）。
CREATE TABLE bird_stamps (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    title_zh TEXT NOT NULL CHECK (length(title_zh) BETWEEN 1 AND 200),
    title_en TEXT NOT NULL CHECK (length(title_en) BETWEEN 1 AND 200),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1))
);

-- 馆藏原册著录的套票（整套层）；题签只能指到整套，不能落成单枚。
CREATE TABLE bird_sets (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 60),
    title_zh TEXT NOT NULL CHECK (length(title_zh) BETWEEN 1 AND 200),
    member_count INTEGER NOT NULL DEFAULT 0 CHECK (member_count >= 0),
    member_codes TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL CHECK (length(source) BETWEEN 1 AND 500),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1))
);

-- 来信使用的短鸟名（中文/英文各一条当前或已被改名取代的记录）。
CREATE TABLE bird_names (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 80),
    bird_code TEXT NOT NULL REFERENCES bird_stamps(code),
    locale TEXT NOT NULL CHECK (locale IN ('zh', 'en')),
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
    short_key TEXT NOT NULL CHECK (length(short_key) BETWEEN 1 AND 80),
    label_code TEXT,
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    status TEXT NOT NULL DEFAULT 'current'
        CHECK (status IN ('current', 'deprecated')),
    superseded_by TEXT,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX bird_names_bird ON bird_names (bird_code, locale, status);
CREATE INDEX bird_names_key ON bird_names (short_key, locale);
CREATE TABLE bird_name_revisions (
    code TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    action TEXT NOT NULL CHECK (action IN ('registered', 'renamed', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);

-- 馆内全部 2048 条题签：32 条十六鸟中英核准题签 + 2 条同名线索 + 2014 条馆藏杂题签。
CREATE TABLE bird_labels (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1)),
    locale TEXT NOT NULL CHECK (locale IN ('zh', 'en')),
    phrase TEXT NOT NULL CHECK (length(phrase) BETWEEN 1 AND 500),
    kind TEXT NOT NULL CHECK (kind IN ('core', 'clue', 'filler')),
    bird_code TEXT REFERENCES bird_stamps(code),
    name_code TEXT,
    short_key TEXT,
    target_kind TEXT NOT NULL DEFAULT 'other'
        CHECK (target_kind IN ('stamp', 'set', 'other')),
    target_code TEXT,
    source_kind TEXT NOT NULL DEFAULT 'catalog'
        CHECK (source_kind IN ('registry', 'album', 'notebook', 'catalog', 'generated')),
    source TEXT NOT NULL CHECK (length(source) BETWEEN 1 AND 500),
    source_tier INTEGER NOT NULL DEFAULT 2 CHECK (source_tier BETWEEN 0 AND 9),
    certainty REAL NOT NULL DEFAULT 0.5 CHECK (certainty BETWEEN 0 AND 1),
    approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'invalidated', 'withdrawn'))
);
CREATE INDEX bird_labels_locale ON bird_labels (locale, status, kind);
CREATE INDEX bird_labels_key ON bird_labels (short_key, kind, status);
CREATE INDEX bird_labels_name ON bird_labels (name_code);
CREATE INDEX bird_labels_bird ON bird_labels (bird_code);
CREATE TABLE bird_label_revisions (
    code TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    action TEXT NOT NULL CHECK (action IN ('registered', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);

-- 两种写法核对过的跨语译签核准；改名使依据旧名的核准即时失效，其他鸟不受影响。
CREATE TABLE bird_translations (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1)),
    bird_code TEXT NOT NULL REFERENCES bird_stamps(code),
    zh_label TEXT NOT NULL REFERENCES bird_labels(code),
    en_label TEXT NOT NULL REFERENCES bird_labels(code),
    zh_name_code TEXT NOT NULL REFERENCES bird_names(code),
    en_name_code TEXT NOT NULL REFERENCES bird_names(code),
    basis_name_code TEXT NOT NULL REFERENCES bird_names(code),
    basis_revision INTEGER NOT NULL CHECK (basis_revision >= 1),
    witness TEXT NOT NULL CHECK (length(witness) BETWEEN 1 AND 500),
    decision TEXT NOT NULL DEFAULT 'same' CHECK (decision IN ('same', 'broad', 'rejected')),
    status TEXT NOT NULL DEFAULT 'approved'
        CHECK (status IN ('approved', 'invalidated', 'withdrawn')),
    invalidated_reason TEXT
);
CREATE INDEX bird_translations_bird ON bird_translations (bird_code, status);
CREATE INDEX bird_translations_basis ON bird_translations (basis_name_code);
CREATE TABLE bird_translation_revisions (
    code TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    actor_role TEXT NOT NULL CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    action TEXT NOT NULL CHECK (action IN ('registered', 'invalidated', 'revised', 'withdrawn')),
    snapshot TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, revision)
);

-- 来信号对应的查签信封：同一来信号+同一请求重试只读回原信封，不新增签条。
CREATE TABLE bird_letters (
    letter_no TEXT PRIMARY KEY NOT NULL
        CHECK (length(letter_no) BETWEEN 1 AND 120),
    request_digest TEXT NOT NULL CHECK (length(request_digest) = 64),
    request_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    replay_count INTEGER NOT NULL DEFAULT 0 CHECK (replay_count >= 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 每封信里每个鸟名一条签条；payload 是开签当时选出的线索快照。
CREATE TABLE bird_slips (
    slip_no TEXT PRIMARY KEY NOT NULL
        CHECK (length(slip_no) BETWEEN 1 AND 160),
    letter_no TEXT NOT NULL REFERENCES bird_letters(letter_no),
    seq INTEGER NOT NULL CHECK (seq >= 1),
    locale TEXT NOT NULL CHECK (locale IN ('zh', 'en')),
    query TEXT NOT NULL CHECK (length(query) BETWEEN 1 AND 200),
    status TEXT NOT NULL CHECK (status IN ('resolved', 'adjudicated', 'unmatched', 'dirty_label')),
    bird_code TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (letter_no, seq)
);
CREATE INDEX bird_slips_letter ON bird_slips (letter_no);

-- 同名冲突的选条审计：只放一条有出处线索，但保留候选与裁决依据。
CREATE TABLE bird_clue_adjudications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    letter_no TEXT NOT NULL REFERENCES bird_letters(letter_no),
    slip_no TEXT NOT NULL,
    query TEXT NOT NULL,
    locale TEXT NOT NULL,
    policy TEXT NOT NULL,
    chosen_label TEXT NOT NULL,
    chosen_granularity TEXT NOT NULL,
    candidate_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 晚到的改名记录入册台账。
CREATE TABLE bird_rename_records (
    code TEXT PRIMARY KEY NOT NULL
        CHECK (length(code) BETWEEN 1 AND 80),
    name_code TEXT NOT NULL REFERENCES bird_names(code),
    bird_code TEXT NOT NULL REFERENCES bird_stamps(code),
    old_name TEXT NOT NULL,
    new_name TEXT NOT NULL,
    source TEXT NOT NULL,
    actor_role TEXT NOT NULL CHECK (actor_role IN ('admin', 'operator', 'viewer')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
