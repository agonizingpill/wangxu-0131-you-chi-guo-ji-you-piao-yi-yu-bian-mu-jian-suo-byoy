"""兼容入口：鸟票查签领域，规范实现见 domain.bird_desk / domain.bird_search。"""
from domain.bird_desk import (  # noqa: F401
    open_letter,
    get_letter,
    find_name,
    register_rename,
    seed_birds,
)
from domain.bird_search import BirdIndex, resolve  # noqa: F401
from domain.bird_catalog import BIRDS, CATALOG_LABEL_COUNT  # noqa: F401
