# HanYuDict · 灾备恢复与跨平台迁移手册

> **核心原则**：所有源代码与 124 万词条压缩种子均永久保存在 **GitHub (`StarGateZh/HanYuDict`)** 与本机；免费云空间（Enzonic / DeployVera）仅存放托管 PostgreSQL 中的 **个人研习卡片与复习进度**。只要手头有一份最近的 JSON 卡片备份，任何平台宕机后都能在 **5–10 分钟** 内在任意新平台或本机电脑无损拉起。

---

## 一、 资产分布清单（什么在哪里、丢了怎么办）

| 资产内容 | 当前存放位置 | 丢失风险 | 应对方式 |
| --- | --- | --- | --- |
| 全部前后端源码、图标与构建脚本 | GitHub 公开仓库 `StarGateZh/HanYuDict` + 本机 `D:\antigravity\HanYuDict` | 极低 | 随时 `git clone` 或从本机重新推送 |
| 28 部汉语辞书压缩种子（8 个 `data/*.jsonl.gz`，约 128 MB） | GitHub 仓库 `data/` + 本机 `D:\antigravity\HanYuDict\data` | 极低 | 从零编译 `hanyu_dict.db`（844 MB）仅需 3–8 分钟 |
| 灵格斯 `.ld2` 原始母盘 | 仅在本地 `D:\antigravity\MyDict\Dict\`（`.gitignore` 排除） | 中（仅本地） | 建议同步移动硬盘或加密网盘冷备 |
| **个人动态研习卡片 + SM-2 复习进度（`han_cards`）** | 云端托管 PostgreSQL（Enzonic / DeployVera 各有一份） | **高（随免费空间停服丢失）** | **定期导出 JSON + Markdown 到本地 `backups/`** |
| **平台秘钥与密码（严禁放进 GitHub！）** | 请自存于密码管理器（Bitwarden / 1Password 等） | — | 见下方「自保凭据清单」 |

### 自保凭据清单（勿写入仓库）

建议在密码管理器单独记录一条，含以下 6 项即可实现完全重装：
1. GitHub 账号与 2FA 恢复码（仓库 `StarGateZh/HanYuDict`）
2. Cloudflare 账号（管理域名 `zhoujing.eu.org` DNS 与 Workers）
3. Enzonic Cloud API Token、项目名 `hanyu-dict`、数据库名 `hanyudict-db`
4. DeployVera API Key、项目名 `hanyu-dict-654374`
5. 线上可选锁密码 `APP_PASSWORD`（若开启）与各站 `DATABASE_URL`

---

## 二、 个人研习卡片日常备份与双站互通

> 系统内置纯标准库工具 [`scripts/backup_cards.py`](./scripts/backup_cards.py)（无需额外 `pip install`），`backups/` 目录已加入 `.gitignore`，不会误传到公开仓库。

### 方式 1：命令行一键无损冷备份（推荐每周或大批量制卡后执行）

```bash
# 从 Enzonic 主站导出 JSON（完整含 SM-2 下次复习时间/间隔）+ Markdown 可读表格
python scripts/backup_cards.py --url https://hanyu2.zhoujing.eu.org --prefix hanyu2

# 也可同步备份 DeployVera 备站
python scripts/backup_cards.py --url https://hanyu.zhoujing.eu.org --prefix hanyu1

# 若开启了 APP_PASSWORD 单密码锁，追加 --password 参数
python scripts/backup_cards.py --url https://hanyu2.zhoujing.eu.org --password "<你的密码>"
```

备份自动落盘到 `backups/<prefix>-YYYYMMDD-HHMMSS.json`、`.md` 与 `*-latest.json`。

### 方式 2：网页端一键导出 / 导入

1. 打开任意站点右上角 **⚙ 设置与备份**；
2. 点击 **导出 JSON 完整备份**（保留所有卡片与复习进度）或 **导出 Markdown**；
3. 在新站点右上角 **⚙ → 导入 JSON 备份**，选择文件按「合并」或「覆盖」导入即可。

### 方式 3：命令行一键恢复到新站点 / 备站

```bash
python scripts/backup_cards.py \
  --restore backups/hanyu2-latest.json \
  --url https://你的新站点域名 \
  --mode merge
```

---

## 三、 空间宕机时的 3 条快速恢复路径

### 路径 A：本机电脑 3 分钟应急上线（断网也可用）

当所有公网平台都故障时，直接在个人电脑拉起完整 124 万词条站点：

```bash
git clone https://github.com/StarGateZh/HanYuDict.git
cd HanYuDict
pip install -r requirements.txt

# 编译只读辞书数据库（约 3-4 分钟，生成 data/hanyu_dict.db ≈ 844 MB）
python scripts/compile_zh_db.py --seed-dir data --out data/hanyu_dict.db --t2s app/t2s_map.json

# 不配置 DATABASE_URL 即自动使用本地 SQLite（data/local_cards.db）持久保存卡片
uvicorn main:app --host 0.0.0.0 --port 3000
```

浏览器访问 `http://127.0.0.1:3000`，再导入 `backups/hanyu2-latest.json` 即可继续日常复习。

