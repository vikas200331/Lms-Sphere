<template>
	<div class="space-y-6">
		<!-- Loading State -->
		<div
			v-if="statusResource.loading && !statusData"
			class="flex items-center justify-center py-12 text-ink-gray-5 text-sm"
		>
			{{ __('Loading GitHub status...') }}
		</div>

		<!-- Not Connected State -->
		<div
			v-else-if="statusData?.enabled && !statusData?.connected"
			class="bg-surface-white border border-outline-gray-2 rounded-xl p-6 sm:p-8 text-center max-w-lg mx-auto"
		>
			<div
				class="w-12 h-12 rounded-full bg-surface-gray-2 flex items-center justify-center mx-auto mb-4"
			>
				<Github class="w-6 h-6 text-ink-gray-8" />
			</div>
			<h3 class="text-lg font-semibold text-ink-gray-9 mb-2">
				{{ __('Connect Your GitHub Account') }}
			</h3>
			<p class="text-sm text-ink-gray-6 mb-6">
				{{
					__(
						'Connect your GitHub account with one click to view your authorized public and private repositories.'
					)
				}}
			</p>
			<Button
				variant="solid"
				size="md"
				:loading="connecting"
				@click="connectGitHub"
			>
				<template #prefix>
					<Github class="w-4 h-4" />
				</template>
				{{ __('Connect GitHub Account') }}
			</Button>
		</div>

		<!-- Connected State: Repository Dashboard -->
		<div v-else-if="statusData?.enabled && statusData?.connected" class="space-y-5">
			<!-- Profile & Actions Header -->
			<div
				class="bg-surface-white border border-outline-gray-2 rounded-xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
			>
				<div class="flex items-center gap-3">
					<img
						v-if="statusData.avatar_url"
						:src="statusData.avatar_url"
						:alt="statusData.username"
						class="w-11 h-11 rounded-full border border-outline-gray-2 object-cover"
					/>
					<div>
						<div class="flex items-center gap-2">
							<a
								:href="statusData.profile_url"
								target="_blank"
								rel="noopener noreferrer"
								class="text-base font-semibold text-ink-gray-9 hover:underline flex items-center gap-1"
							>
								{{ statusData.username }}
								<ExternalLink class="w-3.5 h-3.5 text-ink-gray-5" />
							</a>
							<Badge theme="green" size="sm">{{ __('Connected') }}</Badge>
						</div>
						<p class="text-xs text-ink-gray-5 mt-0.5">
							{{ __('GitHub Account') }}
						</p>
					</div>
				</div>

				<div class="flex flex-wrap items-center gap-2">
					<Button
						variant="subtle"
						size="sm"
						:loading="reposResource.loading"
						@click="refreshRepositories"
					>
						<template #prefix>
							<RefreshCw class="w-3.5 h-3.5" />
						</template>
						{{ __('Refresh Repositories') }}
					</Button>
					<Button
						variant="subtle"
						size="sm"
						:loading="connecting"
						@click="connectGitHub"
					>
						{{ __('Reconnect') }}
					</Button>
					<Button
						variant="outline"
						theme="red"
						size="sm"
						:loading="disconnecting"
						@click="disconnectGitHub"
					>
						<template #prefix>
							<Unlink class="w-3.5 h-3.5" />
						</template>
						{{ __('Disconnect GitHub') }}
					</Button>
				</div>
			</div>

			<!-- Repositories List -->
			<div
				v-if="reposResource.loading && !repositories.length"
				class="text-center py-10 text-sm text-ink-gray-5"
			>
				{{ __('Fetching your repositories...') }}
			</div>

			<div
				v-else-if="!repositories.length"
				class="bg-surface-white border border-outline-gray-2 rounded-xl p-8 text-center text-sm text-ink-gray-6"
			>
				{{ __('No repositories found on your GitHub account.') }}
			</div>

			<!-- Token Expired / Auth Error Banner -->
			<div
				v-if="reposResource.data?.token_expired"
				class="bg-surface-amber-1 border border-outline-amber-2 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
			>
				<p class="text-sm text-ink-amber-9">
					{{ __('Your GitHub session has expired or been revoked. Please reconnect your GitHub account.') }}
				</p>
				<Button variant="solid" size="sm" :loading="connecting" @click="connectGitHub">
					{{ __('Reconnect GitHub Account') }}
				</Button>
			</div>

			<!-- Linked Repository Banner -->
			<div
				v-if="statusData?.linked_repository"
				class="bg-surface-white border border-outline-gray-2 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
			>
				<div class="text-sm text-ink-gray-8">
					<span class="text-ink-gray-5">{{ __('Linked Repository:') }}</span>
					<span class="font-semibold ml-1">{{ statusData.linked_repository }}</span>
				</div>
				<Button
					variant="outline"
					size="sm"
					:loading="linkingRepo === '__unlink__'"
					@click="unlinkRepository"
				>
					{{ __('Unlink') }}
				</Button>
			</div>

			<div v-if="repositories.length" class="grid grid-cols-1 md:grid-cols-2 gap-4">
				<div
					v-for="repo in repositories"
					:key="repo.id"
					class="bg-surface-white border border-outline-gray-2 rounded-xl p-4 flex flex-col justify-between gap-3 hover:border-outline-gray-3 transition-colors"
				>
					<div class="space-y-1.5">
						<div class="flex items-start justify-between gap-2">
							<h4 class="font-semibold text-sm text-ink-gray-9 break-all">
								{{ repo.full_name }}
							</h4>
							<Badge
								:theme="repo.private ? 'orange' : 'gray'"
								size="sm"
								class="shrink-0"
							>
								{{ repo.private ? __('Private') : __('Public') }}
							</Badge>
						</div>
						<p
							v-if="repo.description"
							class="text-xs text-ink-gray-6 line-clamp-2"
						>
							{{ repo.description }}
						</p>
					</div>

					<div
						class="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-outline-gray-1"
					>
						<div class="flex items-center gap-3 text-xs text-ink-gray-5">
							<span class="flex items-center gap-1">
								<Code2 class="w-3.5 h-3.5" />
								{{ repo.language }}
							</span>
							<span>
								{{ __('Updated') }} {{ formatDate(repo.updated_at) }}
							</span>
						</div>

						<div class="flex items-center gap-2">
							<Button
								v-if="statusData?.linked_repository === repo.full_name"
								variant="subtle"
								theme="green"
								size="sm"
								disabled
							>
								{{ __('Linked') }}
							</Button>
							<Button
								v-else
								variant="outline"
								size="sm"
								:loading="linkingRepo === repo.full_name"
								@click="linkRepository(repo.full_name)"
							>
								{{ __('Select') }}
							</Button>
							<a
								:href="repo.html_url"
								target="_blank"
								rel="noopener noreferrer"
							>
								<Button variant="subtle" size="sm">
								<template #suffix>
									<ExternalLink class="w-3.5 h-3.5" />
								</template>
								{{ __('Open Repository') }}
							</Button>
						</a>
						</div>
					</div>
				</div>
			</div>
		</div>
		<!-- Create Repository Modal -->
		<div
			v-if="createModal.open"
			class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
		>
			<div class="w-full max-w-md rounded-xl bg-white dark:bg-gray-900 p-6 shadow-xl space-y-4">
				<div class="flex items-center justify-between">
					<h3 class="text-base font-semibold text-ink-gray-9">{{ __('Create New Repository') }}</h3>
					<button type="button" class="text-ink-gray-5 hover:text-ink-gray-9 text-sm" @click="createModal.open = false">✕</button>
				</div>
				<div class="space-y-3 text-xs">
					<div>
						<label class="block font-medium text-ink-gray-7 mb-1">{{ __('Repository Name') }} *</label>
						<input v-model="createModal.name" type="text" placeholder="my-awesome-project" class="w-full rounded border border-outline-gray-2 px-2.5 py-1.5" />
					</div>
					<div>
						<label class="block font-medium text-ink-gray-7 mb-1">{{ __('Description') }}</label>
						<input v-model="createModal.description" type="text" placeholder="Optional description" class="w-full rounded border border-outline-gray-2 px-2.5 py-1.5" />
					</div>
					<div class="grid grid-cols-2 gap-2">
						<div>
							<label class="block font-medium text-ink-gray-7 mb-1">{{ __('Visibility') }}</label>
							<select v-model="createModal.visibility" class="w-full rounded border border-outline-gray-2 px-2 py-1.5 bg-surface-white">
								<option value="private">{{ __('Private') }}</option>
								<option value="public">{{ __('Public') }}</option>
							</select>
						</div>
						<div>
							<label class="block font-medium text-ink-gray-7 mb-1">{{ __('Default Branch') }}</label>
							<input v-model="createModal.defaultBranch" type="text" class="w-full rounded border border-outline-gray-2 px-2.5 py-1.5" />
						</div>
					</div>
					<div class="grid grid-cols-2 gap-2">
						<div>
							<label class="block font-medium text-ink-gray-7 mb-1">{{ __('.gitignore Template') }}</label>
							<input v-model="createModal.gitignore" type="text" placeholder="Python, Node..." class="w-full rounded border border-outline-gray-2 px-2.5 py-1.5" />
						</div>
						<div>
							<label class="block font-medium text-ink-gray-7 mb-1">{{ __('License') }}</label>
							<input v-model="createModal.license" type="text" placeholder="mit, apache-2.0..." class="w-full rounded border border-outline-gray-2 px-2.5 py-1.5" />
						</div>
					</div>
					<div>
						<label class="block font-medium text-ink-gray-7 mb-1">{{ __('Assignment') }}</label>
						<select v-model="createModal.assignTo" class="w-full rounded border border-outline-gray-2 px-2 py-1.5 bg-surface-white">
							<option value="personal">{{ __('Keep as Personal Repository') }}</option>
							<option v-if="props.course" value="course">{{ __('Assign to Current Course') }}</option>
							<option v-if="props.batch" value="batch">{{ __('Assign to Current Batch') }}</option>
							<option v-if="props.course && props.batch" value="both">{{ __('Assign to Both') }}</option>
						</select>
					</div>
					<label class="flex items-center gap-2 cursor-pointer">
						<input v-model="createModal.autoInit" type="checkbox" />
						<span>{{ __('Initialize with README') }}</span>
					</label>
				</div>
				<div class="flex justify-end gap-2 pt-2">
					<Button size="sm" variant="outline" @click="createModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" :loading="createModal.creating" @click="submitCreateRepo">{{ __('Create Repository') }}</Button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Badge, Button, call, createResource, toast } from 'frappe-ui'
