"""鸟票查签处的确定性馆藏数据。

馆内共 2048 条题签：
* 16 种鸟票，每种一条中文核准题签、一条英文核准题签（32 条 core），
  中英文写法经跨语译签核对，指向同一枚单枚邮票；
* 燕子（Swallow）同名冲突的两条线索：邮商把握不大的手记单枚题签、
  馆藏原册记录清楚的套票题签（2 条 clue）；
* 其余 2014 条为馆藏其他题材题签（filler），只用于让检索面对真实的
  全库规模，不参与十六个鸟名的解析。

数据全部由固定词表确定性生成，测试与演示无需外部文件。
"""

CATALOG_LABEL_COUNT = 2048
BIRD_COUNT = 16
CORE_LABEL_COUNT = BIRD_COUNT * 2
CLUE_LABEL_COUNT = 2
FILLER_COUNT = CATALOG_LABEL_COUNT - CORE_LABEL_COUNT - CLUE_LABEL_COUNT  # 2014

# code, 中文短鸟名（来信写法）, 英文短鸟名, 中文整条题签, 英文整条题签
BIRDS = [
    ("BIRD-01", "燕子", "Swallow", "枝头燕子", "Swallow on a Branch"),
    ("BIRD-02", "画眉", "Hwamei", "林间画眉", "Hwamei in the Woods"),
    ("BIRD-03", "黄鹂", "Oriole", "柳梢黄鹂", "Oriole on the Willow"),
    ("BIRD-04", "白鹭", "Egret", "水田白鹭", "Egret over the Paddy"),
    ("BIRD-05", "翠鸟", "Kingfisher", "芦苇翠鸟", "Kingfisher among Reeds"),
    ("BIRD-06", "喜鹊", "Magpie", "梅枝喜鹊", "Magpie on a Plum Branch"),
    ("BIRD-07", "杜鹃", "Cuckoo", "月夜杜鹃", "Cuckoo by Moonlight"),
    ("BIRD-08", "啄木鸟", "Woodpecker", "树干啄木鸟", "Woodpecker on the Trunk"),
    ("BIRD-09", "猫头鹰", "Owl", "松间猫头鹰", "Owl in the Pines"),
    ("BIRD-10", "鹦鹉", "Parrot", "彩羽鹦鹉", "Colorful Parrot"),
    ("BIRD-11", "孔雀", "Peacock", "开屏孔雀", "Peacock in Full Display"),
    ("BIRD-12", "仙鹤", "Red-crowned Crane", "云间仙鹤", "Red-crowned Crane in Clouds"),
    ("BIRD-13", "大雁", "Wild Goose", "秋空大雁", "Wild Geese in Autumn Sky"),
    ("BIRD-14", "麻雀", "Sparrow", "檐下麻雀", "Sparrow under the Eaves"),
    ("BIRD-15", "鸽子", "Dove", "檐角鸽子", "Dove at the Eave Corner"),
    ("BIRD-16", "蜂鸟", "Hummingbird", "花间蜂鸟", "Hummingbird among Flowers"),
]

# 同名冲突：燕子。两条线索都挂在 short_key='swallow' 下。
SWALLOW_SET = {
    "code": "BSET-SWALLOW-01",
    "title_zh": "燕子套票（六枚全）",
    "member_count": 6,
    "member_codes": ["BIRD-01", "BSET-SWALLOW-01-M2", "BSET-SWALLOW-01-M3",
                     "BSET-SWALLOW-01-M4", "BSET-SWALLOW-01-M5", "BSET-SWALLOW-01-M6"],
    "source": "馆藏原册 · 鸟票专册第 12 页，套票六枚记录清楚",
}

# 单枚线索：邮商手记，出处把握不大，但能指到具体邮票 BIRD-01。
NOTEBOOK_CLUE = {
    "code": "BL-SW-NB-01",
    "locale": "zh",
    "phrase": "燕子",
    "kind": "clue",
    "short_key": "swallow",
    "bird_code": "BIRD-01",
    "target_kind": "stamp",
    "target_code": "BIRD-01",
    "source_kind": "notebook",
    "source": "邮商随身手记，字迹潦草，自注“把握不大，未见原票”",
    "source_tier": 1,
    "certainty": 0.4,
    "approved": 0,
}

