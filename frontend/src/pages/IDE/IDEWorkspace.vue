<template>
	<div class="flex flex-col h-full bg-surface-gray-1">
		<!-- Top Header -->
		<header class="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b bg-surface-white px-5 py-3">
			<div class="flex items-center gap-3">
				<span class="text-base font-semibold text-ink-gray-9">{{ __('IDE Workspace') }}</span>
				<div class="flex rounded-lg border bg-surface-gray-1 p-0.5 text-xs">
					<button
						type="button"
						class="px-2.5 py-1 rounded-md font-medium transition-colors"
						:class="mode === 'Independent Practice' ? 'bg-surface-white text-ink-gray-9 shadow-sm' : 'text-ink-gray-6'"
						@click="mode = 'Independent Practice'"
					>
						{{ __('Independent Practice') }}
					</button>
				</div>
				<Badge v-if="experimentName" variant="subtle" theme="blue">{{ experimentName }}</Badge>
			</div>

			<div class="flex flex-wrap items-center gap-2">
				<select
					v-model="selectedLanguage"
					@change="onLanguageChange"
					class="rounded-md border border-outline-gray-2 bg-surface-white px-2.5 py-1.5 text-xs font-medium text-ink-gray-9"
				>
					<option v-for="(meta, key) in languages" :key="key" :value="key">
						{{ meta.label || key }}
					</option>
				</select>

				<Button variant="outline" size="sm" @click="newProject">
					{{ __('New Project') }}
				</Button>
				<Button variant="outline" size="sm" :loading="saving" @click="saveProject">
					{{ __('Save') }}
				</Button>
				<Button variant="outline" size="sm" @click="downloadCurrentFile">
					{{ __('Download') }}
				</Button>
				<Button variant="outline" size="sm" @click="launchExternalIDE('vscode')">
					{{ __('Open VS Code') }}
				</Button>
				<Button variant="solid" size="sm" :loading="running" @click="runCode">
					{{ __('Run Code') }}
				</Button>
			</div>
		</header>

		<!-- Main 3-Column IDE Layout -->
		<div class="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0 overflow-hidden">
			<!-- Left Sidebar: Projects & Files -->
			<aside class="lg:col-span-3 border-r bg-surface-white p-4 overflow-y-auto space-y-4">
				<div class="space-y-2">
					<label class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('Project Title') }}</label>
					<input
						v-model="projectTitle"
						type="text"
						:placeholder="__('Untitled Project')"
						class="w-full rounded-md border border-outline-gray-2 px-2.5 py-1.5 text-xs bg-surface-white"
					/>
				</div>

				<div class="space-y-1.5">
					<div class="flex items-center justify-between">
						<span class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('Files') }}</span>
						<button type="button" class="text-xs text-ink-blue-6 hover:underline" @click="addFile">+ {{ __('Add File') }}</button>
					</div>
					<div class="space-y-1">
						<button
							v-for="fname in Object.keys(files)"
							:key="fname"
							type="button"
							class="w-full flex items-center justify-between px-2.5 py-1.5 rounded text-xs text-left"
							:class="activeFile === fname ? 'bg-surface-gray-2 font-semibold text-ink-gray-9' : 'text-ink-gray-7 hover:bg-surface-gray-1'"
							@click="activeFile = fname"
						>
							<span class="truncate">{{ fname }}</span>
						</button>
					</div>
				</div>

				<div class="space-y-1.5 pt-2 border-t">
					<span class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('My Projects') }}</span>
					<div v-if="projects.length === 0" class="text-xs text-ink-gray-5">{{ __('No saved projects yet.') }}</div>
					<div v-else class="space-y-1">
						<div
							v-for="proj in projects"
							:key="proj.name"
							class="flex items-center justify-between gap-1 rounded px-2 py-1.5 text-xs hover:bg-surface-gray-1 cursor-pointer"
							:class="currentProjectName === proj.name ? 'bg-surface-gray-2 font-semibold' : ''"
							@click="openProject(proj.name)"
						>
							<div class="truncate">
								<div class="truncate text-ink-gray-9">{{ proj.title }}</div>
								<div class="text-[10px] text-ink-gray-5">{{ proj.language }} · {{ proj.mode }}</div>
							</div>
							<button
								type="button"
								class="text-ink-red-6 hover:underline text-[11px] shrink-0"
								@click.stop="removeProject(proj.name)"
							>
								×
							</button>
						</div>
					</div>
				</div>
			</aside>

			<!-- Center: Monaco Code Editor -->
			<main class="lg:col-span-6 flex flex-col min-h-[380px] border-r bg-surface-white">
				<div class="flex items-center justify-between border-b px-3 py-1.5 text-xs text-ink-gray-6 bg-surface-gray-1">
					<span class="font-mono font-medium">{{ activeFile }}</span>
					<span>{{ selectedLanguage }}</span>
				</div>
				<div ref="editorContainer" class="flex-1 min-h-[340px] w-full"></div>
			</main>

			<!-- Right: Stdin, Output, Errors & Execution History -->
			<aside class="lg:col-span-3 flex flex-col bg-surface-white overflow-y-auto p-4 space-y-4">
				<div class="space-y-1.5">
					<label class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('Custom Input (stdin)') }}</label>
					<textarea
						v-model="stdinInput"
						rows="3"
						:placeholder="__('Optional standard input...')"
						class="w-full rounded-md border border-outline-gray-2 p-2 text-xs font-mono bg-surface-gray-1"
					></textarea>
				</div>

				<div class="space-y-1.5">
					<div class="flex items-center justify-between">
						<span class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('Output Console') }}</span>
						<Badge v-if="execStatus" :theme="execSuccess ? 'green' : 'red'" variant="subtle">{{ execStatus }}</Badge>
					</div>
					<pre class="rounded-md border bg-gray-900 text-gray-100 p-3 text-xs font-mono whitespace-pre-wrap min-h-[90px] max-h-48 overflow-y-auto">{{ stdoutOutput || __('Run code to see output...') }}</pre>
				</div>

				<div v-if="stderrOutput" class="space-y-1.5">
					<span class="text-xs font-semibold uppercase tracking-wider text-ink-red-6">{{ __('Errors') }}</span>
					<pre class="rounded-md border border-red-200 bg-red-50 text-red-900 p-3 text-xs font-mono whitespace-pre-wrap max-h-40 overflow-y-auto">{{ stderrOutput }}</pre>
				</div>

				<div class="space-y-1.5 pt-2 border-t">
					<span class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">{{ __('Execution History') }}</span>
					<div v-if="history.length === 0" class="text-xs text-ink-gray-5">{{ __('No executions yet.') }}</div>
					<div v-else class="space-y-1.5">
						<div v-for="item in history" :key="item.name" class="rounded border p-2 text-[11px] bg-surface-gray-1">
							<div class="flex items-center justify-between font-semibold">
								<span>{{ item.language }}</span>
								<span>{{ item.status }}</span>
							</div>
							<div class="text-ink-gray-5 truncate">{{ item.stdout || item.stderr || __('No output') }}</div>
						</div>
					</div>
				</div>
			</aside>
		</div>

		<!-- Simple One-Click IDE Connection Modal -->
		<div
			v-if="launchModal.open"
			class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
		>
			<div class="w-full max-w-md rounded-xl bg-surface-white p-6 shadow-xl space-y-5">
				<div class="flex items-center justify-between">
					<h3 class="text-lg font-semibold text-ink-gray-9">
						{{ __('Open VS Code') }}
					</h3>
					<button
						type="button"
						class="text-ink-gray-5 hover:text-ink-gray-9 text-sm"
						@click="launchModal.open = false"
					>
						✕
					</button>
				</div>

				<div v-if="launchModal.error" class="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800 space-y-2">
					<p>{{ launchModal.error }}</p>
					<Button size="sm" variant="solid" @click="launchExternalIDE(launchModal.environment)">
						{{ __('Retry Connection') }}
					</Button>
				</div>

				<div v-else class="rounded-lg border bg-surface-gray-1 p-4 space-y-2 text-sm text-ink-gray-7">
					<p class="font-medium text-ink-gray-9">{{ __('Connect your IDE in 2 simple steps:') }}</p>
					<ol class="list-decimal list-inside space-y-1 text-xs text-ink-gray-6">
						<li>{{ __('Download the .vsix and install it in VS Code (Extensions (Ctrl+Shift+X) → ... → Install from VSIX...).') }}</li>
						<li>{{ __('Click Connect Account.') }}</li>
					</ol>
					<div class="flex flex-wrap gap-2 pt-2">
						<Button size="sm" variant="outline" @click="downloadConnector">
							{{ __('Download Extension (.vsix)') }}
						</Button>
						<Button size="sm" variant="solid" @click="launchExternalIDE(launchModal.environment)">
							{{ __('Connect Account') }}
						</Button>
					</div>
				</div>

				<div class="flex justify-end">
					<Button size="sm" variant="outline" @click="launchModal.open = false">
						{{ __('Close') }}
					</Button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { Badge, Button, call, toast } from 'frappe-ui'