import { Code2, ExternalLink, Github, RefreshCw, Unlink } from 'lucide-vue-next'

const props = defineProps({
	course: {
		type: [String, Object],
		default: null,
	},
	batch: {
		type: [String, Object],
		default: null,
	},
})

const courseName = computed(() =>
	typeof props.course === 'string'
		? props.course
		: props.course?.name || props.course?.data?.name || null
)
const batchName = computed(() =>
	typeof props.batch === 'string'
		? props.batch
		: props.batch?.name || props.batch?.data?.name || null
)

const connecting = ref(false)
const disconnecting = ref(false)
const linkingRepo = ref(null)
const syncingAction = ref(null)
const branches = ref([])
const branchesLoading = ref(false)
const selectedBranch = ref('main')
const targetWorkspace = ref('')
const currentFolderPath = ref('')
const selectedFolderPath = ref('')
const folders = ref([])
const foldersLoading = ref(false)
const folderSegments = computed(() =>
	currentFolderPath.value ? currentFolderPath.value.split('/').filter(Boolean) : []
)

const statusResource = createResource({
	url: 'lms.lms.github_api.get_github_status',
	makeParams() {
		return {
			course: courseName.value,
			batch: batchName.value,
		}
	},
	auto: false,
	onSuccess(data) {
		if (data?.enabled && data?.connected) {
			reposResource.fetch()
		}
		if (data?.linked_repository) {
			fetchBranches(data.linked_repository)
			browseFolder('')
		}
		if (!targetWorkspace.value) {
			targetWorkspace.value = courseName.value || batchName.value || ''
		}
	},
})

