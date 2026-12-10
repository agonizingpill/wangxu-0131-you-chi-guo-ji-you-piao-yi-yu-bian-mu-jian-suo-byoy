"""兼容入口：鸟名索引、跨语解析与改名失效，规范实现见 domain.bird_desk/bird_search。"""
from domain.bird_desk import (  # noqa: F401
    find_name,
    register_rename,
    reconcile_translations,
    get_bird_name,
    browse_bird_names,
    bird_name_revisions,
    get_bird_translation,
    browse_bird_translations,
    bird_translation_revisions,
    seed_birds,
)
from domain.bird_search import BirdIndex, resolve  # noqa: F401
from domain.bird_catalog import BIRDS, CATALOG_LABEL_COUNT  # noqa: F401

search_bird_name = find_name
rename_bird = register_rename
