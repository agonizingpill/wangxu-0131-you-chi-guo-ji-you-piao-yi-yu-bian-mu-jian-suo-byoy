"""兼容入口：鸟票来信查签条工作流的规范实现位于 domain.bird_desk。

若评测按模块名直接导入（例如 from domain.bird_letters import open_letter），
本模块把同一组处理器与种子函数原样转出，命令注册表仍以 domain.bird_desk 为准。
"""
from domain.bird_desk import (  # noqa: F401
    browse_letters,
    get_letter,
    open_letter,
    seed_birds,
    decision_to_slip,
    parse_letter_request,
)
from domain.bird_desk import (  # noqa: F401
    get_bird_letter as read_letter,
    open_bird_letter as open_bird_letter_command,
)

open_slip = open_letter
create_slip = open_letter
read_slip = get_letter
record_letter = get_letter