watch(
	[courseName, batchName],
	([c, b]) => {
		if (c || b) {
			statusResource.fetch()
		}
	},
	{ immediate: true }
)

const reposResource = createResource({
	url: 'lms.lms.github_api.get_github_repositories',
	makeParams() {
		return {
			course: courseName.value,
			batch: batchName.value,
		}
	},
	auto: false,
})

const statusData = computed(() => statusResource.data)
const repositories = computed(() => reposResource.data?.repositories || [])

const connectGitHub = async () => {
	connecting.value = true
	try {
		const res = await call('lms.lms.github_api.get_github_oauth_url', {
			course: courseName.value,
			batch: batchName.value,
			redirect_to: window.location.pathname + window.location.search,
		})
		if (res?.url) {
			window.location.href = res.url
		}
	} catch (err) {
		toast.error(err?.messages?.[0] || __('Failed to start GitHub authorization.'))
		connecting.value = false
	}
}

const refreshRepositories = () => {
	reposResource.fetch()
}

const disconnectGitHub = async () => {
	disconnecting.value = true
	try {
		await call('lms.lms.github_api.disconnect_github', {
			course: courseName.value,
			batch: batchName.value,
		})
		toast.success(__('GitHub account disconnected.'))
		statusResource.fetch()
	} catch (err) {
		toast.error(err?.messages?.[0] || __('Failed to disconnect GitHub.'))
	} finally {
		disconnecting.value = false
	}
}