import * as monaco from 'monaco-editor'

const route = useRoute()
const editorContainer = ref(null)
const launchModal = ref({
	open: false,
	environment: 'vscode',
	ticket: '',
	workspace: '',
	error: '',
})

function downloadConnector() {
	const link = document.createElement('a')
	link.href = '/assets/lms/izensphere-ide-connector-1.0.0.vsix'
	link.download = 'izensphere-ide-connector-1.0.0.vsix'
	document.body.appendChild(link)
	link.click()
	document.body.removeChild(link)
	toast.success(__('Downloading Izensphere IDE Connector (.vsix)...'))
}

async function launchExternalIDE(environment) {
	const course = route.params.courseName || route.query.course
	const batch = route.params.batchName || route.query.batch || null
	if (!course) {
		launchModal.value = {
			open: true,
			environment,
			ticket: '',
			workspace: '',
			error: __('Please open this page from a Course or Batch.'),
		}
		return
	}
	try {
		const res = await call('lms.ide_integration.api.launch.create_launch_ticket', {
			course,
			batch,
			environment,
		})
		if (res?.ticket) {
			const siteUrl = encodeURIComponent(window.location.origin)
			const ticketParam = encodeURIComponent(res.ticket)
			const deepLink = `vscode://izensphere.izensphere-ide-connector/connect?ticket=${ticketParam}&url=${siteUrl}`

			launchModal.value = {
				open: true,
				environment,
				ticket: res.ticket,
				workspace: res.workspace || '',
				error: '',
			}
			window.location.href = deepLink
		}
	} catch (err) {
		const msg = err?.message || ''
		const friendly = msg.toLowerCase().includes('expired')
			? __('Your connection has expired. Please reconnect your account.')
			: __('VS Code is not installed. Please install VS Code and try again.')
		launchModal.value = {
			open: true,
			environment,
			ticket: '',
			workspace: '',
			error: friendly,
		}
	}
}
let editorInstance = null

