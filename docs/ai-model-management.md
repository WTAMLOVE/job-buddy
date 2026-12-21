# AI 模型管理开发方案

## 目标

JobBuddy 支持多个服务商同时配置，每次生成可独立选择模型及其思考级别。Vue 增加 AI 模型管理标签页，油猴只需简历、模型、思考级别选择及「刷新配置」。配置仅存储在后端，浏览器通过 API 读取可用项。

## 服务商与模型

- 服务商拥有独立标识、显示名、类型、启用状态、API 地址、密钥环境变量名称、JSON 输出选项。类型支持 Codex CLI、DeepSeek 和通用 OpenAI 兼容 Chat Completions。密钥值始终从后端环境读取，接口只提供配置状态。
- 模型归属于服务商，以服务商 ID 加模型 ID 唯一标识。保存名称、启用状态、来源（自动发现或手动）、支持的思考级别及默认级别。通用 API 可手动新增模型及维护能力信息。只有启用的服务商和模型提供给油猴。
- 全局默认配置包含模型和思考级别。显式选择优先于默认。旧版请求继续使用后端默认选项。配置变更禁止无提示切换到其他服务商或付费 API；默认不可用时提示用户选择。
- 首次启动迁移原 data/config.toml 的引擎、模型和超时选项。原文件保持可读，后续模型配置由管理接口保存至现有 SQLite 数据库。启动无须访问外部模型服务。

## 模型发现与缓存

Codex 使用官方 app-server JSON-RPC 的 model/list，完成初始化、分页获取模型名称、支持的思考级别及默认级别，随后结束进程。生成仍使用 codex exec，通过 --model 和 model_reasoning_effort 选择模型。DeepSeek 使用 GET /models 查询模型及 effort 元数据，Chat Completions 使用其 thinking 和 reasoning_effort 参数。通用兼容 API 使用 GET /models 获取模型标识，思考级别由用户补充；无能力则不发送推理参数。

持久化缓存保存在 SQLite。服务启动和油猴刷新配置只读取缓存。管理页可手动刷新特定服务商和测试连接，显示上次成功时间及失败提示。刷新保留已配置的手动模型、名称和启用状态，标记已下线的自动发现模型，失败时保留上一次成功列表。重复刷新合并或拒绝，配置并发修改时避免旧刷新结果覆盖新连接配置。首次进入可主动刷新 Codex 列表，保留 CLI 默认模型作为可用入口。

参考：
- https://developers.openai.com/codex/app-server
- https://developers.openai.com/codex/config-reference
- https://api-docs.deepseek.com/zh-cn/api/list-models/
- https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/

## API

- GET/POST /api/v1/providers，PUT/DELETE /api/v1/providers/{id}
- POST /api/v1/providers/{id}/refresh 和 /test，查询上游模型或连接状态
- GET/POST /api/v1/models，PUT/DELETE /api/v1/models/{id}，GET 支持 enabled_only 参数
- GET/PUT /api/v1/settings，读取及保存全局默认模型和思考级别
- POST /api/v1/generations 新增可选 model_id、reasoning_effort。模型选择由后端校验，生成任务提交时固定实际连接与模型参数。历史和任务响应记录服务商、实际请求的模型与级别，旧历史迁移后仍可读取。
- GET /api/v1/health 继续兼容已有客户端，返回默认引擎和模型以及简历列表。

## 前端

顶部导航为简历管理、AI 模型管理。服务商表单支持新建、编辑、删除、启用、禁用、测试和刷新；显示凭证状态与刷新时间。模型表单支持手动添加、编辑名称、启用/禁用、级别及设置全局默认。油猴下拉框按服务商分组，联动显示模型支持的思考级别；不支持时隐藏选择。每次打开读取后端默认配置，当前面板可临时选择。刷新简历按钮改成刷新配置，同时加载简历、模型和默认值，不触发外部发现。服务商或模型失效时提示，避免静默切换。

## 生成与缓存

保持串行队列、任务合并、取消、历史与重新生成。缓存指纹包含真实简历、生成规则、JD、服务商连接配置、模型、思考级别及 prompt；不同模型或级别互不命中。任务排队时固定配置，避免管理页面修改正在执行任务的参数。API Key 不写入缓存或历史。Codex 继续复用登录环境，避免自动切换付费 API。

## 开发与验证

依次提交方案、后端服务及迁移、管理页、油猴及文档。利用临时数据验证模型 CRUD、默认设置、刷新缓存、旧配置迁移、选择校验、不同模型和级别缓存、并发修改、失败保留缓存、前端及油猴联通。通过模拟 CLI 和 API 验证发现与生成参数，避免消耗真实 AI 额度。
