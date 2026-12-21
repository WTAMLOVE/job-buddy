<script setup>
import { computed, onMounted, ref } from 'vue'
import { Plus, RefreshCw, PencilLine, Trash2, Save, Plug } from 'lucide-vue-next'
import { modelApi } from './models'

const providers = ref([])
const models = ref([])
const settings = ref({ model_id: null, reasoning_effort: null })
const providerForm = ref(null)
const modelForm = ref(null)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const filter = ref('')
const defaultModels = computed(() => models.value.filter(m => m.enabled && m.available && m.provider_enabled))
const defaultModel = computed(() => defaultModels.value.find(m => m.id === settings.value.model_id))
const visibleModels = computed(() => models.value.filter(m => !filter.value || m.provider_id === filter.value))

async function load() {
  const [p, m, s] = await Promise.all([modelApi('/providers'), modelApi('/models'), modelApi('/settings')])
  providers.value = p
  models.value = m
  settings.value = s
}

async function run(action, reload = true) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await action()
    if (reload) await load()
  } catch (err) {
    error.value = err.message
    if (reload) {
      try { await load() } catch { /* preserve original error */ }
    }
  } finally {
    busy.value = false
  }
}

function editProvider(item) {
  modelForm.value = null
  providerForm.value = item ? {
    id: item.id, name: item.name, kind: item.kind, enabled: item.enabled,
    base_url: item.base_url, key_env: item.key_env, json_mode: item.json_mode,
  } : { name: '', kind: 'openai', enabled: true, base_url: '', key_env: '', json_mode: true }
}

function saveProvider() {
  const { id, ...body } = providerForm.value
  run(async () => {
    await modelApi(id ? '/providers/' + id : '/providers', id ? 'PUT' : 'POST', body)
    providerForm.value = null
    notice.value = '服务商已保存'
  })
}

function removeProvider(item) {
  if (!confirm('删除服务商「' + item.name + '」及其模型配置？')) return
  run(async () => {
    await modelApi('/providers/' + item.id, 'DELETE')
    if (filter.value === item.id) filter.value = ''
    providerForm.value = null
    notice.value = '服务商已删除'
  })
}

function queryProvider(item, action) {
  run(async () => {
    const info = await modelApi('/providers/' + item.id + '/' + action, 'POST')
    notice.value = (action === 'refresh' ? '刷新成功' : '连接成功') + '，发现 ' + info.count + ' 个模型'
  })
}

function editModel(item) {
  providerForm.value = null
  modelForm.value = item ? {
    id: item.id, provider_id: item.provider_id, model: item.model, name: item.name,
    enabled: item.enabled, effortText: item.efforts.join(', '), default_effort: item.default_effort,
  } : { provider_id: filter.value || providers.value[0]?.id || '', model: '', name: '',
    enabled: true, effortText: '', default_effort: null }
}

const formEfforts = computed(() => [...new Set((modelForm.value?.effortText || '').split(/[,，]/).map(s => s.trim()).filter(Boolean))])

function saveModel() {
  const { id, provider_id, model, name, enabled, default_effort } = modelForm.value
  const efforts = formEfforts.value
  const body = { name, enabled, efforts, default_effort: efforts.includes(default_effort) ? default_effort : null }
  if (!id) Object.assign(body, { provider_id, model })
  run(async () => {
    await modelApi(id ? '/models/' + encodeURIComponent(id) : '/models', id ? 'PUT' : 'POST', body)
    modelForm.value = null
    notice.value = '模型已保存'
  })
}

function removeModel(item) {
  if (!confirm('删除模型「' + item.name + '」？')) return
  run(async () => {
    await modelApi('/models/' + encodeURIComponent(item.id), 'DELETE')
    modelForm.value = null
    notice.value = '模型已删除'
  })
}

function saveDefaults() {
  run(async () => {
    await modelApi('/settings', 'PUT', settings.value)
    notice.value = '默认模型已保存'
  })
}

function timeText(value) {
  return value ? new Date(value * 1000).toLocaleString('zh-CN') : '尚未刷新'
}

onMounted(() => run(load, false))
</script>