const languages = ref({})
const selectedLanguage = ref('Python')
const mode = ref('Independent Practice')
const experimentName = ref('')
const currentProjectName = ref('')
const projectTitle = ref('Untitled Python Project')
const files = ref({ 'main.py': 'print("Hello from Izensphere IDE!")\n' })
const activeFile = ref('main.py')
const projects = ref([])
const history = ref([])

const stdinInput = ref('')
const stdoutOutput = ref('')
const stderrOutput = ref('')
const execStatus = ref('')
const execSuccess = ref(true)
const running = ref(false)
const saving = ref(false)

function initMonaco() {
	if (!editorContainer.value) return
	const monacoLang = languages.value[selectedLanguage.value]?.monaco_lang || 'python'
	editorInstance = monaco.editor.create(editorContainer.value, {
		value: files.value[activeFile.value] || '',
		language: monacoLang,
		theme: 'vs',
		automaticLayout: true,
		minimap: { enabled: false },
		fontSize: 13,
	})
	editorInstance.onDidChangeModelContent(() => {
		if (activeFile.value) {
			files.value[activeFile.value] = editorInstance.getValue()
		}
	})
}

watch(activeFile, (newFile) => {
	if (editorInstance && newFile) {
		const val = files.value[newFile] ?? ''
		if (editorInstance.getValue() !== val) {
			editorInstance.setValue(val)
		}
	}
})

function onLanguageChange() {
	const meta = languages.value[selectedLanguage.value]
	if (!meta) return
	if (!currentProjectName.value) {
		files.value = { [meta.entry_file]: meta.template }
		activeFile.value = meta.entry_file
		projectTitle.value = `Untitled ${selectedLanguage.value} Project`
	}
	if (editorInstance) {
		const model = editorInstance.getModel()
		if (model) monaco.editor.setModelLanguage(model, meta.monaco_lang || 'plaintext')
		editorInstance.setValue(files.value[activeFile.value] || '')
	}
}

function newProject() {
	currentProjectName.value = ''
	const meta = languages.value[selectedLanguage.value] || { entry_file: 'main.py', template: '' }
	projectTitle.value = `Untitled ${selectedLanguage.value} Project`
	files.value = { [meta.entry_file]: meta.template }
	activeFile.value = meta.entry_file
	if (editorInstance) editorInstance.setValue(meta.template)
}

