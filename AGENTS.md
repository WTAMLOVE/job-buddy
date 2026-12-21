# JobBuddy 开发指南

JobBuddy 是个人使用的 BOSS 直聘招呼语助手。用户在油猴面板核对岗位、选择简历、生成并复制文案，最后手动发送。

## 回复与上下文

- 默认简短回复，仅提供结论、必要的修改说明、验证结果和需要用户处理的问题。避免重复描述、过程复述和额外建议。仅在用户明确要求详细解释或进一步追问时展开。
- 搜索和读取文件时遵循根目录 `.gitignore` 和已有的 `.ignore`，优先使用 `rg`。默认跳过依赖、构建产物、缓存、日志、运行数据和本地配置；仅在当前任务确实需要时定向读取相关文件，避免输出无关内容或凭证。

## 环境

- 开发环境为 Fedora Linux。Python 由 uv 管理，仓库根目录的 `.python-version` 指定 3.12，服务优先使用根目录 `.venv/bin/python`，其次使用 `uv sync --project server --locked` 创建的 `server/.venv/bin/python`。
- Node.js 由 fnm 管理，使用 Node.js 22.12 以上版本和 pnpm 11。提交依赖变更时同步更新 frontend/pnpm-lock.yaml。
- Go 由 gvm 管理。需要排查默认环境时查看 ~/.bashrc 和 ~/.bashrc.d/，避免输出凭证。

## 项目约定

- ./service.sh backend run 在前台启动 server/main.py。server/app/main.py 组装 FastAPI 应用。路由放在 api/v1，校验模型放在 schemas，业务逻辑放在 services，配置和数据库放在 core。
- frontend 使用 Vue 3 和 Vite。前端使用相对路径 /api/v1，开发时由 Vite 代理，独立部署时通过 Nginx 模板代理，代理目标使用 frontend/.env 的 BACKEND_URL。也支持 FastAPI 直接托管 frontend/dist。
- userscript/job-buddy.user.js 默认直接访问 127.0.0.1:18765，可通过油猴菜单修改。调整接口时检查 Vue 页面和油猴脚本两个调用方。
- 个人版无需鉴权，服务默认监听 0.0.0.0，通过可信网络访问。前后端监听配置分别使用 frontend/.env 和 server/.env，修改后重启服务。后端采用单进程，任务队列和去重状态保存在进程内。
- data/profiles 下的 Markdown 简历由管理页和生成服务共享。保留已有资料、配置和历史记录。示例放在 examples，避免将个人资料、密钥、日志或运行文件提交到 Git。

## 敏感信息保护

- 按可公开 GitHub 仓库的标准开发。禁止提交真实 API Key、访问令牌、密码、私钥、Cookie、认证配置、个人简历和联系方式、真实岗位及生成历史、私人服务器地址和其他个人数据。
- 真实配置和凭证使用本地 `.env`、进程环境变量或 `data/` 等已忽略的路径。版本库中的 `.env.example`、`examples/`、文档和测试数据仅使用空值、虚构内容、公开服务地址和通用占位符。前端代码及油猴脚本不得包含服务端密钥。
- 新增本地配置、凭证或运行数据文件时同步检查 `.gitignore`，使用 `git check-ignore` 验证。禁止强制添加敏感文件，也不要将敏感值写入提交说明、测试输出或日志。
- 每次提交前检查新增文件和完整暂存差异，重点检查凭证、个人数据及本地路径。发现敏感信息时先停止提交并妥善移除。如果已进入提交历史，告知用户并在公开仓库前处理历史，已泄露的凭证需要撤销或轮换。不得擅自重写历史。
- 发布到公开仓库前检查所有拟推送分支、标签的提交历史及作者和提交者身份信息。如需隐藏私人邮箱，使用 GitHub 提供的 noreply 邮箱进行后续提交，并与用户确认已有历史的处理方式。

## 开发与验证

首次准备环境时在仓库根目录执行

```bash
uv venv
uv pip install --python .venv/bin/python -r server/requirements.txt
pnpm --dir frontend install --frozen-lockfile
```

使用 `./service.sh all status` 查看已有服务。将 all 替换为 frontend 或 backend 可单独管理。使用 start、restart、stop 和 logs 启动、重启、停止和查看日志。验证结束后清理本次启动的服务，保留用户原有进程。

- 修改服务或代理后，执行 `./service.sh all start` 和 `./service.sh all status`。对比前后端实际配置端口上 /api/v1/health 的响应，确认代理联通。
- 修改 Vue 页面后执行 `pnpm --dir frontend build`，修改油猴脚本后执行 `node --check userscript/job-buddy.user.js`。
- 测试简历写入和删除时使用临时资料。联通检查使用只读接口，避免消耗模型额度。
- 按开发关键节点分别提交。提交前检查 `git status --short` 和 `git diff --cached --check`，仅暂存本次任务涉及的改动。
