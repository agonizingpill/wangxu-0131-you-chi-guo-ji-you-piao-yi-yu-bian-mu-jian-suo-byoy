"""兼容入口：查签条（bird slip）塑形与持久化，规范实现见 domain.bird_desk。"""
from domain.bird_desk import (  # noqa: F401
    decision_to_slip,
    get_letter,
    open_letter,
    seed_birds,
)
from domain.bird_search import (  # noqa: F401
    BirdIndex,
    resolve,
    clue_view,
    detect_locale,
)

build_slip = decision_to_slip
issue_slip = open_letter
fetch_slip = get_letter
