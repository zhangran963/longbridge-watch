# longrun-worker

长期运行的 Python **Worker 模板**：**仅考虑 linux/arm64**（Apple Silicon 与 Oracle Ampere 等）、**默认美东时间（`America/New_York`）**、**Docker 托管**；内置 **Bark** 与 **Telegram** 通知（已分层封装）。你只需改 **配置** 与 **业务代码** 即可启动一个新项目。

---

## 你将得到什么

| 能力 | 说明 |
|------|------|
| 主循环 + 可中断 sleep | `main.py` 中轮询间隔可配置，收到 `SIGTERM` 会尽快退出 |
| 配置与代码分离 | `pydantic-settings` + 环境变量 / `.env`（勿把真实密钥提交到 git） |
| 日志 | 默认人类可读；`LOG_JSON=true` 时一行一条 JSON，便于采集 |
| 通知封装 | 业务只依赖 `NotificationService` + `NotificationPayload`，不直接写 Bark/Telegram HTTP |
| 示例业务 | `worker.py` 中演示 tick 与周期性心跳通知 |

---

## 环境假设（请务必对齐）

- **CPU 架构**：开发与生产均为 **ARM64**（`linux/arm64`）。本仓库的 `Dockerfile` / `docker-compose.yml` 已固定平台；**不在此模板范围内**支持 x86_64 或跨架构 QEMU（若需要可自行去掉 `platform` 并改用 `buildx`）。
- **操作系统**：开发 **macOS**；生产 **Ubuntu 24.04**（或其他可装 Docker 的 Linux ARM 机器）。
- **时区**：镜像与 Compose 默认 **`America/New_York`**（美东）。日志时间戳以容器内 TZ 为准。

---

## 五分钟上手（Docker）

### 1. 准备配置

```bash
cd longrun-worker
cp .env.example .env
```

编辑 `.env`：至少确认 `POLL_INTERVAL_SECONDS`；若要推送，填写 `BARK_DEVICE_KEY` 和/或 `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`（见下文「通知渠道配置」）。

### 2. 构建并后台运行

```bash
docker compose up -d --build
```

### 3. 看日志

```bash
docker compose logs -f longrun-worker
```

### 4. 更新代码后重新部署

```bash
docker compose up -d --build
```

### 5. 停止

```bash
docker compose down
```

---

## 如何把它变成「你的」新项目

建议按顺序做，改动面最小。

### A. 改项目元数据（可选但推荐）

1. 修改 `pyproject.toml` 里 `[project]` 的 `name`、`description`。
2. 将目录 `longrun-worker` 重命名为你的仓库名（与 Docker 镜像名无关，仅便于识别）。
3. 在 `docker-compose.yml` 里把服务名、`image:` 改成你的命名（例如 `my-screener:0.1`）。

### B. 改配置

1. 在 `src/longrun_app/settings.py` 的 `Settings` 中增加字段（API 地址、路径、阈值等）。
2. 在 `.env.example` 中用 **大写 + 下划线** 增加同名环境变量说明；你自己的 `.env` 里填写真实值。
3. 在本文档「配置项说明」一节补充一行说明（方便以后运维）。

### C. 改业务逻辑（核心）

1. 打开 **`src/longrun_app/worker.py`**。
2. 保留 `build_worker(settings, notify)` 作为装配入口（`main.py` 已依赖它）：可把 `ExampleWorker` 换成你的类，或改为调用你的模块。
3. 在「每一轮」逻辑里完成你的 I/O（HTTP、数据库、券商 API 等）。
4. 需要推送时：

```python
from longrun_app.notifiers import NotificationPayload

self.notify.broadcast(
    NotificationPayload(title="简短标题", body="可写多行或摘要"),
)
```

不要在新业务里直接 `httpx.post` 到 Bark/Telegram；若需新渠道，在 `src/longrun_app/notifiers/` 下新增实现，并在 `NotificationService.from_settings` 中注册。

### D. 扩展新通知渠道（封装约定）

1. 新建 `src/longrun_app/notifiers/foo.py`，实现带 `name` 属性与 `send(self, payload: NotificationPayload) -> None` 的类（与 `BarkNotifier` 同样模式）。
2. 在 `notifiers/manager.py` 的 `NotificationService.from_settings` 里根据 `Settings` 决定是否加入列表。
3. 单渠道内部错误：**捕获并打日志**，避免一条渠道失败拖垮主循环（本模板中 Bark/Telegram 已按此处理）。

---

## 配置项说明