function addFile() {
	const fname = window.prompt('Enter new file name (e.g. helper.py):')
	if (!fname || !fname.trim()) return
	const clean = fname.trim()
	if (!files.value[clean]) files.value[clean] = ''
	activeFile.value = clean
}

async function openProject(name) {
	try {
		const proj = await call('lms.elab.ide_api.get_ide_project', { project_name: name })
		currentProjectName.value = proj.name
		projectTitle.value = proj.title
		selectedLanguage.value = proj.language
		mode.value = proj.mode || 'Independent Practice'
		experimentName.value = proj.experiment || ''
		files.value = Object.keys(proj.files || {}).length ? proj.files : { [proj.entry_file || 'main.py']: '' }
		activeFile.value = proj.entry_file || Object.keys(files.value)[0]
		if (editorInstance) {
			const meta = languages.value[selectedLanguage.value]
			if (meta && editorInstance.getModel()) {
				monaco.editor.setModelLanguage(editorInstance.getModel(), meta.monaco_lang || 'plaintext')
			}
			editorInstance.setValue(files.value[activeFile.value] || '')
		}
	} catch (e) {
		toast.error(e.message || 'Failed to open project')
	}
}

async function saveProject() {
	saving.value = true
	try {
		const res = await call('lms.elab.ide_api.save_ide_project', {
			project_name: currentProjectName.value || undefined,
			title: projectTitle.value,
			language: selectedLanguage.value,
			files_json: JSON.stringify(files.value),
			entry_file: activeFile.value,
			mode: mode.value,
			experiment: experimentName.value || undefined,
		})
		currentProjectName.value = res.name
		toast.success('Project saved')
		await refreshProjects()
	} catch (e) {
		toast.error(e.message || 'Failed to save project')
	} finally {
		saving.value = false
	}
}

async function removeProject(name) {
	try {
		await call('lms.elab.ide_api.delete_ide_project', { project_name: name })
		if (currentProjectName.value === name) newProject()
		await refreshProjects()
	} catch (e) {
		toast.error(e.message || 'Failed to delete project')
	}
}

function downloadCurrentFile() {
	const content = files.value[activeFile.value] || ''
	const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
	const url = URL.createObjectURL(blob)
	const a = document.createElement('a')
	a.href = url
	a.download = activeFile.value || 'code.txt'
	a.click()
	URL.revokeObjectURL(url)
}

async function runCode() {
	running.value = true
	stdoutOutput.value = ''
	stderrOutput.value = ''
	execStatus.value = 'Running'
	try {
		const res = await call('lms.elab.ide_api.execute_ide_code', {
			language: selectedLanguage.value,
			code: files.value[activeFile.value] || '',
			stdin: stdinInput.value,
			project_name: currentProjectName.value || undefined,
			experiment: experimentName.value || undefined,
			mode: mode.value,
			files_json: JSON.stringify(files.value),
		})
		stdoutOutput.value = res.stdout || ''
		stderrOutput.value = res.stderr || res.compile_output || ''
		execSuccess.value = Boolean(res.success)
		execStatus.value = res.status || (res.success ? 'Completed' : 'Failed')
		await refreshHistory()
	} catch (e) {
		execSuccess.value = false
		execStatus.value = 'Failed'
		stderrOutput.value = e.message || 'Execution error'
	} finally {
		running.value = false
	}
}

async function refreshProjects() {
	projects.value = (await call('lms.elab.ide_api.list_ide_projects')) || []
}

async function refreshHistory() {
	history.value = (await call('lms.elab.ide_api.get_ide_execution_history', { limit: 10 })) || []
}

onMounted(async () => {
	const boot = await call('lms.elab.ide_api.get_ide_bootstrap')
	languages.value = boot.languages || {}
	projects.value = boot.projects || []

	if (route.query.experiment) {
		experimentName.value = String(route.query.experiment)
		mode.value = 'Assigned Task'
	}
	if (route.query.language && languages.value[String(route.query.language)]) {
		selectedLanguage.value = String(route.query.language)
	}
	onLanguageChange()
	initMonaco()
	if (route.params.projectName) {
		await openProject(String(route.params.projectName))
	}
	await refreshHistory()
})

onBeforeUnmount(() => {
	if (editorInstance) editorInstance.dispose()
})
</script>
