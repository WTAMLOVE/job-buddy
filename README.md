# JobBuddy

在 BOSS 直聘网页版核对岗位、选择简历、生成推荐、简短、技术三版招呼语，并提供匹配点和缺口供核实。用户编辑后复制并手动发送。

## 项目结构

- `frontend/` — Vue 3 和 Vite 管理页，提供简历、AI 模型和提示词管理。
- `userscript/` — Tampermonkey 脚本，读取当前岗位并辅助生成招呼语。
- `server/` — FastAPI 后端。`main.py` 为启动入口，`app/main.py` 组装应用，`app/api/v1` 定义接口，`app/schemas` 校验数据，`app/services` 处理业务，`app/core` 管理配置和数据库。
- `examples/` — 初始配置和资料模板。实际运行数据保存在 `data/`。

## 启动服务与简历管理页

Fedora Linux 下使用 uv 管理 Python 3.12（由 `.python-version` 指定），使用 fnm 管理 Node.js 22.12+，使用 pnpm 11 安装前端依赖。首次在项目根目录执行

```bash
uv venv
uv pip install --python .venv/bin/python -r server/requirements.txt
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend build
./service.sh backend run
```

打开 [简历管理](http://127.0.0.1:18765/) 新建、重命名、编辑、预览或删除 Markdown 简历。Ctrl+S 或 ⌘S 保存。页面与油猴共用 data/profiles，保存后重新打开油猴面板即可刷新列表。删除文件后历史记录仍保留。

点击「上传简历」选择 UTF-8 编码的 .md 或 .markdown 文件，文件名和正文会导入新建简历编辑区。核对或编辑后点击「保存简历」，即可在管理页和油猴中使用。已有同名简历时请修改名称后再保存。

个人版无需登录或配对。服务运行在远端时，在浏览器所在电脑执行 `ssh -N -L 18765:127.0.0.1:18765 用户名@服务器地址` 并保持连接。也可在可信网络中通过服务器 IP 直接访问，油猴需设置实际后端地址。

开发时可另开终端执行 `./service.sh frontend run`，Vite 会将 /api 代理到后端。生产构建输出到 frontend/dist，首次构建后重启 FastAPI 即可托管页面。接口文档见 [Swagger UI](http://127.0.0.1:18765/docs)。

## 监听地址与端口

分别编辑 `frontend/.env` 和 `server/.env`。新检出项目可从同目录的 `.env.example` 复制，缺少配置时使用以下默认值。环境变量优先于文件。

| 文件 | 变量 | 默认值 |
|---|---|---|
| frontend/.env | FRONTEND_HOST | 0.0.0.0 |
| frontend/.env | FRONTEND_PORT | 5173 |
| frontend/.env | BACKEND_URL | http://127.0.0.1:18765 |
| server/.env | BACKEND_HOST | 0.0.0.0 |
| server/.env | BACKEND_PORT | 18765 |

Vue 通过相对路径 /api/v1 请求。Vite 开发服务读取 frontend/.env 中的 BACKEND_URL，将 API 请求转发到后端。前端监听地址、后端监听地址和代理目标分别配置，前端无需读取后端目录。修改配置后重启相应服务。

使用 0.0.0.0 或 :: 时服务监听所有对应网络接口，应用无需登录，仅在可信网络使用。油猴菜单中的「设置后端地址」可填写浏览器能够访问的前端代理地址或 FastAPI 地址。前后端独立部署时填写前端代理地址，管理页和 API 均可通过该地址访问。

## 前后端独立部署

浏览器始终通过前端站点访问 API，前端服务负责代理，后端无需配置跨域访问。

- 同一机器开发使用 BACKEND_URL=http://127.0.0.1:18765。
- 同一 Docker 网络中，假设后端服务名是 backend，使用 BACKEND_URL=http://backend:18765。
- 不同服务器使用后端的内网 IP、DNS 名称或 HTTPS 地址，例如 BACKEND_URL=http://192.168.1.20:18765。

生产部署执行 `pnpm --dir frontend build`，将 frontend/dist 的内容部署到 Nginx 的 /usr/share/nginx/html。使用 [frontend/nginx.conf.template](frontend/nginx.conf.template) 生成 Nginx 站点配置，启动时从前端运行环境替换 FRONTEND_HOST、FRONTEND_PORT 和 BACKEND_URL。BACKEND_URL 填写完整的 HTTP(S) 源地址，省略末尾斜杠及路径，确保 /api 请求原样转发。

```bash
# 在前端容器中设置以下环境变量（示例为同一 Docker 网络）
export FRONTEND_HOST=0.0.0.0 FRONTEND_PORT=80
export BACKEND_URL=http://backend:18765
envsubst '${FRONTEND_HOST} ${FRONTEND_PORT} ${BACKEND_URL}' \
  < nginx.conf.template > /etc/nginx/conf.d/default.conf
nginx -g 'daemon off;'
```

后端容器包含 server、examples，并将 data 目录挂载到持久存储，使用 Python 启动 server/main.py。通过后端环境变量配置 BACKEND_HOST=0.0.0.0 和 BACKEND_PORT=18765。前后端分别启动即可，代理目标可通过运行时环境变量更换，无需重新构建 Vue。

同机使用时，原有 FastAPI 托管 frontend/dist 的方式仍可使用，API 和管理页由同一个服务提供。

## Linux 开发服务管理

安装上面的 Python 和前端依赖后，在仓库根目录执行以下命令。脚本使用 Bash、flock、curl 和 Linux /proc，前端直接运行 Vite，支持热更新。

```bash
./service.sh all start
./service.sh all status
./service.sh all logs
./service.sh frontend restart
./service.sh backend restart
./service.sh all stop
```

第一个参数可选 `frontend`、`backend` 或 `all`，均支持上述五种操作。默认开发页面位于 http://127.0.0.1:5173/，后端位于 http://127.0.0.1:18765/。`all start` 和 `all status` 还会通过 Vite 代理检查后端健康接口。服务未运行或检查失败时，`status` 返回非零退出码。

`./service.sh backend run` 和 `./service.sh frontend run` 分别在前台运行，按 Ctrl+C 停止。后端优先使用根目录的 .venv，其次使用 server/.venv。

`start` 在后台启动服务，进程信息和日志保存在 `.run/`，`logs` 显示最近 60 行。`status`、`stop` 和 `restart` 仅管理后台进程。若已用上面的命令手动启动后端，可单独执行 `./service.sh frontend start`。远端开发时可在 SSH 命令中追加 `-L 5173:127.0.0.1:5173` 转发开发页面。

## 配置简历与油猴脚本

`./service.sh backend run` 在前台启动 FastAPI，默认监听 0.0.0.0:18765，按 Ctrl+C 停止。首次启动自动复制 examples 中的模板到 data，已有同名文件不会被覆盖。修改配置后重启，资料和规则每次生成时读取。

1. 编辑 data/profiles/default.md，删除模板首行，填写脱敏简历、自我介绍和真实项目经历。可新增其他 UTF-8 Markdown 文件，每份都是独立完整资料。表达偏好写入 data/rules.md。
2. 在 Tampermonkey 新建脚本，完整粘贴 [job-buddy.user.js](userscript/job-buddy.user.js) 并保存。打开或刷新 https://www.zhipin.com/ 的岗位页面。
3. 旧版脚本请重新安装。通过油猴菜单的「设置后端地址」或面板的「服务地址」填写浏览器可访问的 JobBuddy 地址。默认 http://127.0.0.1:18765，远端服务填写服务器 IP 或前端代理地址。直接连接无需配对。打开油猴菜单，选择「管理简历」可直接进入管理页。
4. 点击「AI 打招呼」或 Alt+G 打开面板。每次打开会读取当前简历、可用模型及默认设置，也可点击「刷新配置」。核对职位、公司、描述、简历、AI 模型和思考级别，缺少内容时手动粘贴。点击「生成三版」，确认事实后复制。页面解析依赖网站结构，切换岗位后如果没有刷新，请点「重读岗位」。
5. 切岗会停止展示上一岗位的任务，后台可能继续生成并缓存。再次提交相同内容可取回结果。重新生成会绕过已有缓存。多个页面提交相同任务会共享执行，取消会影响共享者，已发出的请求仍可能计费。

生成接口为 `POST /api/v1/generations`，客户端通过 `GET /api/v1/tasks/{task_id}` 查询任务，通过 `DELETE /api/v1/tasks/{task_id}` 取消任务。简历管理接口位于 `/api/v1/profiles`，更新和删除时校验内容版本，避免多个窗口造成数据覆盖。

## 提示词管理

Vue 页面顶部的「提示词管理」可编辑两份配置：

- 生成提示词（data/prompt.md），定义招呼语目标、措辞、字数和三种风格。
- 表达偏好（data/rules.md），补充个人表达习惯和经历侧重点。

支持分别保存、恢复默认草稿和快捷键 Ctrl+S。固定的 JSON 字段及真实性要求显示在页面底部，确保油猴能继续读取三版结果。保存后下一次生成会自动使用新内容，无须重启服务。生成缓存包含提示词和表达偏好，因此修改后不会命中旧提示词的结果。

## AI 模型管理

在管理页面打开「AI 模型管理」标签。完整设计见 [多服务商模型管理方案](docs/ai-model-management.md)。

- 服务商可以同时启用 Codex CLI、DeepSeek 和多个 OpenAI 兼容 API。支持新增、编辑、删除、测试连接和刷新模型。
- 模型列表可手动添加、编辑、禁用或设置思考级别。点击「保存默认配置」保存全局默认模型与思考级别。
- Codex 和 API 模型目录在后端 SQLite 持久化缓存。首次进入可点击「刷新模型」获取目录，后续只有手动刷新或测试连接才访问上游模型列表。刷新失败保留旧缓存。
- 油猴打开面板时读取默认配置，可临时切换模型和思考级别。「刷新配置」读取后端已有缓存，不启动 Codex 或请求上游 API。
- 首次运行会从原 data/config.toml 迁移已有引擎设置。后续通过管理页修改模型与服务商，原 timeout_seconds 仍从 TOML 文件读取。配置修改立即影响后续任务，已提交任务保留原选择。

### Codex CLI

安装支持 [非交互调用](https://developers.openai.com/codex/noninteractive/) 的 Codex CLI 并通过 ChatGPT 账号登录，确保启动服务的用户可通过 PATH 找到 codex。可先在管理页点击「刷新模型」，从发现的模型和思考级别中设置默认。初始「Codex 默认模型」使用 CLI 默认设置。普通生成通过 codex exec 执行，发现模型时短暂启动 app-server。模型目录不等于额度或账号授权验证，生成失败会显示错误。

### DeepSeek 或其他兼容 API

在模型管理页添加或启用服务商。DeepSeek 类型使用其模型列表元数据和思考模式参数；其他兼容服务可填写模型 ID 及可用思考级别。

例如 DeepSeek 的 API Base URL 为 https://api.deepseek.com，API Key 环境变量填写 DEEPSEEK_API_KEY。密钥从后端进程环境读取，可以在 Bash 中输入后启动服务。

```bash
read -rsp 'DeepSeek API Key: ' api_key
echo
DEEPSEEK_API_KEY="$api_key" ./service.sh backend run
unset api_key
```

API Base URL 填到版本前缀为止，例如 https://api.openai.com/v1。仅使用可信 HTTPS 地址，回环地址允许 HTTP。兼容服务支持 GET /models 时可刷新模型；否则可手动添加。若不支持 JSON 输出参数，可关闭 JSON 输出模式，生成结果仍须符合 JSON 结构。API 使用独立计费，模型失败时会显示错误，用户可自行切换。WorkBuddy 暂未实现。

### 开发测试

```bash
PYTHONPATH=server .venv/bin/python -m unittest discover -s server/tests -v
pnpm --dir frontend build
node --check userscript/job-buddy.user.js
```

## 数据与限制

- 资料、偏好和岗位文本会发送给所选模型服务。不要放入联系方式、客户秘密或凭证。只读沙箱无法保证隔离所有本机信息。请仅在可信电脑上运行。
- data/history.db 保存岗位标识、标题、简历名称、服务商、模型、思考级别、时间、生成结果以及模型配置和目录缓存，可能包含个人信息。删除数据库也会清除模型管理配置。data/ 整体被 Git 忽略。
- 服务仅支持单进程。超时范围 1 至 300 秒，最多同时保留 10 个未完成任务，串行生成。历史接口 GET /api/v1/history?job_id=... 返回最近 20 条。
- 真实 BOSS 直聘页面、在线模型生成效果和套餐扣费仍需实际使用验证。
