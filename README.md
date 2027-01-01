# Click · 咔哒

面向情侣的私密空间微信小程序全栈项目:把照片、日记、心情、纪念日、愿望、足迹和财务记录集中在一个轻量共享空间,沉淀属于两个人的关系档案。前端 uni-app(微信小程序 / H5),后端 FastAPI + MySQL + Redis,Docker Compose + Nginx 部署。

## 功能概览

- **账户与关系**:微信登录、账号密码登录、绑定邮箱验证码登录;昵称/头像/性别/生日维护;情侣绑定码建共享空间,数据以情侣关系隔离;可解除配对并清理共享数据。
- **共同记录**:首页相识天数与近期动态;每日心情;纪念日与倒计时;共同愿望;时光胶囊(延迟开启);地图足迹。
- **相册与日记**:共同照片上传、合集与封面、批量移动/删除、缩略图;情侣日记(文字 + 最多 9 张照片、点赞、评论)。
- **财务**:共同消费记录与自定义分摊、月度预算与统计;共同基金(充值/提现/流水);恋爱罚单。
- **恋爱月刊**:按月汇总各类数据,由 DeepSeek 生成月度回顾(未开启胶囊不进入生成;自动生成接口需 `INTERNAL_API_TOKEN` 鉴权)。

## 技术栈

- 前端:Vue 3 · TypeScript · uni-app 3 · Vite · Pinia · Sass · uview-plus · Iconify
- 后端:Python 3.12 · FastAPI · SQLAlchemy 2 · Pydantic · Alembic · MySQL 8 · Redis 7 · JWT(HS256)
- 部署:Docker Compose · Nginx

## 项目结构

```text
.
├── backend/            # FastAPI:main.py 入口、auth.py、models/、schemas/、routers/、services/、alembic/、tests/
├── frontend/miniapp/   # uni-app:src/api、components、pages、stores、styles、static
├── docs/               # API、部署和安全文档
├── nginx/              # Nginx 配置
├── docker-compose.yml
└── .env.example
```

后端路由按业务领域拆分(公共前缀 `/api`):`auth`、`couple`、`anniversary`、`photo`、`collection`、`diary`、`mood`、`wish`、`message`、`capsule`、`footprint`、`fund`、`transaction`、`penalty`、`magazine`。接口经 JWT 取当前用户,再以情侣关系校验数据范围;模型 UUID 主键,`couple_id` 关联共享空间。

## 环境配置

不要提交真实环境文件。复制模板后填写:

```bash
cp backend/.env.example backend/.env   # 后端本地配置
cp .env.example .env                   # Docker Compose 配置
```

必填/重要变量:`DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`(足够长且随机)、`CORS_ORIGINS`、`WECHAT_APPID` / `WECHAT_SECRET`、`MYSQL_ROOT_PASSWORD`(Compose 无默认值)。按需:`DEEPSEEK_API_KEY`(月刊)、`SMTP_*`(邮箱验证码)、`INTERNAL_API_TOKEN`(≥16 位,未配置则内部接口禁用)、`APP_ENV`、`DEV_MODE`(仅开发环境生效)、`UPLOAD_DIR` / `UPLOAD_BASE_URL`、`JWT_EXPIRE_DAYS`、`TRUST_PROXY_HEADERS`、`DEBUG_MODE`。生产密钥经服务器环境变量或机密管理注入,不写入代码库。

## 本地运行

后端(依赖 MySQL 与 Redis,先配好 `backend/.env`):

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

健康检查 `GET http://localhost:8000/api/health`;`DEBUG_MODE=true` 时文档在 `http://localhost:8000/docs`。

前端:

```bash
cd frontend/miniapp
npm ci
npm run dev:h5          # H5 开发
npm run dev:mp-weixin   # 微信小程序开发(用微信开发者工具打开编译目录)
```

前端 API 地址在 `src/utils/request.ts`,本地联调时改为可访问的后端地址并配好跨域。

数据库迁移:`cd backend && alembic upgrade head`;新建迁移 `alembic revision --autogenerate -m "..."`(执行前备份生产库并检查生成内容)。

测试:`cd backend && pytest`(内存 SQLite + fakeredis,不依赖本机 MySQL/Redis;CI 自动跑测试与 `pip-audit`)。

## Docker 部署

```bash
cp .env.example .env    # 编辑填写生产配置
docker compose up -d --build
docker compose exec app alembic upgrade head
docker compose ps
```

服务:`mysql`(业务数据)、`redis`(缓存/验证码)、`app`(FastAPI,仅容器内网暴露,非 root 运行)、`nginx`(反向代理与上传文件静态服务)。生产确认 HTTPS 终止、`X-Forwarded-Proto` 转发、上传目录权限(已有 `upload_data` 卷升级前属主改 uid 10001)、数据库备份与容器健康状态。部署脚本只支持 SSH 密钥登录,远程 sudo 需显式 `DEPLOY_USE_SUDO=true`。

## 隐私与安全

- **数据外发**:生成恋爱月刊时,当月私密数据(昵称、心情、日记节选、纪念日、愿望、账单统计、罚单、基金、足迹、**已开启**胶囊节选)会发送给 DeepSeek;未开启胶囊仅统计数量。部署者应在隐私政策中明示;不需要时可不配 `DEEPSEEK_API_KEY` 禁用月刊。
- 所有共享接口校验当前用户与情侣关系,防跨空间访问;生产启用 HTTPS 并限制 CORS。
- 上传图片经 Pillow 验证真实内容、重编码去 EXIF、文件名随机化;目前仍经公开静态 URL 访问(链接泄露即可查看),签名 URL 为后续改造项。
- 验证码只发绑定邮箱;配对码确认、密码登录、验证码发送均有限频(含 IP 维度)。
- `.env`、数据库文件、构建产物不提交;密钥定期轮换。

## 相关文档

- [API 接口文档](./docs/API文档.md)
- [部署指南](./docs/DEPLOY.md)
- [安全检查记录](./docs/API安全防护分析.md)
- [前端开发说明](./frontend/mini-program-plan.md)

## 许可证

本项目遵循仓库中的 [LICENSE](./LICENSE) 文件。
