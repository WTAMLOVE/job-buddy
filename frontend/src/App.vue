<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import MarkdownIt from 'markdown-it'
import { BriefcaseBusiness, Check, Eye, FileText, PencilLine, Plus, Save, Trash2, Upload } from 'lucide-vue-next'
import { profiles } from './profiles'
import ModelManager from './ModelManager.vue'
import PromptManager from './PromptManager.vue'

const tab = ref('profiles')
const promptOpened = ref(false)

const markdown = new MarkdownIt({ breaks: true }).disable('image')
const names = ref([])
const current = ref(null)
const name = ref('')
const content = ref('')
const preview = ref(false)
const busy = ref(false)
const error = ref('')
const fileInput = ref(null)
const dirty = computed(() => name.value !== (current.value?.name ?? '') ||
  content.value !== (current.value?.content ?? ''))
const canSave = computed(() => dirty.value && name.value.trim() && content.value.trim() && !busy.value)
const path = computed(() => '/' + encodeURIComponent(current.value?.name ?? ''))

function setProfile(profile) {
  current.value = profile
  name.value = profile?.name ?? ''
  content.value = profile?.content ?? ''
  preview.value = false
  error.value = ''
}

async function run(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
  } catch (err) {
    error.value = err instanceof TypeError ? '无法连接服务，请检查后重试' : err.message
  } finally {
    busy.value = false
  }
}

async function load(selected) {
  setProfile(selected ? await profiles('/' + encodeURIComponent(selected)) : null)
}

function select(selected) {
  if (dirty.value && !confirm('放弃当前未保存的修改？')) return
  run(() => load(selected))
}

function upload(event) {
  const file = event.target.files[0]
  event.target.value = ''
  if (!file) return
  run(async () => {
    if (!/\.(md|markdown)$/i.test(file.name)) {
      throw new Error('请选择 .md 或 .markdown 格式的文件')
    }
    if (file.size > 240003) {
      throw new Error('简历正文最多支持 60000 字，请精简后上传')
    }
    let text
    try {
      text = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    } catch {
      throw new Error('无法读取 Markdown 文件，请确认文件使用 UTF-8 编码')
    }
    if (!text.trim()) throw new Error('简历文件为空，请选择其他文件')
    if (Array.from(text).length > 60000) {
      throw new Error('简历正文最多支持 60000 字，请精简后上传')
    }
    if (dirty.value && !confirm('放弃当前未保存的修改？')) return
    setProfile(null)
    name.value = file.name.replace(/\.(md|markdown)$/i, '')
    content.value = text
  })
}

function save() {
  if (!canSave.value) return
  run(async () => {
    const input = { name: name.value.trim(), content: content.value }
    const saved = current.value
      ? await profiles(path.value, 'PUT', { ...input, revision: current.value.revision })
      : await profiles('', 'POST', input)
    setProfile(saved)
    names.value = await profiles()
  })
}

function remove() {
  if (!confirm('确认删除「' + current.value.name + '」及其未保存的修改？此操作无法撤销。')) return
  run(async () => {
    await profiles(path.value + '?revision=' + current.value.revision, 'DELETE')
    setProfile(null)
    names.value = await profiles()
    await load(names.value[0])
  })
}

function beforeUnload(event) {
  if (dirty.value) event.preventDefault()
}

function shortcut(event) {
  if (tab.value === 'profiles' && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    save()
  }
}

onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  window.addEventListener('keydown', shortcut)
  run(async () => {
    names.value = await profiles()
    await load(names.value[0])
  })
})
onUnmounted(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', shortcut)
})
</script>

<template>
  <header>
    <div class="brand"><BriefcaseBusiness />JobBuddy</div>
    <div class="app-tabs">
      <button :aria-pressed="tab === 'profiles'" @click="tab = 'profiles'">简历管理</button>
      <button :aria-pressed="tab === 'models'" @click="tab = 'models'">AI 模型管理</button>
      <button :aria-pressed="tab === 'prompts'" @click="promptOpened = true; tab = 'prompts'">提示词管理</button>
    </div>
  </header>
  <main v-show="tab === 'profiles'">
    <aside>
      <h1>我的简历 <small>{{ names.length }}</small></h1>
      <div class="row profile-actions">
        <button :disabled="busy" class="new" @click="select(null)"><Plus />新建</button>
        <button :disabled="busy" class="new" @click="fileInput.click()"><Upload />上传简历</button>
        <input ref="fileInput" type="file" accept=".md,.markdown,text/markdown" hidden @change="upload">
      </div>
      <nav>
        <button v-for="item in names" :key="item" :disabled="busy"
          :aria-current="item === current?.name" @click="select(item)">
          <FileText /><span>{{ item }}</span>
        </button>
      </nav>
    </aside>
    <section>
      <div class="row title">
        <input v-model="name" aria-label="简历名称" placeholder="输入简历名称" maxlength="80" :disabled="busy">
        <button v-if="current" class="delete" title="删除简历" aria-label="删除简历"
          :disabled="busy" @click="remove"><Trash2 /></button>
        <button class="primary" :disabled="!canSave" @click="save"><Save />保存简历</button>
      </div>
      <div class="row toolbar">
        <button :aria-pressed="!preview" @click="preview = false"><PencilLine />编辑</button>
        <button :aria-pressed="preview" @click="preview = true"><Eye />预览</button>
        <small>Markdown</small>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <article v-if="preview" v-html="markdown.render(content)" />
      <textarea v-else v-model="content" aria-label="简历正文" :disabled="busy" maxlength="60000"
        placeholder="在这里填写自我介绍、项目经历和技能，支持 Markdown 格式…" />
      <footer class="row">
        <span v-if="busy">处理中…</span>
        <span v-else-if="dirty" class="dirty">有未保存的修改</span>
        <span v-else-if="current"><Check />已保存</span>
        <span v-else>新简历</span>
        <span>{{ Array.from(content).length }} 字</span>
      </footer>
    </section>
  </main>
  <ModelManager v-if="tab === 'models'" />
  <PromptManager v-if="promptOpened" v-show="tab === 'prompts'" :active="tab === 'prompts'" />
</template>