<template>
  <main class="model-page">
    <div class="model-heading">
      <div><h1>AI 模型管理</h1><p>配置服务商、可用模型和默认思考级别。</p></div>
      <button :disabled="busy" @click="run(load, false)"><RefreshCw />刷新配置</button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>

    <div class="model-card default-card">
      <h2>默认模型</h2>
      <form class="default-form" @submit.prevent="saveDefaults">
        <label>模型
          <select v-model="settings.model_id" aria-label="默认模型" :disabled="busy" @change="settings.reasoning_effort = defaultModel?.default_effort ?? null">
            <option :value="null">未设置</option>
            <option v-for="m in defaultModels" :key="m.id" :value="m.id">{{ m.provider_name }} · {{ m.name }}</option>
          </select>
        </label>
        <label>思考级别
          <select v-model="settings.reasoning_effort" aria-label="默认思考级别" :disabled="busy || !defaultModel?.efforts.length">
            <option :value="null">模型默认</option>
            <option v-for="level in defaultModel?.efforts" :key="level" :value="level">{{ level }}</option>
          </select>
        </label>
        <button class="primary" :disabled="busy"><Save />保存默认配置</button>
      </form>
    </div>

    <div class="model-card">
      <div class="row"><h2>AI 服务商</h2><button class="new" :disabled="busy" @click="editProvider(null)"><Plus />新增服务商</button></div>
      <div v-if="providerForm" class="config-form">
        <form @submit.prevent="saveProvider">
          <h3>{{ providerForm.id ? '编辑服务商' : '新增服务商' }}</h3>
          <div class="fields">
            <label>名称<input v-model="providerForm.name" required maxlength="80"></label>
            <label>类型
              <select v-model="providerForm.kind" :disabled="!!providerForm.id">
                <option value="codex">Codex CLI</option><option value="deepseek">DeepSeek</option><option value="openai">OpenAI 兼容 API</option>
              </select>
            </label>
            <template v-if="providerForm.kind !== 'codex'">
              <label>API Base URL<input v-model="providerForm.base_url" required placeholder="https://api.example.com/v1"></label>
              <label>API Key 环境变量<input v-model="providerForm.key_env" required placeholder="DEEPSEEK_API_KEY"></label>
              <label class="checkbox"><input v-model="providerForm.json_mode" type="checkbox">JSON 输出模式</label>
            </template>
            <label class="checkbox"><input v-model="providerForm.enabled" type="checkbox">启用服务商</label>
          </div>
          <div class="form-actions">
            <button type="button" :disabled="busy" @click="providerForm = null">取消</button>
            <button class="primary" :disabled="busy"><Save />保存服务商</button>
          </div>
        </form>
      </div>
      <div v-for="p in providers" :key="p.id" class="provider-row">
        <div class="provider-info">
          <strong>{{ p.name }}</strong>
          <small>{{ p.kind === 'codex' ? 'Codex CLI · ' : p.base_url ? p.base_url + ' · ' : '' }}{{ p.credential_ready ? (p.kind === 'codex' ? 'CLI 可用' : '密钥已配置') : '未检测到凭证或 CLI' }} · {{ p.enabled ? '已启用' : '已禁用' }}</small>
          <small>最近刷新 {{ timeText(p.refreshed_at) }}</small>
          <small v-if="p.refresh_error" class="failure">{{ p.refresh_error }}</small>
        </div>
        <div class="row row-actions">
          <button :disabled="busy" @click="queryProvider(p, 'test')"><Plug />测试连接</button>
          <button :disabled="busy" @click="queryProvider(p, 'refresh')"><RefreshCw />刷新模型</button>
          <button :disabled="busy" @click="editProvider(p)"><PencilLine />编辑</button>
          <button class="delete" :disabled="busy" @click="removeProvider(p)"><Trash2 />删除</button>
        </div>
      </div>
      <p v-if="!providers.length">暂无服务商</p>
    </div>

    <div class="model-card">
      <div class="row"><h2>模型列表</h2><button class="new" :disabled="busy || !providers.length" @click="editModel(null)"><Plus />手动添加模型</button></div>
      <label class="filter">服务商
        <select v-model="filter"><option value="">全部</option><option v-for="p in providers" :key="p.id" :value="p.id">{{ p.name }}</option></select>
      </label>
      <div v-if="modelForm" class="config-form">
        <form @submit.prevent="saveModel">
          <h3>{{ modelForm.id ? '编辑模型' : '添加模型' }}</h3>
          <div class="fields">
            <label>服务商<select v-model="modelForm.provider_id" required :disabled="!!modelForm.id"><option v-for="p in providers" :key="p.id" :value="p.id">{{ p.name }}</option></select></label>
            <label>模型 ID<input v-model="modelForm.model" :required="!modelForm.id" :disabled="!!modelForm.id" placeholder="服务商提供的模型标识"></label>
            <label>显示名称<input v-model="modelForm.name" required maxlength="100"></label>
            <label>支持的思考级别<input v-model="modelForm.effortText" placeholder="low, medium, high"></label>
            <label>默认思考级别<select v-model="modelForm.default_effort"><option :value="null">模型默认</option><option v-for="level in formEfforts" :key="level" :value="level">{{ level }}</option></select></label>
            <label class="checkbox"><input v-model="modelForm.enabled" type="checkbox">启用模型</label>
          </div>
          <div class="form-actions"><button type="button" :disabled="busy" @click="modelForm = null">取消</button><button class="primary" :disabled="busy"><Save />保存模型</button></div>
        </form>
      </div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>模型</th><th>服务商</th><th>思考级别</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="m in visibleModels" :key="m.id">
              <td><strong>{{ m.name }}</strong><small>{{ m.model || 'CLI 默认' }}</small></td>
              <td>{{ m.provider_name }}</td>
              <td>{{ m.efforts.join(' / ') || '模型默认' }}<small v-if="m.default_effort">默认 {{ m.default_effort }}</small></td>
              <td>{{ !m.available ? '已下线' : m.enabled && m.provider_enabled ? '已启用' : '已禁用' }}<small v-if="m.id === settings.model_id">默认模型</small></td>
              <td><div class="row row-actions"><button :disabled="busy" @click="editModel(m)"><PencilLine />编辑</button><button class="delete" :disabled="busy" @click="removeModel(m)"><Trash2 />删除</button></div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!visibleModels.length">暂无模型，请刷新服务商模型列表或手动添加。</p>
    </div>
  </main>
