# 架构骨架图

## 系统上下文

```mermaid
flowchart TB
    subgraph clients [客户访问层]
        WEB[Web 工作台<br/>web/static]
        API_CLIENT[第三方 API 调用方]
    end

    subgraph gateway [入口层]
        NGINX[Nginx :8080]
    end

    subgraph services [服务层]
        FASTAPI[FastAPI api :8780]
        WORKER[design_worker]
    end

    subgraph domain [领域模块]
        RET[AssetRetriever<br/>检索选用]
        IDX[AssetIndexer<br/>素材入库]
        TASK[DesignTaskService<br/>任务编排]
        COMP[DesignComposer<br/>套版出图]
    end

    subgraph data [数据层]
        QD[(Qdrant)]
        SQL[(SQLite / PostgreSQL)]
        LIB[(assets_library)]
        OUT[(outputs)]
    end

    WEB --> NGINX
    API_CLIENT --> NGINX
    NGINX --> FASTAPI
    FASTAPI --> RET
    FASTAPI --> TASK
    WORKER --> TASK
    IDX --> QD
    IDX --> SQL
    RET --> QD
    RET --> SQL
    TASK --> RET
    TASK --> COMP
    COMP --> OUT
    LIB --> IDX
    RET --> LIB
```

## 设计成图时序

```mermaid
sequenceDiagram
    participant C as 客户
    participant W as Web / API
    participant T as DesignTaskService
    participant R as AssetRetriever
    participant P as DesignComposer
    participant S as 存储

    C->>W: POST /api/v1/design/generate
    W->>T: create_task
    W-->>C: task_id
    T->>R: search 背景 / 主题 / 字体
    R-->>T: Top-K 素材
    T->>P: compose
    P->>S: 写入 outputs/{task_id}/design.png
    T-->>W: status=done
    C->>W: GET /api/v1/design/{task_id}
    W-->>C: preview_url + download_url
```

## 模块依赖

```mermaid
flowchart LR
    main[src/main.py]
    api[src/api/v1]
    assets[src/assets]
    design[src/design]
    db[src/db]

    main --> api
    api --> design
    api --> assets
    design --> assets
    design --> db
    api --> db
    assets --> db
```

## 素材库目录约定

```
assets_library/
├── images/                 # jpg/png/webp → CLIP 向量
├── fonts/
│   ├── commercial/         # license=commercial
│   └── personal/           # license=internal
└── themes/{slug}/
    ├── theme.json          # 结构化主题
    └── preview.png         # 主题预览（可选）
```