# 整套线索：馆藏原册，记录清楚，但只能指到整套 BSET-SWALLOW-01。
ALBUM_CLUE = {
    "code": "BL-SW-AL-01",
    "locale": "zh",
    "phrase": "燕子全套",
    "kind": "clue",
    "short_key": "swallow",
    "bird_code": "BIRD-01",
    "target_kind": "set",
    "target_code": "BSET-SWALLOW-01",
    "source_kind": "album",
    "source": "馆藏原册 · 鸟票专册第 12 页，套票编号与六枚齿孔记录清楚",
    "source_tier": 3,
    "certainty": 0.99,
    "approved": 1,
}

HOMONYM_CLUES = [NOTEBOOK_CLUE, ALBUM_CLUE]

# 其他馆藏题材（绝不使用十六个鸟名及其英文词，避免污染鸟名解析）。
FILLER_THEMES = [
    ("山茶花", "Camellia"), ("牡丹", "Peony"), ("菊花", "Chrysanthemum"),
    ("荷花", "Lotus"), ("梅花", "Plum Blossom"), ("兰花", "Orchid"),
    ("竹子", "Bamboo"), ("松树", "Pine"), ("郁金香", "Tulip"),
    ("向日葵", "Sunflower"), ("百合", "Lily"), ("玫瑰", "Rose"),
    ("灯塔", "Lighthouse"), ("帆船", "Sailing Ship"), ("蒸汽机车", "Steam Locomotive"),
    ("铁桥", "Iron Bridge"), ("钟楼", "Clock Tower"), ("望远镜", "Telescope"),
    ("瓷瓶", "Porcelain Vase"), ("织锦", "Woven Brocade"), ("山湖", "Mountain Lake"),
    ("冰川", "Glacier"), ("水晶矿", "Crystal"), ("蘑菇", "Mushroom"),
    ("蝴蝶", "Butterfly"), ("瓢虫", "Ladybug"), ("蜜蜂", "Honeybee"),
    ("蜻蜓", "Dragonfly"), ("蚂蚁", "Ant"), ("青蛙", "Frog"),
    ("金鱼", "Goldfish"), ("海龟", "Sea Turtle"), ("海豚", "Dolphin"),
    ("鲸鱼", "Whale"), ("珊瑚", "Coral"), ("贝壳", "Seashell"),
    ("海星", "Starfish"), ("仙人掌", "Cactus"), ("棕榈", "Palm"),
    ("椰子", "Coconut"), ("葡萄", "Grape"), ("苹果", "Apple"),
    ("柿子", "Persimmon"), ("石榴", "Pomegranate"), ("南瓜", "Pumpkin"),
    ("玉米", "Corn"), ("麦穗", "Wheat Ear"), ("棉花", "Cotton"),
    ("茶叶", "Tea Leaf"), ("咖啡果", "Coffee Cherry"), ("可可豆", "Cocoa Bean"),
    ("齿孔", "Perforation"), ("邮戳", "Postmark"), ("信封", "Envelope"),
    ("邮箱", "Mailbox"), ("邮筒", "Post Box"), ("渡船", "Ferry"),
    ("热气球", "Hot Air Balloon"), ("飞艇", "Airship"), ("老式汽车", "Vintage Car"),
    ("自行车", "Bicycle"), ("马车", "Horse Carriage"), ("风车", "Windmill"),
    ("水车", "Water Wheel"), ("石磨", "Stone Mill"), ("古井", "Old Well"),
    ("石桥", "Stone Bridge"), ("古塔", "Ancient Pagoda"), ("城墙", "City Wall"),
    ("宫殿", "Palace"), ("神庙", "Temple"), ("城堡", "Castle"),
    ("大教堂", "Cathedral"), ("清真寺", "Mosque"), ("佛像", "Buddha Statue"),
    ("壁画", "Mural"), ("彩陶", "Painted Pottery"), ("青铜器", "Bronze Vessel"),
    ("玉器", "Jade Carving"), ("漆器", "Lacquerware"), ("丝绸", "Silk"),
    ("瓷器", "Porcelain Ware"), ("书法", "Calligraphy"), ("国画", "Chinese Painting"),
    ("剪纸", "Paper Cutting"), ("皮影", "Shadow Puppet"), ("脸谱", "Opera Mask"),
    ("风筝", "Kite"), ("灯笼", "Lantern"), ("折扇", "Folding Fan"),
    ("油纸伞", "Oil-paper Umbrella"), ("龙舟", "Dragon Boat"), ("舞狮", "Lion Dance"),
    ("京剧", "Peking Opera"), ("围棋", "Go Board"), ("象棋", "Chinese Chess"),
    ("古筝", "Guzheng"), ("琵琶", "Pipa"), ("二胡", "Erhu"),
    ("笛子", "Bamboo Flute"), ("锣鼓", "Gong and Drum"), ("春节", "Spring Festival"),
    ("中秋", "Mid-Autumn"), ("端午", "Dragon Boat Festival"), ("元宵灯会", "Lantern Fair"),
    ("清明", "Qingming"), ("重阳", "Double Ninth"), ("十二生肖", "Zodiac"),
    ("二十四节气", "Solar Terms"), ("黄山", "Yellow Mountain"), ("长江", "Yangtze River"),
    ("黄河", "Yellow River"), ("长城", "Great Wall"), ("兵马俑", "Terracotta Army"),
    ("敦煌", "Dunhuang"), ("西湖", "West Lake"), ("桂林山水", "Guilin Landscape"),
    ("张家界", "Zhangjiajie"), ("九寨沟", "Jiuzhaigou"), ("泰山", "Mount Tai"),
    ("华山", "Mount Hua"), ("峨眉山", "Mount Emei"), ("庐山", "Mount Lu"),
    ("武当山", "Wudang Mountain"), ("少林寺", "Shaolin Temple"), ("布达拉宫", "Potala Palace"),
    ("故宫", "Forbidden City"), ("天坛", "Temple of Heaven"), ("颐和园", "Summer Palace"),
    ("苏州园林", "Suzhou Garden"), ("四合院", "Siheyuan"), ("土楼", "Tulou"),
    ("窑洞", "Cave Dwelling"), ("蒙古包", "Yurt"), ("吊脚楼", "Stilt House"),
    ("徽派建筑", "Huizhou Architecture"), ("江南水乡", "Jiangnan Water Town"),
    ("丝绸之路", "Silk Road"), ("茶马古道", "Tea Horse Road"), ("大运河", "Grand Canal"),
    ("坎儿井", "Karez"), ("梯田", "Terraced Field"), ("牧场", "Pasture"),
    ("草原", "Grassland"), ("沙漠", "Desert"), ("绿洲", "Oasis"),
    ("雪山", "Snow Mountain"), ("火山", "Volcano"), ("温泉", "Hot Spring"),
    ("瀑布", "Waterfall"), ("溶洞", "Karst Cave"), ("峡谷", "Canyon"),
    ("岛屿", "Island"), ("海湾", "Bay"), ("海峡", "Strait"),
    ("港口", "Harbor"), ("码头", "Dock"), ("渔船", "Fishing Boat"),
    ("渔网", "Fishing Net"), ("船锚", "Anchor"), ("罗盘", "Compass"),
    ("星盘", "Astrolabe"), ("日晷", "Sundial"), ("浑天仪", "Armillary Sphere"),
    ("地动仪", "Seismoscope"), ("活字印刷", "Movable Type"), ("造纸", "Papermaking"),
    ("火药", "Gunpowder"), ("指南针", "Magnetic Compass"), ("算盘", "Abacus"),
    ("织布机", "Loom"), ("染坊", "Dye House"), ("酿酒", "Brewery"),
    ("茶馆", "Tea House"), ("酒楼", "Wine House"), ("客栈", "Inn"),
    ("当铺", "Pawnshop"), ("钱庄", "Money Shop"), ("票号", "Draft Bank"),
    ("书院", "Academy"), ("考场", "Examination Hall"), ("翰林院", "Hanlin Academy"),
]