</template>

<style scoped>
.model-page { display: flex; flex-direction: column; gap: 20px; }
.model-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.model-heading h1 { font-size: 25px; }
.model-heading p { color: #687989; margin: 3px 0; }
.model-card { background: white; border: 1px solid var(--line); border-radius: 14px; padding: 20px 24px; }
h2 { margin: 0; font-size: 17px; }
h3 { margin: 0 0 12px; font-size: 15px; }
.default-form, .fields { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 14px; margin-top: 15px; }
.default-form { grid-template-columns: minmax(0,2fr) minmax(0,1fr) auto; align-items: end; }
label { display: grid; gap: 5px; color: #536270; font-size: 13px; }
input, select { min-width: 0; width: 100%; padding: 9px 10px; border: 1px solid #d6dee4; border-radius: 7px; color: #202d38; background: white; font: inherit; }
.checkbox { display: inline-flex; align-items: center; justify-self: start; gap: 8px; cursor: pointer; }
.checkbox input { flex: 0 0 auto; width: 16px; height: 16px; margin: 0; padding: 0; accent-color: var(--accent); cursor: pointer; }
.config-form { margin-top: 15px; border: 1px solid var(--line); padding: 16px; border-radius: 9px; background: #f7f9fa; }
.form-actions { display: flex; justify-content: end; gap: 8px; margin-top: 16px; }
.provider-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 15px 0; border-bottom: 1px solid var(--line); }
.provider-row:last-child { border-bottom: none; padding-bottom: 0; }
.provider-info { min-width: 0; overflow-wrap: anywhere; }
small { display: block; }
.row-actions { flex-wrap: wrap; justify-content: start; }
.row-actions button { font-size: 13px; padding: 6px 8px; }
.failure { color: #b33838; }
.filter { max-width: 260px; margin: 12px 0; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; text-align: left; }
th, td { padding: 12px; border-bottom: 1px solid var(--line); vertical-align: middle; }
th { color: #647482; font-size: 13px; }
td { min-width: 100px; overflow-wrap: anywhere; }
@media(max-width:760px) { .model-card { padding: 15px; } .default-form, .fields { grid-template-columns: 1fr; } .provider-row { align-items: start; flex-direction: column; } }
</style>
