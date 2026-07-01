# Design Asset Studio

素材检索 + 设计图生成平台（项目骨架）。

面向场景：本地图片 / 字体 / 主题库 → 向量检索选用 → 套版出图 → API / Web 对外开放。

---

## 部署结构

```
                         客户浏览器 / 第三方系统
                                    │
                                    ▼
                          ┌─────────────────┐
                          │  Nginx :8080    │  HTTPS（生产环境）
                          │  静态 Web UI    │
                          │  /api → 反代    │
                          └────────┬────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              ▼                    ▼                    ▼
       web/static/           FastAPI :8780        /files 成品图
       index.html            /api/v1/*           outputs/
              │                    │
              │         ┌──────────┴──────────┐
              │         ▼                     ▼
              │    AssetRetriever        DesignTaskService
              │    (检索)                 (任务编排)
              │         │                     │
              │    ┌────┴────┐           DesignComposer
              │    ▼         ▼           (套版出图)
              │ Qdrant   SQLite
              │ :6333    assets_meta.db
              │
              └── assets_library/  ← 你的图片、字体、主题
                     ├── images/
                     ├── fonts/
                     └── themes/
```

### Docker Compose 服务

| 服务 | 端口 | 职责 |
|------|------|------|
| `nginx` | 8080 | 前端 + API 反向代理 |
| `api` | 8780 | FastAPI 主服务 |
| `worker` | — | 异步设计任务（可选，与 API 内置 BackgroundTasks 二选一） |
| `qdrant` | 6333 | 向量检索 |
| `redis` | 6379 | 任务队列（后续扩展） |
| `minio` | 9000/9001 | 对象存储（后续扩展） |

---

## 目录结构

```
design-asset-studio/
├── assets_library/          # 素材库根目录
│   ├── images/
│   ├── fonts/commercial/
│   └── themes/{name}/theme.json
├── deploy/nginx.conf
├── docker-compose.yml
├── config.yaml
├── scripts/init_db.py       # 初始化演示 tenant
├── src/
│   ├── main.py              # FastAPI 入口
│   ├── api/v1/              # REST API
│   ├── assets/              # 入库、检索、embedding
│   ├── design/              # 任务编排、合成出图
│   ├── db/                  # SQLAlchemy 模型
│   └── workers/             # 独立 worker
├── web/static/index.html    # 设计工作台（骨架 UI）
└── outputs/                 # 生成成品（运行时创建）
```

---

## 快速开始

### 1. 环境准备

```bash
cd design-asset-studio
cp .env.example .env
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
pip install Pillow            # 可选，用于真实预览图
```

### 2. 放入素材并索引

```bash
# 复制主题示例
copy assets_library\themes\dark-neon\theme.json.example assets_library\themes\dark-neon\theme.json

# 扫描入库（Qdrant 未启动时会降级为 SQLite 检索）
python -m src.assets.cli index

# 试搜
python -m src.assets.cli search "暗色霓虹竖版" --type theme
```

### 3. 启动服务

```bash
python scripts/init_db.py
python start.py
```

浏览器打开 http://localhost:8780

- 演示 API Key：`demo-key-change-me`

### 4. Docker 全栈

```bash
docker compose up -d
```

- Web + API（经 Nginx）：http://localhost:8080
- API 直连：http://localhost:8780
- MinIO Console：http://localhost:9001

---

## API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| POST | `/api/v1/assets/search` | 检索素材 |
| POST | `/api/v1/assets/upload` | 上传素材（TODO） |
| POST | `/api/v1/design/generate` | 提交设计成图任务 |
| GET | `/api/v1/design/{task_id}` | 查询任务 / 获取下载链接 |

### 生成设计图示例

```bash
curl -X POST http://localhost:8780/api/v1/design/generate \
  -H "Content-Type: application/json" \
  -H "X-API-Key: demo-key-change-me" \
  -d "{\"title\":\"夏季促销\",\"subtitle\":\"全场五折\",\"size\":\"1080x1920\",\"style_prompt\":\"清新明亮\"}"
```

---

## 客户访问路径

1. 打开 `https://你的域名/`（Web 工作台）
2. 输入 API Key → 填写标题 / 尺寸 / 风格
3. 点击「生成设计图」→ 轮询任务状态
4. 预览 & 下载 PNG

B 端客户也可直接调用 `/api/v1/design/generate`，无需 Web UI。

---

## 后续实现清单

- [ ] 真实 CLIP / bge embedding（替换 skeleton hash 向量）
- [ ] Pillow 完整排版：背景 + 主题色 + 字体渲染
- [ ] 检索未命中 → 外部生图 API 兜底
- [ ] 上传素材 → 自动 index
- [ ] 多 tenant 隔离 + 配额计费
- [ ] Redis 队列替代 BackgroundTasks
- [ ] MinIO 存储成品 + CDN

---

## 与 viral-clone-agent 的关系

本项目专注 **静态设计图**（封面 / 海报 / 分镜图）；`viral-clone-agent` 专注 **视频 pipeline**。  
两者可共用同一套 `assets_library` 与 Qdrant 索引。
