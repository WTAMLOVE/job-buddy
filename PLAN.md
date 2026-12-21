# JobBuddy 个人版方案

## 交付范围
Fedora Linux 单用户。frontend/ 存放 Vue 3 简历管理页。userscript/ 存放 Tampermonkey 脚本，server/ 存放 Python FastAPI 服务。仅主动点击或 Alt+G 后读取当前可见职位，展示岗位和可编辑 JD，生成、编辑、复制，由用户检查并发送。不自动投递。页面结构变化时可手动粘贴。

## 生成流程
1. 以岗位链接或可见内容识别职位。切换时隔离面板与异步结果，防止串岗。
2. 通过配置的服务地址访问 API。GET /api/v1/health 读取引擎与资料列表，POST /api/v1/generations 创建任务，GET /api/v1/tasks/{id} 轮询，DELETE 取消。
3. 读取 data/profiles 下选定的 Markdown 资料及 data/rules.md。根据岗位、资料、规则、引擎和模型生成摘要。SQLite 本地缓存，重复任务合并，强制刷新可绕过缓存。单并发，有限队列，超时终止。
4. 一次请求返回推荐、简短、技术三版，匹配点和缺口。校验结构、长度，用户核实事实。历史按岗位保存，复制不等于发送。
5. 管理页通过 /api/v1/profiles 维护 Markdown 简历，API Key 仅由 Python 读取。JD 视为外部数据，限制长度，纯文本渲染。原始资料本地保存，生成内容涉及的资料会提交给选中的服务。

## AI 引擎
- 默认 Codex CLI，复用本机登录，独立目录、只读、临时会话、标准输入、结构化输出。需确认实际登录方式和套餐。
- 可显式切换 OpenAI 兼容 Chat Completions。自定义 base URL、model、密钥环境变量和可选 JSON 模式。DeepSeek 示例见配置。独立计费，禁止自动切换。参考 [DeepSeek](https://api-docs.deepseek.com/) 和 [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/)。
- WorkBuddy 保留适配位置，待验证授权和积分后实现。

## 服务结构

- server/main.py 保留直接启动入口，server/app/main.py 组装 FastAPI 应用、生命周期和静态页面。
- app/core 管理配置、模板初始化与 SQLite，app/api/v1 定义版本化路由，app/schemas 定义请求校验，app/services 处理简历文件、生成任务和引擎调用。
- frontend 使用 Vue 3 和 Vite。前后端可以独立部署，前端使用相对 API 路径，通过独立的 BACKEND_URL 配置指定代理目标。生产前端可由 Nginx 托管，也可与 FastAPI 同机部署。简历名称对应文件名，保存和删除时核对内容版本，避免覆盖其他窗口的修改。

## 多服务商模型管理

实现方案详见 [AI 模型管理开发方案](docs/ai-model-management.md)。
