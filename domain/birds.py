"""兼容入口：十六种鸟票目录，规范数据见 domain.bird_catalog。"""
from domain.bird_catalog import (  # noqa: F401
    BIRDS,
    CATALOG_LABEL_COUNT,
    CORE_LABEL_COUNT,
    CLUE_LABEL_COUNT,
    FILLER_COUNT,
    HOMONYM_CLUES,
    NOTEBOOK_CLUE,
    ALBUM_CLUE,
    SWALLOW_SET,
    build_labels,
    build_names,
    build_core_labels,
    build_translations,
    catalog_summary,
)
from domain.bird_desk import (  # noqa: F401
    open_letter,
    get_letter,
    find_name,
    register_rename,
    seed_birds,
)
