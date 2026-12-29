# HanYuDict · 汉语字典深度研习站

专为碎片时间汉语精读、字源梳理与古今词义演变设计的**零广告双端 Web 应用**。收录 **28 部**汉语核心辞书（共 **1,240,170 条**词条），配合 **「造字本义 / 出处 → 现代义 + 记忆联想」** SM-2 间隔重复研习微卡片系统。

## 核心能力

- **全量 28 部汉语辞书 + 简繁穿透互搜**：涵盖《汉语大词典》《现代汉语词典》《超级新华字典》《汉语辞海》《说文解字》《康熙字典》《汉字基因字典》《古汉语常用字字典》《高级汉语成语词典》《历代职官》《中国地名由来》《本草纲目》等，输入简体或繁体自动交叉命中。
- **单字字元卡片 + 五笔画交互检字**：内置 20,901 个单字拼音、注音、部首、总笔画、笔顺号、Unicode / GBK / 郑码元数据；遇到生僻字可通过交互式五笔画键盘（`1 一 / 2 丨 / 3 丿 / 4 丶 / 5 乙`）按书写顺序反查。
- **SQLite FTS5 全文出处检索**：毫秒级跨 124 万词条反查古籍篇名、诗句、作者或典故引语。
- **汉语研习微卡片 (`HanCards`)**：支持 SM-2 间隔重复复习、一键从辞书填入本义/例句、批量粘贴笔记与 Markdown 表格制卡、自动补全拼音、批量加标签/重置待复习，以及 JSON / Markdown 无损冷备份。
- **普通话女声 / 男声自然朗读**：后端集成 `edge-tts`（`XiaoxiaoNeural` / `YunxiNeural`），失败时自动回退浏览器 `Web Speech API`。

## 架构设计

- **只读辞书存储（SQLite + FTS5）**：Docker 多阶段构建时由 `data/*.jsonl.gz` 分片种子直接编译生成 `data/hanyu_dict.db`（B-Tree + `zh_head_fts` 分词 + `zh_body_fts` Trigram 索引），容器启动零预热等待。
- **动态研习卡片存储（PostgreSQL / SQLite）**：优先连接 DeployVera 托管 PostgreSQL (`DATABASE_URL`) 持久化 `han_cards` 与复习进度，本地无 `DATABASE_URL` 时自动回退 `data/local_cards.db`。

## 本地构建与运行

### 1. 环境准备

```bash
pip install -r requirements.txt
```

### 2. 从 `.ld2` 生成种子并编译只读辞书库

```bash
python scripts/build_zh_seed.py --ld2-dir "D:\antigravity\MyDict\Dict" --out-dir ./data
python scripts/compile_zh_db.py --seed-dir ./data --out ./data/hanyu_dict.db
```

### 3. 本地启动服务

```bash
uvicorn main:app --host 0.0.0.0 --port 3000
```

访问 `http://127.0.0.1:3000`。

## 环境变量说明

| 变量名 | 必填 | 说明 |
| --- | --- | --- |
| `PORT` | 否 | 服务监听端口，默认 `3000` |
| `DATABASE_URL` | 线上建议 | DeployVera 托管 PostgreSQL 连接串；未配置时使用本地 SQLite |
| `APP_PASSWORD` | 否 | 单密码访问锁（配置后需登录才可查词或读写卡片） |
| `HANYU_DB_PATH` | 否 | 只读辞书 `.db` 路径，默认 `./data/hanyu_dict.db` |
| `EDGE_TTS_ENABLED` | 否 | 是否启用服务端 `edge-tts`，默认 `true` |

## 部署（DeployVera + 自定义域名）

1. 仓库根目录提供多阶段 `Dockerfile`，构建阶段自动执行 `scripts/compile_zh_db.py` 将 `data/*.jsonl.gz` 编译为 `/app/data/hanyu_dict.db` 并清理中间构建依赖。
2. 在 DeployVera 选择 Dockerfile 构建模式，服务端口设为 `3000`，关联托管 PostgreSQL（自动注入 `DATABASE_URL`）。
3. 绑定自定义域名 `hanyu.zhoujing.eu.org`（按 DeployVera 域名验证提示配置 Cloudflare DNS `TXT` + `CNAME`）。