const formatDate = (isoString) => {
	if (!isoString) return ''
	try {
		return new Date(isoString).toLocaleDateString(undefined, {
			year: 'numeric',
			month: 'short',
			day: 'numeric',
		})
	} catch {
		return isoString
	}
}
const createModal = ref({
	open: false,
	creating: false,
	name: '',
	description: '',
	visibility: 'private',
	autoInit: true,
	gitignore: '',
	license: '',
	defaultBranch: 'main',
	assignTo: 'personal',
})

const submitCreateRepo = async () => {
	if (!createModal.value.name.trim()) {
		toast.error(__('Repository name is required.'))
		return
	}
	createModal.value.creating = true
	try {
		const res = await call('lms.lms.github_api.create_github_repository', {
			name: createModal.value.name.trim(),
			description: createModal.value.description,
			visibility: createModal.value.visibility,
			auto_init: createModal.value.autoInit ? 1 : 0,
			gitignore_template: createModal.value.gitignore,
			license_template: createModal.value.license,
			default_branch: createModal.value.defaultBranch || 'main',
			assign_to: createModal.value.assignTo,
			course: props.course,
			batch: props.batch,
		})
		createModal.value.open = false
		createModal.value.name = ''
		createModal.value.description = ''
		toast.success(__('Repository {0} created.', [res.full_name]))
		reposResource.reload()
	} catch (err) {
		const msg = err?.messages?.[0] || err?.exc_type || err?.message || __('Failed to create repository.')
		toast.error(msg)
	} finally {
		createModal.value.creating = false
	}
}
const linkRepository = async (repoFullName) => {
	linkingRepo.value = repoFullName
	try {
		await call('lms.lms.github_api.link_github_repository', {
			repo_full_name: repoFullName,
			course: courseName.value,
			batch: batchName.value,
		})
		await statusResource.fetch()
	} catch (err) {
		console.error('Failed to link repository:', err)
	} finally {
		linkingRepo.value = null
	}
}

const unlinkRepository = async () => {
	linkingRepo.value = '__unlink__'
	try {
		await call('lms.lms.github_api.unlink_github_repository', {
			course: courseName.value,
			batch: batchName.value,
		})
		await statusResource.fetch()
	} catch (err) {
		console.error('Failed to unlink repository:', err)
	} finally {
		linkingRepo.value = null
	}
}

const fetchBranches = async (repoFullName) => {
	if (!repoFullName) return
	branchesLoading.value = true
	try {
		const res = await call('lms.ide_integration.api.github_workspace.list_github_branches', {
			repo_full_name: repoFullName,
		})
		branches.value = Array.isArray(res) ? res : []
		if (branches.value.length && !branches.value.includes(selectedBranch.value)) {
			selectedBranch.value = branches.value[0]
		}
	} catch (err) {
		console.error('Failed to fetch branches:', err)
	} finally {
		branchesLoading.value = false
	}
}

const pullFromGitHub = async () => {
	if (!statusData.value?.linked_repository) return
	syncingAction.value = 'pull'
	try {
		await call('lms.ide_integration.api.github_workspace.pull_github_to_workspace', {
			workspace_name: targetWorkspace.value || courseName.value || batchName.value,
			repo_full_name: statusData.value.linked_repository,
			branch: selectedBranch.value || 'main',
		})
	} catch (err) {
		console.error('Failed to pull from GitHub:', err)
	} finally {
		syncingAction.value = null
	}
}

const openPushModal = async () => {
	if (!statusData.value?.linked_repository) return
	const commitMessage = window.prompt(
		__('Push to {0} ({1})\nEnter commit message:', [
			statusData.value.linked_repository,
			selectedBranch.value || 'main',
		]),
		'Update from Izensphere LMS'
	)
	if (!commitMessage) return
	syncingAction.value = 'push'
	try {
		await call('lms.ide_integration.api.github_workspace.push_workspace_to_github', {
			workspace_name: targetWorkspace.value || courseName.value || batchName.value,
			commit_message: commitMessage,
			branch: selectedBranch.value || 'main',
		})
	} catch (err) {
		console.error('Failed to push to GitHub:', err)
	} finally {
		syncingAction.value = null
	}
}

