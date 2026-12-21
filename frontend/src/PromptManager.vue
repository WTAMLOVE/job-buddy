<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { RefreshCw, RotateCcw, Save } from 'lucide-vue-next'
import { api } from './api'

const props = defineProps({ active: Boolean })
const documents = ref(null)
const drafts = ref({ system: '', rules: '' })
const selected = ref('system')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const current = computed(() => documents.value?.[selected.value])
const changed = kind => !!documents.value && drafts.value[kind] !== documents.value[kind].content
const dirty = computed(() => changed('system') || changed('rules'))
const canSave = computed(() => changed(selected.value) && !busy.value &&
  (selected.value !== 'system' || drafts.value.system.trim()))

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await action()
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
}

function load() {
  if (dirty.value && !confirm('重新加载会放弃未保存的提示词修改，继续吗？')) return
  run(async () => {
    documents.value = await api('/prompts')
    drafts.value = {
      system: documents.value.system.content,
      rules: documents.value.rules.content,
    }
  })
}

function save() {
  if (!canSave.value) return
  const kind = selected.value
  run(async () => {
    const saved = await api('/prompts/' + kind, 'PUT', {
      content: drafts.value[kind],
      revision: documents.value[kind].revision,
    })
    documents.value[kind] = saved
    drafts.value[kind] = saved.content
    notice.value = '已保存，下一次生成将使用新提示词'
  })
}

function restore() {
  if (!current.value) return
  drafts.value[selected.value] = current.value.default
  notice.value = '已恢复默认草稿，保存后生效'
  error.value = ''
}

function switchDocument(kind) {
  selected.value = kind
  notice.value = ''
  error.value = ''
}

function beforeUnload(event) {
  if (dirty.value) event.preventDefault()
}

function shortcut(event) {
  if (props.active && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    save()
  }
}

onMounted(() => {
  load()
  window.addEventListener('beforeunload', beforeUnload)
  window.addEventListener('keydown', shortcut)
})
onUnmounted(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', shortcut)
})
</script>

<template>
  <main class="prompt-page">
    <div class="prompt-heading">
      <div>
        <h1>提示词管理</h1>
        <p>调整招呼语的生成要求和个人表达偏好，保存后立即用于后续生成。</p>
      </div>
      <button :disabled="busy" @click="load"><RefreshCw />重新加载</button>
    </div>

    <div class="prompt-card">
      <div class="prompt-tabs">
        <button :aria-pressed="selected === 'system'" :disabled="busy" @click="switchDocument('system')">
          生成提示词 <span v-if="changed('system')" class="unsaved">未保存</span>
        </button>
        <button :aria-pressed="selected === 'rules'" :disabled="busy" @click="switchDocument('rules')">
          表达偏好 <span v-if="changed('rules')" class="unsaved">未保存</span>
        </button>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="current">
        <label class="editor-label" for="prompt-content">{{ selected === 'system' ? '生成提示词' : '表达偏好' }}</label>
        <p class="help">{{ selected === 'system' ? '描述生成目标、措辞、字数和三种招呼语的风格。' : '补充你的个人措辞习惯、经历侧重点和希望避免的表达。' }}</p>
        <textarea id="prompt-content" v-model="drafts[selected]" :disabled="busy" maxlength="60000" spellcheck="false" />
        <div class="row editor-actions">
          <div class="editor-status">
            <span v-if="notice" role="status">{{ notice }}</span>
            <span v-else-if="busy">处理中…</span>
            <span v-else-if="changed(selected)" class="unsaved">有未保存的修改</span>
            <span v-else>已保存</span>
            <small>{{ Array.from(drafts[selected]).length }} 字</small>
          </div>
          <div class="row">
            <button :disabled="busy || drafts[selected] === current.default" @click="restore"><RotateCcw />恢复默认</button>
            <button class="primary" :disabled="!canSave" @click="save"><Save />保存提示词</button>
          </div>
        </div>
      </template>
      <p v-else-if="busy">正在加载提示词…</p>
    </div>
    <details v-if="documents" class="prompt-card">
      <summary>固定输出要求</summary>
      <pre>{{ documents.output_requirements }}</pre>
    </details>
  </main>
</template>

<style scoped>
.prompt-page { display: flex; flex-direction: column; gap: 20px; }
.prompt-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.prompt-heading h1 { font-size: 25px; }
.prompt-heading p, .help { margin: 4px 0; color: #687989; }
.prompt-card { background: white; border: 1px solid var(--line); border-radius: 14px; padding: 20px 24px; }
.prompt-tabs { display: flex; gap: 20px; border-bottom: 1px solid var(--line); margin-bottom: 18px; }
.prompt-tabs button { border-bottom: 2px solid transparent; border-radius: 0; padding: 8px 0 12px; }
.prompt-tabs [aria-pressed=true] { color: var(--accent); border-color: var(--accent); }
.editor-label { font-size: 15px; font-weight: 650; }
textarea { display: block; width: 100%; min-height: 300px; margin-top: 12px; border: 1px solid #d6dee4; border-radius: 9px; padding: 16px; resize: vertical; }
.editor-actions { margin-top: 16px; gap: 12px; flex-wrap: wrap; }
.editor-status { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; color: #687989; }
.unsaved { color: #99600d; font-size: 12px; }
summary { cursor: pointer; font-weight: 600; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; color: #586978; margin-bottom: 0; font: inherit; line-height: 1.8; }
@media(max-width:760px) {
  .prompt-card { padding: 16px; }
  .prompt-heading { align-items: start; }
  .prompt-heading h1 { font-size: 22px; }
  textarea { min-height: 260px; }
}
</style>
