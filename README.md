# longrun-worker

面向 **ARM64 + Docker + 美东时区** 的长期运行 Python Worker 模板。  
你只需要做两件事：

- 改配置：`.env` + `src/longrun_app/settings.py`
- 改业务：`src/longrun_app/worker.py`

---

## 适用范围

- 开发环境：`macOS`（Apple Silicon，arm64）
- 生产环境：Oracle Ubuntu 24.04（arm64）
- 运行方式：Docker Compose
- 时区：`America/New_York`
- 通知：Bark + Telegram（已封装）

---

## 快速认知（先看这个）

- 入口：`src/longrun_app/main.py`
- 业务骨架：`src/longrun_app/worker.py`
- 配置模型：`src/longrun_app/settings.py`
- 通知封装：`src/longrun_app/notifiers/`

---

## 1) MacOS 开发模式

本模式用于：改代码、调试逻辑、验证通知。

### Step 1. 准备环境

```bash
cd longrun-worker
python3.12 --version
cp .env.example .env
```

如果没有 Python 3.12（或 3.11+）：

```bash
brew install python@3.12
```

### Step 2. 创建虚拟环境并安装

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -U pip setuptools wheel
pip install -e .
```

### Step 3. 只改这两个位置

- **配置**：`src/longrun_app/settings.py`（新增配置字段）
- **业务**：`src/longrun_app/worker.py`（把示例 `run_cycle()` 改成你的逻辑）

### Step 4. 运行与观察

```bash
longrun-worker
```

停止：`Ctrl + C`（触发优雅退出）。

### Step 5. 验证通知（可选）

在 `.env` 填写：

```bash
BARK_DEVICE_KEY=你的key
TELEGRAM_BOT_TOKEN=123456:abc
TELEGRAM_CHAT_ID=123456789
```

然后运行，观察日志或收到心跳消息。

### Step 6. 依赖管理（开发阶段常用）

依赖都写在 `pyproject.toml` 的 `[project].dependencies`，例如：

```toml
dependencies = [
  "httpx>=0.27,<1",
  "pydantic-settings>=2.0,<3",
]
```

常用命令：

```bash
# 按 pyproject 重新安装
pip install -U -e .

# 临时安装一个包（正式使用请写回 pyproject.toml）
pip install "redis>=5.0"

# 卸载
pip uninstall redis
```

---

## 2) Oracle 部署模式（Ubuntu ARM64 + Docker）

本模式用于：长期运行、自动重启、可运维。

### Step 1. 服务器前置检查

```bash
uname -m
docker --version
docker compose version
```

`uname -m` 应为 `aarch64`。

### Step 2. 上传代码并准备配置

将项目放到服务器目录（示例 `/opt/longrun-worker`），然后：

```bash
cd /opt/longrun-worker
cp .env.example .env
```

编辑 `.env`，至少确认：

- `POLL_INTERVAL_SECONDS`
- `TZ=America/New_York`
- Bark/Telegram 密钥（需要通知时）

### Step 3. 构建与启动

```bash
docker compose up -d --build
```

### Step 4. 运行巡检

```bash
docker compose ps
docker compose logs -f longrun-worker
docker compose exec longrun-worker date
```

你应看到：

- 容器状态 `Up`
- 持续 tick 日志
- 时区为美东（EST/EDT）

### Step 5. 更新发布

代码更新后：

```bash
docker compose up -d --build
```

如果改了依赖且想确保干净重建：

```bash
docker compose build --no-cache
docker compose up -d
```

### Step 6. 停止与回滚

```bash
docker compose down
```

回滚建议：保留上一个稳定版本目录或镜像 tag，出问题时切回旧版本再 `up -d`。

---

## 配置项清单

| 环境变量                  | 默认值             | 说明                                    |
| ------------------------- | ------------------ | --------------------------------------- |
| `TZ`                      | `America/New_York` | 容器时区                                |
| `POLL_INTERVAL_SECONDS`   | `30`               | 主循环间隔（秒）                        |
| `LOG_JSON`                | `false`            | `true` 时输出 JSON 行日志               |
| `HEARTBEAT_EVERY_N_TICKS` | `10`               | 每 N 轮发一次心跳；`0` 关闭             |
| `BARK_DEVICE_KEY`         | 空                 | Bark key，空则禁用 Bark                 |
| `TELEGRAM_BOT_TOKEN`      | 空                 | Telegram bot token                      |
| `TELEGRAM_CHAT_ID`        | 空                 | Telegram chat id（需与 token 同时配置） |

---

## 通知渠道说明

### Bark

- 官方文档：[https://bark.day.app/](https://bark.day.app/)
- 在 `.env` 填 `BARK_DEVICE_KEY`
- 模板用官方 `https://api.day.app/push` JSON 接口

### Telegram

- 用 `@BotFather` 创建 bot 拿 token
- 用 `getUpdates` 或辅助 bot 获取 `chat_id`
- 在 `.env` 填 `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`

---

## 项目结构

```text
longrun-worker/
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
├── .env.example
└── src/longrun_app/
    ├── main.py
    ├── settings.py
    ├── worker.py
    ├── signals.py
    ├── logging_setup.py
    └── notifiers/
```

---

## 常见问题

**Q: 为什么固定 ARM64？**  
A: 避免跨架构带来的兼容与性能问题，与你的 Mac 和 Oracle 环境一致。

**Q: 日志在哪里看？**  
A: `docker compose logs -f longrun-worker`。

**Q: 容器访问外网失败怎么办？**  
A: 检查服务器网络策略/代理设置；必要时在 compose 增加 `HTTP_PROXY`/`HTTPS_PROXY`。

---

## 许可

模板代码可自由用于你的项目；Bark/Telegram 依各自服务条款使用。
