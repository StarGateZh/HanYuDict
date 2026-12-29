"""Tiered Chinese Guided Learning Paths (Lv.1 - Lv.4) and Etymological Word Families."""

from __future__ import annotations

from typing import Any

WORD_FAMILIES: list[dict[str, Any]] = [
    {
        "root": "甫",
        "root_pinyin": "fǔ",
        "core_sense": "甲骨文像手在田间扶苗辅佐；引申为辅助、铺展、大而全。",
        "members": [
            {"char": "甫", "pinyin": "fǔ", "note": "刚、开始；古代男子美称"},
            {"char": "辅", "pinyin": "fǔ", "note": "车旁夹木 → 辅助、辅佐"},
            {"char": "铺", "pinyin": "pū / pù", "note": "舍下展开 → 铺设 / 店铺"},
            {"char": "捕", "pinyin": "bǔ", "note": "伸手捉拿 → 捕捉、逮捕"},
            {"char": "哺", "pinyin": "bǔ", "note": "口中喂食 → 哺乳、反哺"},
            {"char": "浦", "pinyin": "pǔ", "note": "水流旁开阔处 → 水滨、黄浦"},
            {"char": "匍", "pinyin": "pú", "note": "伏地伸手前行 → 匍匐"},
        ],
    },
    {
        "root": "青",
        "root_pinyin": "qīng",
        "core_sense": "上为草木初生（生），下为丹井矿石（丹）；本义为清纯碧色、纯正不杂。",
        "members": [
            {"char": "青", "pinyin": "qīng", "note": "草木初生纯正之色"},
            {"char": "清", "pinyin": "qīng", "note": "水澄澈无杂质 → 清澈、清廉"},
            {"char": "晴", "pinyin": "qíng", "note": "雨止天色放青明朗 → 晴天"},
            {"char": "情", "pinyin": "qíng", "note": "心中纯真感受与实况 → 情理、真情"},
            {"char": "请", "pinyin": "qǐng", "note": "以礼言相邀、求告"},
            {"char": "精", "pinyin": "jīng", "note": "春米去粗取纯白 → 精华、精通"},
            {"char": "静", "pinyin": "jìng", "note": "色调安定无争 → 安静、平静"},
        ],
    },
    {
        "root": "包",
        "root_pinyin": "bāo",
        "core_sense": "象形胎儿在母腹胞衣中被裹住之态；引申为环抱、鼓胀、饱足。",
        "members": [
            {"char": "包", "pinyin": "bāo", "note": "裹住、总揽"},
            {"char": "抱", "pinyin": "bào", "note": "用手合围怀裹 → 拥抱、抱负"},
            {"char": "胞", "pinyin": "bāo", "note": "同母胎衣 → 同胞、细胞"},
            {"char": "泡", "pinyin": "pào / pāo", "note": "水中鼓起的气膜"},
            {"char": "饱", "pinyin": "bǎo", "note": "食入腹中鼓胀充实 → 饱足"},
            {"char": "跑", "pinyin": "pǎo", "note": "兽蹄刨地急奔"},
        ],
    },
    {
        "root": "寺",
        "root_pinyin": "sì",
        "core_sense": "从之从寸，古代官府执掌法度与接待使节之地；旁字多带“守法、持执、专一”。",
        "members": [
            {"char": "寺", "pinyin": "sì", "note": "官署（如大理寺）→ 后专指佛寺"},
            {"char": "持", "pinyin": "chí", "note": "手按寸度把稳 → 保持、坚持"},
            {"char": "待", "pinyin": "dài", "note": "依序停步守候 → 等待、招待"},
            {"char": "时", "pinyin": "shí", "note": "日行有法度分寸 → 时间、时节"},
            {"char": "侍", "pinyin": "shì", "note": "立于尊者身旁照料 → 侍奉"},
            {"char": "诗", "pinyin": "shī", "note": "言志守格律之作 → 诗歌"},
            {"char": "特", "pinyin": "tè", "note": "仪制中专选的公牛 → 特殊、特别"},
        ],
    },
    {
        "root": "俞",
        "root_pinyin": "yú",
        "core_sense": "刳木为舟平稳渡河；引申为顺通、明白、悦快、越过。",
        "members": [
            {"char": "俞", "pinyin": "yú", "note": "古应答词“是的”，表首肯顺意"},
            {"char": "喻", "pinyin": "yù", "note": "用口说明白打比方 → 比喻、晓喻"},
            {"char": "愈", "pinyin": "yù", "note": "病痛平复顺愈 → 痊愈、愈加"},
            {"char": "愉", "pinyin": "yú", "note": "心中舒畅欢快 → 愉快"},
            {"char": "输", "pinyin": "shū", "note": "用车船运送货物流通 → 运输、输赢"},
            {"char": "偷", "pinyin": "tōu", "note": "苟且顺便拿走或图省事 → 偷安、偷窃"},
        ],
    },
]

