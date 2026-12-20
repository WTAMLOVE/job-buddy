# JobBuddy

在 BOSS 直聘网页版核对岗位、选择简历、生成三版招呼语，编辑后复制。工具不会自动发送。设计和后续范围见 [PLAN.md](PLAN.md)。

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
4. 点击「AI 打招呼」或 Alt+G 打开面板。每次打开会读取当前简历列表，也可点击「刷新简历」。核对职位、公司、描述和简历，缺少内容时手动粘贴。点击「生成三版」，确认事实后复制。页面解析依赖网站结构，切换岗位后如果没有刷新，请点「重读岗位」。
5. 切岗会停止展示上一岗位的任务，后台可能继续生成并缓存。再次提交相同内容可取回结果。重新生成会绕过已有缓存。多个页面提交相同任务会共享执行，取消会影响共享者，已发出的请求仍可能计费。

## 选择引擎

### Codex（默认）

安装支持 [非交互调用](https://developers.openai.com/codex/noninteractive/) 的 Codex CLI 并通过 ChatGPT 账号登录，确保启动服务的用户可通过 PATH 找到 codex。检查 codex login status 确认登录方式。程序使用独立临时目录、只读沙箱、--ignore-user-config、--ephemeral、--output-schema 和 --skip-git-repo-check。若提示失败，检查 CLI 版本对这些参数的支持、账号权限和额度。面板展示配置，不代表账号或额度已验证。codex_model 留空使用 CLI 默认模型。

### DeepSeek 或其他兼容服务（独立计费）

编辑 data/config.toml，保留顶层字段在 [openai] 之前。以下配置也可以替换整个文件。

```toml
provider = "openai"
timeout_seconds = 100
codex_model = ""

[openai]
base_url = "https://api.deepseek.com"
model = "deepseek-flash"
key_env = "DEEPSEEK_API_KEY"
json_mode = true
```

在 Bash 中输入密钥后启动服务。输入时隐藏密钥，变量仅传给本次启动的进程。

```bash
read -rsp 'DeepSeek API Key: ' api_key
echo
DEEPSEEK_API_KEY="$api_key" ./service.sh backend run
unset api_key
```

其他服务同时修改 base_url、model 和 key_env。地址填到版本前缀为止，例如 https://api.openai.com/v1，服务会追加 /chat/completions。key_env 填专用环境变量名称，切换服务时务必检查地址与密钥归属。仅使用可信 HTTPS 地址，回环地址允许 HTTP。不支持 response_format 的服务设 json_mode = false，仍需模型返回合法 JSON。不会自动重试或切换引擎。WorkBuddy 适配尚未实现。

## 数据与限制

- 资料、偏好和岗位文本会发送给所选模型服务。不要放入联系方式、客户秘密或凭证。只读沙箱无法保证隔离所有本机信息。请仅在可信电脑上运行。
- data/history.db 明文保存岗位标识、标题、简历名称、引擎、时间和生成结果，可能包含个人信息。停止服务后可删除该文件清空历史与缓存。data/ 整体被 Git 忽略。
- 服务仅支持单进程。超时范围 1 至 300 秒，最多同时保留 10 个未完成任务，串行生成。历史接口 GET /api/v1/history?job_id=... 返回最近 20 条。
- 尚未实机验证网页选择器、Codex CLI、模型响应、套餐扣费或取消行为。