| 环境变量 | 默认值 | 含义 |
|----------|--------|------|
| `TZ` | `America/New_York` | 容器时区（Dockerfile / compose 已设） |
| `POLL_INTERVAL_SECONDS` | `30` | 主循环间隔（秒） |
| `LOG_JSON` | `false` | `true` 时 stdout 为 JSON 行 |
| `HEARTBEAT_EVERY_N_TICKS` | `10` | 示例业务每 N 轮发一次心跳；`0` 关闭 |
| `BARK_DEVICE_KEY` | 空 | Bark device key，空则禁用 |
| `TELEGRAM_BOT_TOKEN` | 空 | Telegram Bot Token，空则禁用 |
| `TELEGRAM_CHAT_ID` | 空 | 与 Token 同时配置才启用 Telegram |

敏感项只放在服务器上的 `.env` 或编排系统的 secret 中，**不要**打进镜像、**不要**提交 git。

---

## 通知渠道配置

### Bark

1. iOS 安装 [Bark](https://apps.apple.com/app/bark-customed-notifications/id1403753865)。
2. 打开 App 复制 **设备密钥（device key）**。
3. 写入 `.env`：`BARK_DEVICE_KEY=你的密钥`。  
   官方文档：<https://bark.day.app/>

本模板使用官方 JSON 接口 `https://api.day.app/push`；若你使用**自建 Bark 服务器**，需要改代码中的 URL 或后续自行增加 `BARK_BASE_URL` 配置项（当前模板未内置）。

### Telegram

1. 在 Telegram 找 **@BotFather** 创建 bot，拿到 **HTTP API Token**。
2. 获取 **chat_id**：可与 bot 先任意发一条消息，再访问  
   `https://api.telegram.org/bot<TOKEN>/getUpdates`  
   在返回 JSON 里找到 `message.chat.id`；或使用常用辅助 bot（自行搜索「Telegram get chat id」）。
3. `.env` 中设置：

```bash
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=你的数字ID
```

消息使用 HTML 子集格式化（标题加粗）；发送失败会写日志，不中断主循环。

---

## 本地开发（macOS，不经过 Docker）

用于快速改业务、打日志调试。

**Python 版本**：本模板要求 **`>=3.11`**（与 `Dockerfile` 中 3.12 一致）。若 `python3 --version` 低于 3.11，请先安装新版本（例如 Homebrew：`brew install python@3.12`），再用该解释器创建虚拟环境：

```bash
cd longrun-worker
python3.12 -m venv .venv   # 或你已安装的 3.11+
source .venv/bin/activate
pip install -U pip setuptools wheel
pip install -e .
cp .env.example .env
# 编辑 .env 后：
longrun-worker
```

按 `Ctrl+C` 发送 `SIGINT`，与容器内 `docker compose stop` 发出的 `SIGTERM` 一样会走优雅退出路径。

---

## 目录结构说明

```text
longrun-worker/
├── docker-compose.yml    # ARM64 + restart 策略 + env_file
├── Dockerfile            # ARM64 基础镜像 + TZ/时区包
├── pyproject.toml        # 包名、依赖、控制台入口 longrun-worker
├── .env.example          # 可复制为 .env
├── README.md
└── src/longrun_app/
    ├── main.py           # 进程入口：日志、信号、循环
    ├── settings.py       # 配置模型
    ├── signals.py
    ├── logging_setup.py
    ├── worker.py         # ★ 示例业务：主要改这里
    └── notifiers/        # ★ Bark / Telegram 与聚合封装
        ├── base.py
        ├── bark.py
        ├── telegram.py
        └── manager.py    # NotificationService
```

---

## 常见问题

**Q：为什么强制 `platform: linux/arm64`？**  
A：按你的要求「仅考虑 arm64」，避免在 x86 机器上误拉错架构或 silent 用 qemu 拖慢；若你确认目标环境全是 ARM，这样最省心。

**Q：日志在哪里？**  
A：全部走 **stdout/stderr**，由 Docker 收集；用 `docker compose logs` 查看。

**Q：如何确认容器内已是美东时间？**  
A：`docker compose exec longrun-worker date` 应显示 `EST`/`EDT` 等美东本地时间（随夏令时变化）。

**Q：容器访问外网 API 失败？**  
A：与模板无关但常见：宿主需代理/WARP 时，容器默认不走宿主代理；需在 compose 中配置 `HTTP_PROXY`/`HTTPS_PROXY` 或使用侧车代理，视你的网络架构而定。

---

## 许可

模板代码可按你项目需要自由修改使用；Bark、Telegram 各自遵循其服务条款。