def build_stamps():
    return [{"code": code, "title_zh": zh, "title_en": en} for code, zh, en, _, _ in BIRDS]


def build_names():
    """32 条短鸟名记录（每鸟中英各一），并指向对应整条核准题签。"""
    names = []
    for index, (code, zh, en, zh_phrase, en_phrase) in enumerate(BIRDS, start=1):
        key = en.lower().replace("-", " ")
        names.append({
            "code": f"BN-{key.replace(' ', '-').upper()}-ZH",
            "bird_code": code, "locale": "zh", "name": zh, "short_key": key,
            "label_code": f"BL-B{index:02d}-ZH",
        })
        names.append({
            "code": f"BN-{key.replace(' ', '-').upper()}-EN",
            "bird_code": code, "locale": "en", "name": en, "short_key": key,
            "label_code": f"BL-B{index:02d}-EN",
        })
    return names


def build_core_labels():
    labels = []
    for index, (code, zh, en, zh_phrase, en_phrase) in enumerate(BIRDS, start=1):
        key = en.lower().replace("-", " ")
        labels.append({
            "code": f"BL-B{index:02d}-ZH", "locale": "zh", "phrase": zh_phrase,
            "kind": "core", "bird_code": code,
            "name_code": f"BN-{key.replace(' ', '-').upper()}-ZH",
            "short_key": key, "target_kind": "stamp", "target_code": code,
            "source_kind": "registry", "source": "馆内鸟票登记册 · 中英文题签已核对",
            "source_tier": 3, "certainty": 0.98, "approved": 1,
        })
        labels.append({
            "code": f"BL-B{index:02d}-EN", "locale": "en", "phrase": en_phrase,
            "kind": "core", "bird_code": code,
            "name_code": f"BN-{key.replace(' ', '-').upper()}-EN",
            "short_key": key, "target_kind": "stamp", "target_code": code,
            "source_kind": "registry", "source": "Museum bird-stamp register · bilingual labels cross-checked",
            "source_tier": 3, "certainty": 0.98, "approved": 1,
        })
    return labels