---

### 路径 B：迁移到任意 Docker 主机 / VPS / 容器 PaaS（Render / Railway / Fly.io / Zeabur 等）

项目根目录自带多阶段 [`Dockerfile`](./Dockerfile)，构建阶段会自动编译 `hanyu_dict.db` 并监听 `0.0.0.0:$PORT`（默认 `3000`）：

```bash
git clone https://github.com/StarGateZh/HanYuDict.git
cd HanYuDict
docker build -t hanyudict .
```

**情况 1：新平台提供托管 PostgreSQL（推荐）**

```bash
docker run -d --name hanyudict --restart unless-stopped \
  -p 3000:3000 \
  -e PORT=3000 \
  -e DATABASE_URL="<新平台 PostgreSQL 连接串>" \
  -e ENABLE_OPENAPI_DOCS=false \
  -e APP_PASSWORD="<可选访问密码>" \
  hanyudict
```

**情况 2：无外部 PostgreSQL，使用 VPS/容器持久化卷存卡片**

```bash
docker run -d --name hanyudict --restart unless-stopped \
  -p 3000:3000 \
  -v hanyudict_cards:/app/cards \
  -e PORT=3000 \
  -e LOCAL_CARDS_DB_PATH=/app/cards/local_cards.db \
  -e ENABLE_OPENAPI_DOCS=false \
  -e APP_PASSWORD="<可选访问密码>" \
  hanyudict
```

> **资源规格建议**：编译 `hanyu_dict.db` 阶段需要约 **1 GB 内存**与 **2 GB 磁盘**；运行期仅需 **128–512 MB 内存**（容器常驻实测约 60–125 MB）。若部分免费 PaaS 构建限制 512 MB RAM，请在本机或 CI 先跑完 `compile_zh_db.py`，或改用支持 1 GB 构建内存的平台（Enzonic / DeployVera / Render / Zeabur / 自有 VPS）。

---

### 路径 C：在新 Enzonic Deploy 或 DeployVera 账号重建

- **重建到新 Enzonic 免费账号**：
  1. 新建 Managed PostgreSQL 17 数据库（`3 GB` 上限，选 `us` 或 `eu`），绑定到新项目（自动注入 `DATABASE_URL`）。
  2. 项目设置改为 **`framework = fastapi`**（Enzonic 不支持自定义 `Dockerfile`）：
     - Install Command: `pip install -r requirements.txt`
     - Build Command: `python scripts/compile_zh_db.py --seed-dir data --out data/hanyu_dict.db --t2s app/t2s_map.json && rm -f data/*.jsonl.gz`
  3. 关联 GitHub App 或上传项目 `.tgz` 包部署（代码已内置静态层兼容 `PUBLIC_DIR.is_dir()` 及无 `lifespan` 懒加载建表）。
- **重建到新 DeployVera 账号**：
  1. 关联 GitHub `StarGateZh/HanYuDict`（`main` 分支），构建方式选 **Dockerfile**，服务端口 `3000`。
  2. 创建 Managed PostgreSQL 并连接注入 `DATABASE_URL`，追加 `ENABLE_OPENAPI_DOCS=false` 即可构建上线。

---

## 四、 公网域名快速切换拓扑（Cloudflare）

| 域名 | 当前解析架构 | 上游故障时的 1 分钟切流方法 |
| --- | --- | --- |
| `hanyu2.zhoujing.eu.org` | Cloudflare DNS `CNAME` → `cname.enzonic.dev`（**灰云 DNS only**）+ TXT 验证 | 将 CNAME 改为新平台分配域名（或启用 Cloudflare Proxy 橙云 + Origin 规则指向备用机） |
| `hanyu.zhoujing.eu.org` | Cloudflare Worker `hanyudict-proxy` → `hanyu-dict-654374.apps.deployvera.com` | 在 Cloudflare Workers 修改上游目标域名或路由指向 `hanyu2` / 新部署地址 |

> [!TIP]
> 在同一浏览器/手机收藏夹同时存好 `hanyu2.zhoujing.eu.org`（主站）与 `hanyu.zhoujing.eu.org`（备站）或任意新域名，只要定期互相导入一次 JSON 备份，任意单边宕机均可在数秒内无缝切站继续使用。

---

## 五、 迁移完成后必检验收清单

新站上线并导入卡片后，用浏览器或命令行验证以下 5 项均正常即可确认恢复完成：

1. `GET /api/health` → 返回 `"ok": true`、`entryCount: 1240170`、`cardsBackend: "postgres"`（或 `"sqlite"`）
2. `GET /openapi.json` → 返回 `HTTP 404`（确认生产文档已隐藏）
3. `GET /api/zh/search?q=lanshang` → 命中 `滥觞`，响应毫秒级
4. `GET /api/cards` → 返回你的历史全部卡片及原有 `dueCount` / `interval_days`
5. `GET /favicon.svg` 与 `/favicon.ico` → 返回 `HTTP 200`