const browseFolder = async (path = '') => {
	if (!statusData.value?.linked_repository) return
	currentFolderPath.value = path
	foldersLoading.value = true
	try {
		const res = await call('lms.lms.github_api.get_github_repo_tree', {
			repo_full_name: statusData.value.linked_repository,
			branch: selectedBranch.value || 'main',
			path,
		})
		folders.value = res?.folders || []
	} catch (err) {
		console.error('Failed to browse folders:', err)
		folders.value = []
	} finally {
		foldersLoading.value = false
	}
}

const openBranchModal = async () => {
	if (!statusData.value?.linked_repository) return
	const newBranch = window.prompt(__('Enter new branch name (from {0}):', [selectedBranch.value || 'main']))
	if (!newBranch) return
	try {
		await call('lms.lms.github_api.create_github_branch', {
			repo_full_name: statusData.value.linked_repository,
			branch_name: newBranch,
			base_branch: selectedBranch.value || 'main',
		})
		await fetchBranches(statusData.value.linked_repository)
		selectedBranch.value = newBranch
		await browseFolder('')
	} catch (err) {
		console.error('Failed to create branch:', err)
	}
}

const openInIDEWorkspace = async () => {
	if (!statusData.value?.linked_repository) return
	syncingAction.value = 'ide'
	try {
		await call('lms.lms.github_api.connect_repo_to_ide_workspace', {
			repo_full_name: statusData.value.linked_repository,
			branch: selectedBranch.value || 'main',
			folder: selectedFolderPath.value || '',
			course: courseName.value,
			batch: batchName.value,
		})
	} catch (err) {
		console.error('Failed to open in IDE Workspace:', err)
	} finally {
		syncingAction.value = null
	}
}
const localFolderInput = ref(null)
const uploadingLocalFolder = ref(false)
const selectedProjectLabel = ref('')
const projectStats = ref({ files: 0, folders: 0 })

const selectIDEWorkspaceFolder = async () => {
	const wsName = targetWorkspace.value || courseName.value || batchName.value
	if (!wsName) return
	try {
		const res = await call('lms.ide_integration.api.workspace.list_workspace_tree', {
			workspace_name: wsName,
		})
		const entries = res?.entries || res?.files || []
		const dirs = new Set()
		let fileCount = 0
		for (const e of entries) {
			if (e.is_dir || e.type === 'dir') {
				dirs.add(e.path || e.name)
			} else {
				fileCount++
			}
		}
		selectedProjectLabel.value = wsName
		projectStats.value = { files: fileCount, folders: dirs.size }
	} catch (err) {
		console.error('Failed to load IDE Workspace folder:', err)
	}
}

const handleLocalFolderUpload = async (event) => {
	const fileList = Array.from(event.target?.files || [])
	if (!fileList.length) return
	const wsName = targetWorkspace.value || courseName.value || batchName.value
	if (!wsName) return

	uploadingLocalFolder.value = true
	const rootFolder = (fileList[0].webkitRelativePath || fileList[0].name).split('/')[0]
	const folderSet = new Set()
	let uploadedCount = 0

	try {
		const chunkSize = 15
		for (let i = 0; i < fileList.length; i += chunkSize) {
			const chunk = fileList.slice(i, i + chunkSize)
			const payload = await Promise.all(
				chunk.map(
					(file) =>
						new Promise((resolve) => {
							const relPath = file.webkitRelativePath || file.name
							const parts = relPath.split('/')
							if (parts.length > 1) folderSet.add(parts.slice(0, -1).join('/'))
							const reader = new FileReader()
							reader.onload = () => {
								const result = reader.result || ''
								const base64 = typeof result === 'string' ? result.split(',')[1] || '' : ''
								resolve({ path: relPath, content: base64, is_binary: true })
							}
							reader.onerror = () => resolve(null)
							reader.readAsDataURL(file)
						})
				)
			)
			const validFiles = payload.filter(Boolean)
			if (!validFiles.length) continue

			const res = await call('lms.ide_integration.api.workspace.upload_workspace_files', {
				workspace_name: wsName,
				files_json: JSON.stringify(validFiles),
				conflict_mode: 'merge',
			})
			uploadedCount += res?.uploaded?.length || 0
		}
		selectedProjectLabel.value = rootFolder
		projectStats.value = { files: uploadedCount, folders: folderSet.size }
	} catch (err) {
		console.error('Failed to upload local folder:', err)
	} finally {
		uploadingLocalFolder.value = false
		if (event.target) event.target.value = ''
	}
}
</script>