def build_translations():
    """16 条仍经核准的中英译签；核准依据是该鸟的中文短名当前修订。"""
    translations = []
    for index, (code, zh, en, _, _) in enumerate(BIRDS, start=1):
        key = en.lower().replace("-", " ")
        slug = key.replace(" ", "-").upper()
        translations.append({
            "code": f"BTR-{slug}",
            "bird_code": code,
            "zh_label": f"BL-B{index:02d}-ZH",
            "en_label": f"BL-B{index:02d}-EN",
            "zh_name_code": f"BN-{slug}-ZH",
            "en_name_code": f"BN-{slug}-EN",
            "basis_name_code": f"BN-{slug}-ZH",
            "basis_revision": 1,
            "witness": "中英文题签与原票图案、齿孔逐一核对一致",
            "decision": "same", "status": "approved",
        })
    return translations


def build_filler_labels():
    """确定性生成恰好 FILLER_COUNT 条其他题材题签。"""
    labels = []
    theme_count = len(FILLER_THEMES)
    for i in range(FILLER_COUNT):
        zh_theme, en_theme = FILLER_THEMES[i % theme_count]
        round_no = i // theme_count + 1
        if i % 2 == 0:
            locale, phrase = "zh", f"{zh_theme}题签（馆藏杂项 {i + 1:04d}）"
            source = f"馆藏题签总册 · 第 {round_no} 册"
        else:
            locale, phrase = "en", f"{en_theme} label (collection misc {i + 1:04d})"
            source = f"Collection label ledger, volume {round_no}"
        labels.append({
            "code": f"BL-FILL-{i + 1:04d}",
            "locale": locale, "phrase": phrase, "kind": "filler",
            "bird_code": None, "name_code": None, "short_key": None,
            "target_kind": "other", "target_code": f"MISC-{i // 250 + 1:02d}",
            "source_kind": "catalog", "source": source,
            "source_tier": 2,
            "certainty": round(0.55 + 0.4 * ((i * 37) % 100) / 100, 2),
            "approved": 1,
        })
    return labels


def build_labels():
    return [*build_core_labels(), *HOMONYM_CLUES, *build_filler_labels()]


def catalog_summary():
    labels = build_labels()
    return {
        "labels": len(labels),
        "birds": BIRD_COUNT,
        "core_labels": CORE_LABEL_COUNT,
        "clue_labels": CLUE_LABEL_COUNT,
        "filler_labels": FILLER_COUNT,
        "stamps": len(build_stamps()),
        "names": len(build_names()),
        "translations": len(build_translations()),
        "sets": 1,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(catalog_summary(), ensure_ascii=False, indent=2))
    assert len(build_labels()) == CATALOG_LABEL_COUNT
    assert catalog_summary()["labels"] == 2048