_CHAR_TO_FAMILY: dict[str, dict[str, Any]] = {}
for _fam in WORD_FAMILIES:
    _CHAR_TO_FAMILY[_fam["root"]] = _fam
    for _mem in _fam["members"]:
        _CHAR_TO_FAMILY[_mem["char"]] = _fam


GUIDED_LEVELS: list[dict[str, Any]] = [
    {
        "id": "lv1",
        "short": "Lv.1 启蒙打底",
        "title": "日常高频 · 拼音笔顺与易错音义",
        "audience": "小学打底 / 日常扫盲 / 多音字纠偏",
        "summary": "优先置顶《超级新华字典》《现代汉语词典》，从“笔画写对、音读准、字形故事懂”开始每天 3 分钟轻松积累。",
        "priorityDicts": ["超级新华字典", "现代汉语词典", "现代汉语词典V3", "国际标准汉字大字典", "汉字五笔画检字"],
        "speechRate": 0.82,
        "dailyPacks": [
            {
                "packId": "lv1-daily-1",
                "title": "一看就会：造字画意与多音辨析",
                "goal": "先看懂字形画面，再分清常见多音误读",
                "items": [
                    {
                        "term": "秉",
                        "reading": "bǐng",
                        "origin_meaning": "甲骨文像手（又）握住一束稻禾（禾）",
                        "modern_meaning": "拿着、掌握；按照原则办事（秉公）",
                        "mnemonic": "手抓一把庄稼，引申为“握在手里、掌管权柄”",
                        "example": "秉烛夜游 / 秉承传统 / 秉公执政。",
                        "tags": "字源, 启蒙",
                        "tip": "可点「五笔画」试试笔顺：31511234",
                    },
                    {
                        "term": "行",
                        "reading": "xíng / háng",
                        "origin_meaning": "十字路口道路的四通八达之形",
                        "modern_meaning": "xíng 走路/可以；háng 行列/行业（银行）",
                        "mnemonic": "道路上人流走动读 xíng；排列成条或店铺行当读 háng",
                        "example": "人行道（xíng）、同行（háng）业、行（xíng）行（háng）出状元。",
                        "tags": "多音字, 启蒙",
                        "tip": "高频易错多音：银行 yínháng，行动 xíngdòng",
                    },
                    {
                        "term": "画龙点睛",
                        "reading": "huà lóng diǎn jīng",
                        "origin_meaning": "南朝张僧繇画龙不点瞳仁，一点睛龙便破壁飞去",
                        "modern_meaning": "说话写文章在关键处加上一两句神来之笔，使全文传神",
                        "mnemonic": "整条龙早画好了，差最后点上黑眼珠就活了",
                        "example": "结尾这句金句起到了画龙点睛的作用。",
                        "tags": "成语, 启蒙",
                        "tip": "注意“睛”是目字旁（眼睛），不是晴天“晴”。",
                    },
                ],
            },
            {
                "packId": "lv1-daily-2",
                "title": "易错字形对比：休、采与着",
                "goal": "摆脱写错偏旁与读错轻声的困扰",
                "items": [
                    {
                        "term": "休",
                        "reading": "xiū",
                        "origin_meaning": "人（亻）倚靠在大树（木）下乘凉停歇",
                        "modern_meaning": "停止、歇息；不要、罢了",
                        "mnemonic": "走累了靠着大树喘口气就是“休息”",
                        "example": "休养生息 / 休戚与共。",
                        "tags": "字源, 启蒙",
                        "tip": "对比“体”（亻+本），别漏了树下那一撇一捺。",
                    },
                    {
                        "term": "着",
                        "reading": "zháo / zhuó / zhe",
                        "origin_meaning": "附着、接触、停留",
                        "modern_meaning": "着落（zhuó）、着急（zháo）、看着（zhe）",
                        "mnemonic": "书面庄重词读 zhuó（着陆/穿着），口语感受读 zháo（睡着/着急）",
                        "example": "着陆（zhuó lù）、着想（zhuó xiǎng）、着迷（zháo mí）。",
                        "tags": "多音字, 启蒙",
                        "tip": "特别易错：着（zhuó）想、着（zhuó）手、着（zháo）急。",
                    },
                    {
                        "term": "胸有成竹",
                        "reading": "xiōng yǒu chéng zhú",
                        "origin_meaning": "宋代画家文同画竹前心中早有完整竹影",
                        "modern_meaning": "办事之前心中已经有了充分把握和完整打算",
                        "mnemonic": "还没落笔，胸膛里就已经长好一整棵竹子了",
                        "example": "他上台前胸有成竹，演讲一气呵成。",
                        "tags": "成语, 启蒙",
                        "tip": "只适用于主动“办成某事”有把握，不用于消极事情。",
                    },
                ],
            },
        ],
    },
    {
        "id": "lv2",
        "short": "Lv.2 阅读提升",
        "title": "现代文与写作 · 成语精辨与避坑",
        "audience": "中学 / 公考阅读 / 写作精准用词",
        "summary": "优先置顶《现代汉语词典V3》《高级汉语成语词典》《汉语近反义词典》，扫除新闻与写作中最容易望文生义的高频词。",
        "priorityDicts": ["现代汉语词典V3", "高级汉语成语词典", "中华成语词典", "汉语近反义词典", "现代汉语词典"],
        "speechRate": 0.94,
        "dailyPacks": [
            {
                "packId": "lv2-idiom-1",
                "title": "新闻与考试高频误用 Top 3",
                "goal": "吃透真实本义，从此拒绝望文生义",
                "items": [
                    {
                        "term": "差强人意",
                        "reading": "chā qiáng rén yì",
                        "origin_meaning": "《后汉书》：吴汉遭遇挫折仍“差强人意”（尚能振奋人心）",
                        "modern_meaning": "大体上还能让人满意（偏肯定，并非“令人失望”）",
                        "mnemonic": "差（勉强、还算）+ 强（振奋）= 还算撑得住场面",
                        "example": "首次试跑成绩虽未破纪录，但也算差强人意。",
                        "tags": "成语, 阅读提升",
                        "tip": "最大误区：切勿误当“很让人失望”使用！",
                    },
                    {
                        "term": "万人空巷",
                        "reading": "wàn rén kōng xiàng",
                        "origin_meaning": "苏轼诗“万人空巷斗新妆”：大家全挤到大街上看热闹，小巷都空了",
                        "modern_meaning": "家家户户涌向街头欢庆或观瞻的热闹盛况",
                        "mnemonic": "巷子之所以“空”，是因为人都跑到主街看迎亲/夺冠去了",
                        "example": "夺冠夜全城球迷涌上广场，真可谓万人空巷。",
                        "tags": "成语, 阅读提升",
                        "tip": "最大误区：它形容“人山人海极其热闹”，不是“冷清无人”！",
                    },
                    {
                        "term": "滥觞",
                        "reading": "làn shāng",
                        "origin_meaning": "《荀子》：江河发源处的细水，小到只能浮起一只酒杯（觞）",
                        "modern_meaning": "比喻某项事物、思想流派的起源与开端",
                        "mnemonic": "大江大海起初只是刚好漂起一个小酒杯的细流",
                        "example": "先秦诸子百家的争鸣可谓后世哲学思潮之滥觞。",
                        "tags": "成语, 阅读提升",
                        "tip": "书面雅词，可当名词或动词用，非贬义“泛滥”。",
                    },
                ],
            },
            {
                "packId": "lv2-idiom-2",
                "title": "工匠与坚守类精词",
                "goal": "积累精准贴切的写作高级动词与成语",
                "items": [
                    {
                        "term": "推敲",
                        "reading": "tuī qiāo",
                        "origin_meaning": "唐代贾岛苦吟“僧推/敲月下门”，与韩愈商定用“敲”字",
                        "modern_meaning": "对词句、文章或方案反复斟酌比较，追求最佳表达",
                        "mnemonic": "半夜站在庙门口比划：推门无声，敲门有响有礼貌",
                        "example": "这句话的措辞还得再三推敲。",
                        "tags": "成语, 典故",
                        "tip": "可顺手查“韩愈”体验全文检索出处功能。",
                    },
                    {
                        "term": "墨守",
                        "reading": "mò shǒu",
                        "origin_meaning": "战国墨子巧设机关九次守住宋城，阻退公输盘云梯攻城",
                        "modern_meaning": "顽固地按老一套做法不肯变通（常见：墨守成规）",
                        "mnemonic": "墨子当年城防太成功，后人反用来调侃抱死旧框框不变",
                        "example": "技术迭代如此之快，若只知墨守成规终会被淘汰。",
                        "tags": "成语, 典故",
                        "tip": "成语多用“墨守成规”，非“默守”。",
                    },
                    {
                        "term": "炙手可热",
                        "reading": "zhì shǒu kě rè",
                        "origin_meaning": "杜甫诗讽杨氏权贵气焰之盛：手一凑近就觉得滚烫",
                        "modern_meaning": "多指权势极大（现代也泛指事物极度热门紧俏，注意原含讽权焰意）",
                        "mnemonic": "像烤火炉伸手过去被烫到，形容势头猛烈",
                        "example": "当年他在朝中可谓炙手可热。",
                        "tags": "成语, 辨析",
                        "tip": "严谨写作中用于人物时常含批评讽刺色彩，不建议随便夸人。",
                    },
                ],
            },
        ],
    },
    {
        "id": "lv3",
        "short": "Lv.3 文言进阶",
        "title": "古今异义 · 职官史地与出处溯源",
        "audience": "文言文阅读 / 古籍历史爱好者",
        "summary": "优先置顶《古汉语常用字字典》《汉语大词典》《中国历代职官词典》，专门破解“古字像今义却完全两回事”的文言陷阱。",
        "priorityDicts": ["古汉语常用字字典", "汉语大词典", "汉语辞海", "中国历代职官词典", "中国古代历史词典"],
        "speechRate": 0.96,
        "dailyPacks": [
            {
                "packId": "lv3-classical-1",
                "title": "必背古今异义假朋友",
                "goal": "看古文不再用白话习惯硬套错意",
                "items": [
                    {
                        "term": "走",
                        "reading": "zǒu",
                        "origin_meaning": "金文像人挥臂快跑之形；古义专指“疾奔、逃跑”",
                        "modern_meaning": "现代指慢步“行走”；古文中的走路多说“步/行”",
                        "mnemonic": "守株待兔的“兔走触株”是飞奔撞树，不是慢悠悠散步撞死",
                        "example": "《列子》：夸父与日逐走。（追着太阳狂奔）",
                        "tags": "古汉语, 古今异义",
                        "tip": "古籍遇“走”，九成作“奔跑/逃亡”讲，只有“行/步”才是走。",
                    },
                    {
                        "term": "去",
                        "reading": "qù",
                        "origin_meaning": "《说文》从大从凵，人离开居所器皿之象 → 离开、距离",
                        "modern_meaning": "现代指“前往某地”（与来相反）；古义恰恰是“离开此地”",
                        "mnemonic": "“去留”里去就是离开，“相去甚远”指彼此隔开、距离很远",
                        "example": "《岳阳楼记》：则有去国怀乡（离开国都）。",
                        "tags": "古汉语, 古今异义",
                        "tip": "古文表“去往某地”通常用“之、适、往、如”。",
                    },
                    {
                        "term": "理",
                        "reading": "lǐ",
                        "origin_meaning": "《说文》：治玉也。玉匠顺着玉石天然纹理雕琢剖开",
                        "modern_meaning": "事物的规律条理、道理、管理（如物理/理解）",
                        "mnemonic": "顺着一块璞玉的自然纹路下刀，才叫“有理”、合乎规矩",
                        "example": "《韩非子》：玉之未理者为璞。",
                        "tags": "古汉语, 说文",
                        "tip": "王旁（玉字旁）其实来自“玉”！理解、条理全都源于玉纹。",
                    },
                ],
            },
            {
                "packId": "lv3-history-1",
                "title": "史书高频：职官与礼制典故",
                "goal": "读《史记》《资治通鉴》不卡壳",
                "items": [
                    {
                        "term": "尚书",
                        "reading": "shàng shū",
                        "origin_meaning": "秦置，本为少府属下“掌管宫中奏章文书”的官（尚：掌管）",
                        "modern_meaning": "汉魏后升格为总理政务的中枢重臣，隋唐为六部最高长官",
                        "mnemonic": "“尚”不是姓也不是尊称，在职官中读如“掌管”（如尚衣、尚食）",
                        "example": "唐设吏户礼兵刑工六部尚书。",
                        "tags": "文史, 职官",
                        "tip": "去查「尚书」可直接查看《中国历代职官词典》历代沿革。",
                    },
                    {
                        "term": "折桂",
                        "reading": "zhé guì",
                        "origin_meaning": "晋代郤诜自喻考中贤良第一“犹桂林之一枝，昆山之片玉”",
                        "modern_meaning": "比喻科举高中状元进士，或现代比赛夺得冠军（蟾宫折桂）",
                        "mnemonic": "爬到月亮广寒宫把桂花枝折下来，代指榜首荣耀",
                        "example": "十年寒窗，今朝终于一举折桂。",
                        "tags": "典故, 文史",
                        "tip": "可尝试在搜索框切「全文出处检索」搜 `赤壁赋`、`韩愈`。",
                    },
                ],
            },
        ],
    },
    {
        "id": "lv4",
        "short": "Lv.4 字源考据",
        "title": "汉字基因 · 说文康熙与声旁字族",
        "audience": "文字学兴趣 / 词源树串记 / 高阶研究",
        "summary": "优先置顶《汉字基因字典》《说文解字》《康熙字典》，按声旁与右文（声旁兼表义）规律一次串通一串同源字！",
        "priorityDicts": ["汉字基因字典", "说文解字", "康熙字典", "汉语大词典", "古汉语常用字字典"],
        "speechRate": 1.0,
        "dailyPacks": [
            {
                "packId": "lv4-family-fu",
                "title": "同声旁字族串学：「甫」与辅展",
                "goal": "看懂声旁核心意象，一次记住七个同源汉字",
                "items": [
                    {
                        "term": "甫",
                        "reading": "fǔ",
                        "origin_meaning": "甲骨文像手（又）扶田里禾苗展开之形（“辅”与“铺”的源头字）",
                        "modern_meaning": "刚、才（年甫弱冠）；男子美称",
                        "mnemonic": "手护苗干就是“甫”，加车为辅、加手为捕、加口为哺",
                        "example": "惊魂甫定 / 乃甫。",
                        "tags": "字源, 字族",
                        "tip": "进入「甫」详情页可看到整条「甫字族」7字一键串查！",
                    },
                    {
                        "term": "辅",
                        "reading": "fǔ",
                        "origin_meaning": "战车两旁防止车箱倾覆的夹木（辅车相依）",
                        "modern_meaning": "从旁协助、辅助",
                        "mnemonic": "车（车旁）+ 甫（扶护）= 车轮两旁的护栏，引申为助手",
                        "example": "辅车相依，唇亡齿寒。",
                        "tags": "字源, 字族",
                        "tip": "注意成语“辅车相依”读 fǔ chē / jū，指面颊骨与牙床相互依存。",
                    },
                    {
                        "term": "哺",
                        "reading": "bǔ",
                        "origin_meaning": "口中嚼碎食物一口口喂给幼子（甫含护育展养意）",
                        "modern_meaning": "喂食、养育（哺乳、反哺）",
                        "mnemonic": "口（吃喝）+ 甫（照料）= 喂奶喂食",
                        "example": "乌鸦反哺 / 哺育。",
                        "tags": "字源, 字族",
                        "tip": "韵母虽从 fǔ 变 bǔ，声母 f/b 属于古代“轻重唇音通转”（古无轻唇音）。",
                    },
                ],
            },
            {
                "packId": "lv4-family-qing",
                "title": "右文说经典：「青」主纯洁精粹",
                "goal": "领会宋代沈括“右文说”——声旁也携带字义基因",
                "items": [
                    {
                        "term": "青",
                        "reading": "qīng",
                        "origin_meaning": "《说文》东方色也，上生（草木）下丹（纯净矿物）",
                        "modern_meaning": "绿/蓝/深黑的植物本色；年轻；精纯",
                        "mnemonic": "凡从“青”得声之字，水之清、天之晴、米之精、言之请，皆有纯正清明之义",
                        "example": "青出于蓝而胜于蓝。",
                        "tags": "字源, 字族",
                        "tip": "点击词条下方「青字族」即可顺藤摸瓜串学 7 个同源字。",
                    },
                    {
                        "term": "精",
                        "reading": "jīng",
                        "origin_meaning": "米字旁 + 青（纯洁）：反复舂捣筛去粗糠后最纯净的上等白米",
                        "modern_meaning": "纯粹提炼的部分、高妙细微、精力（精密、精益求精）",
                        "mnemonic": "米粒里挑出来“纯青澄澈”没有杂质的，就是精品、精华",
                        "example": "食不厌精，脍不厌细。",
                        "tags": "字源, 字族",
                        "tip": "与“粗”（不纯的米）形成最直观字源对举。",
                    },
                ],
            },
        ],
    },
]

_LEVEL_MAP = {lvl["id"]: lvl for lvl in GUIDED_LEVELS}


def get_guided_bundle(level_id: str = "lv2") -> dict[str, Any]:
    lvl = _LEVEL_MAP.get(level_id) or _LEVEL_MAP["lv2"]
    return {
        "activeLevel": lvl["id"],
        "levels": [
            {
                "id": item["id"],
                "short": item["short"],
                "title": item["title"],
                "audience": item["audience"],
                "summary": item["summary"],
                "priorityDicts": item["priorityDicts"],
                "speechRate": item["speechRate"],
            }
            for item in GUIDED_LEVELS
        ],
        "current": lvl,
        "wordFamilies": WORD_FAMILIES,
    }


def get_word_family(query: str, query_simp: str = "") -> dict[str, Any] | None:
    for candidate in (query.strip(), query_simp.strip()):
        if not candidate:
            continue
        if len(candidate) == 1 and candidate in _CHAR_TO_FAMILY:
            return _CHAR_TO_FAMILY[candidate]
    return None
