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
				<input
					ref="folderInput"
					type="file"
					webkitdirectory
					directory
					multiple
					class="hidden"
					@change="handleFolderUpload"
				/>
				<Button
					variant="outline"
					size="sm"
					:loading="uploadingFolder"
					@click="openSelectiveUploadModal"
				>
					{{ __('Upload Folder') }}
				</Button>
				<Button variant="outline" size="sm" @click="launchExternalIDE('vscode')">
					{{ __('Open VS Code') }}
				</Button>
				<Button variant="solid" size="sm" :loading="running" @click="runCode">
					{{ __('Run Code') }}
				</Button>
			</div>
		</header>
		<div
			v-if="ghStatus?.enabled && ghStatus?.connected"
			class="flex flex-wrap items-center justify-between gap-2 border-b bg-surface-white px-5 py-2 text-xs"
		>
			<div class="flex flex-wrap items-center gap-2">
				<span class="font-medium text-ink-gray-7">{{ __('GitHub:') }}</span>
				<span v-if="ghStatus.linked_repository" class="font-semibold text-ink-gray-9">
					{{ ghStatus.linked_repository }}
				</span>
				<span v-else class="text-ink-gray-5">{{ __('No repository linked') }}</span>
				<select
					v-if="ghBranches.length"
					v-model="ghBranch"
					class="h-7 rounded border border-outline-gray-2 bg-surface-white px-2 text-xs text-ink-gray-8"
				>
					<option v-for="b in ghBranches" :key="b" :value="b">{{ b }}</option>
				</select>
				<Button variant="subtle" size="sm" @click="createGitHubBranch">
					+ {{ __('New Branch') }}
				</Button>
				<Button variant="subtle" size="sm" @click="openCreateRepoModal">
					+ {{ __('Create Repository') }}
				</Button>
			</div>
			<div class="flex flex-wrap items-center gap-2">
				<Button
					v-if="ghStatus.linked_repository"
					variant="outline"
					size="sm"
					@click="openCommitPushModal"
				>
					{{ __('Choose Files') }}
				</Button>
				<Button
					v-if="ghStatus.linked_repository"
					variant="subtle"
					size="sm"
					:loading="ghSyncing === 'pull'"
					@click="openPullModal"
				>
					{{ __('Pull') }}
				</Button>
				<Button
					v-if="ghStatus.linked_repository"
					variant="solid"
					size="sm"
					:loading="ghSyncing === 'push'"
					@click="openCommitPushModal"
				>
					{{ __('Push') }}
				</Button>
			</div>
		</div>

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

				<div class="space-y-2">
					<div class="flex items-center justify-between">
						<span class="text-xs font-semibold uppercase tracking-wider text-ink-gray-6">
							{{ __('Explorer') }}
							<span v-if="explorerCounts.files || explorerCounts.folders" class="ml-1 font-normal text-ink-gray-5">
								({{ explorerCounts.folders }}/{{ explorerCounts.files }})
							</span>
						</span>
						<div class="flex items-center gap-1">
							<button
								type="button"
								class="inline-flex items-center justify-center rounded p-1 text-ink-gray-6 hover:bg-surface-gray-1 hover:text-ink-gray-9"
								:title="__('New File')"
								@click="openCreateDialog('file', selectedFolder)"
							>
								<svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="12" y1="18" x2="12" y2="12"/><line x1="9" y1="15" x2="15" y2="15"/></svg>
							</button>
							<button
								type="button"
								class="inline-flex items-center justify-center rounded p-1 text-ink-gray-6 hover:bg-surface-gray-1 hover:text-ink-gray-9"
								:title="__('New Folder')"
								@click="openCreateDialog('folder', selectedFolder)"
							>
								<svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><line x1="12" y1="11" x2="12" y2="17"/><line x1="9" y1="14" x2="15" y2="14"/></svg>
							</button>
							<button
								type="button"
								class="inline-flex items-center justify-center rounded p-1 text-ink-gray-6 hover:bg-surface-gray-1 hover:text-ink-gray-9"
								:title="__('Upload File(s)')"
								@click="singleFileInput?.click()"
							>
								<svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
							</button>
							<button
								type="button"
								class="inline-flex items-center justify-center rounded p-1 text-ink-gray-6 hover:bg-surface-gray-1 hover:text-ink-gray-9"
								:title="__('Refresh Explorer')"
								@click="refreshWorkspaceTree"
							>
								<svg class="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>
							</button>
						</div>
					</div>

					<input
						ref="singleFileInput"
						type="file"
						multiple
						class="hidden"
						@change="handleSingleFileUpload"
					/>

					<div class="flex items-center justify-between gap-1 text-[11px] text-ink-gray-6">
						<span>{{ __('Conflict:') }}</span>
						<select v-model="uploadConflictMode" class="rounded border border-outline-gray-2 bg-surface-white px-1.5 py-0.5 text-[11px]">
							<option value="merge">{{ __('Merge / Overwrite') }}</option>
							<option value="skip">{{ __('Skip Existing') }}</option>
							<option value="replace">{{ __('Replace Existing') }}</option>
						</select>
					</div>

					<div v-if="uploadProgress.active" class="space-y-1 rounded border bg-surface-gray-1 p-2 text-[11px]">
						<div class="flex justify-between">
							<span>{{ __('Uploading...') }}</span>
							<span>{{ uploadProgress.current }} / {{ uploadProgress.total }}</span>
						</div>
						<div class="h-1.5 w-full overflow-hidden rounded bg-surface-gray-2">
							<div
								class="h-full bg-ink-blue-6 transition-all"
								:style="{ width: `${uploadProgress.total ? Math.round((uploadProgress.current / uploadProgress.total) * 100) : 0}%` }"
							></div>
						</div>
					</div>

					<div v-if="treeLoading" class="space-y-1.5 py-2">
						<div class="h-4 w-3/4 animate-pulse rounded bg-surface-gray-2"></div>
						<div class="h-4 w-1/2 animate-pulse rounded bg-surface-gray-2"></div>
						<div class="h-4 w-2/3 animate-pulse rounded bg-surface-gray-2"></div>
					</div>
					<div v-else-if="treeError" class="rounded border border-red-200 bg-red-50 p-2 text-xs text-red-700">
						{{ treeError }}
					</div>
					<div v-else-if="workspaceTree.length > 0" class="space-y-0.5 max-h-72 overflow-y-auto">
						<WorkspaceTreeNode
							v-for="node in workspaceTree"
							:key="node.path"
							:node="node"
							:depth="0"
							:expanded-folders="expandedFolders"
							:selected-path="selectedFolder"
							:active-file="activeFile"
							:dirty-files="dirtyFiles"
							:checked-paths="checkedPaths"
							@select-file="openWorkspaceFile"
							@toggle-folder="toggleFolder"
							@context-menu="openContextMenu"
							@toggle-check="toggleCheck"
							@drop-files="handleDropFiles"
						/>
					</div>
					<div v-else class="space-y-1">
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
						<p class="text-[11px] text-ink-gray-5 pt-1">{{ __('Upload a folder or create files to populate workspace.') }}</p>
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

		<!-- Explorer Context Menu -->
		<div
			v-if="contextMenu.open"
			class="fixed z-50 w-48 max-h-[70vh] overflow-y-auto rounded-md border border-gray-200 bg-white dark:bg-gray-900 py-1 shadow-lg text-xs text-gray-800 dark:text-gray-100"
			:style="{ top: `${contextMenu.y}px`, left: `${contextMenu.x}px` }"
			@click.stop
		>
			<template v-if="contextMenu.node?.type === 'file'">
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('open')">{{ __('Open') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('rename')">{{ __('Rename') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('download')">{{ __('Download') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('copy_path')">{{ __('Copy Path') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left text-red-600 hover:bg-red-50" @click="handleContextAction('delete')">{{ __('Delete') }}</button>
			</template>
			<template v-else-if="contextMenu.node?.type === 'folder'">
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('toggle')">
					{{ expandedFolders[contextMenu.node.path] ? __('Collapse') : __('Expand') }}
				</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('new_file')">{{ __('New File') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('new_folder')">{{ __('New Folder') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('upload_files')">{{ __('Upload Files') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('upload_folder')">{{ __('Upload Folder') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('download_folder')">{{ __('Download Folder (ZIP)') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('rename')">{{ __('Rename') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left hover:bg-surface-gray-1" @click="handleContextAction('refresh')">{{ __('Refresh') }}</button>
				<button type="button" class="w-full px-3 py-1.5 text-left text-red-600 hover:bg-red-50" @click="handleContextAction('delete')">{{ __('Delete') }}</button>
			</template>
		</div>

		<!-- Create / Rename Modal -->
		<div v-if="itemModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-sm rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold text-ink-gray-9">{{ itemModal.title }}</h3>
				<input
					v-model="itemModal.value"
					type="text"
					class="w-full rounded-md border border-outline-gray-2 px-3 py-1.5 text-xs bg-surface-white"
					@keyup.enter="submitItemModal"
				/>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="itemModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" :loading="itemModal.loading" @click="submitItemModal">{{ __('Confirm') }}</Button>
				</div>
			</div>
		</div>

		<!-- Delete Confirmation Modal -->
		<div v-if="deleteModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-sm rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold text-ink-gray-9">
					{{ deleteModal.isFolder ? __('Delete Folder') : __('Delete File') }}
				</h3>
				<p class="text-xs text-ink-gray-7">
					<template v-if="deleteModal.isFolder">
						{{ __('Are you sure you want to delete folder') }} <span class="font-semibold">"{{ deleteModal.path }}"</span>? {{ __('All nested files and folders inside it will be permanently deleted.') }}
					</template>
					<template v-else>
						{{ __('Are you sure you want to delete') }} <span class="font-semibold">"{{ deleteModal.path }}"</span>?
					</template>
				</p>
				<p v-if="deleteModal.hasUnsaved" class="text-xs font-medium text-amber-600">
					{{ __('Warning: This file has unsaved changes in the editor.') }}
				</p>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="deleteModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" theme="red" :loading="deleteModal.loading" @click="confirmDelete">{{ __('Delete') }}</Button>
				</div>
			</div>
		</div>

		<!-- Create GitHub Repository Modal -->
		<div v-if="createRepoModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-md rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold">{{ __('Create GitHub Repository') }}</h3>
				<div class="space-y-3 text-xs">
					<div>
						<label class="block font-medium mb-1">{{ __('Repository Name') }}</label>
						<input v-model="createRepoModal.name" type="text" placeholder="my-project" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
					</div>
					<div>
						<label class="block font-medium mb-1">{{ __('Description (optional)') }}</label>
						<input v-model="createRepoModal.description" type="text" placeholder="Project description" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
					</div>
					<div class="grid grid-cols-2 gap-3">
						<div>
							<label class="block font-medium mb-1">{{ __('Visibility') }}</label>
							<select v-model="createRepoModal.visibility" class="w-full rounded border border-gray-300 px-2 py-1.5 bg-white dark:bg-gray-800">
								<option value="private">{{ __('Private') }}</option>
								<option value="public">{{ __('Public') }}</option>
							</select>
						</div>
						<div>
							<label class="block font-medium mb-1">{{ __('Organization (optional)') }}</label>
							<input v-model="createRepoModal.org" type="text" placeholder="Personal account" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
						</div>
					</div>
					<label class="flex items-center gap-2 cursor-pointer">
						<input v-model="createRepoModal.auto_init" type="checkbox" class="rounded" />
						<span>{{ __('Initialize with a README.md') }}</span>
					</label>
				</div>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="createRepoModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" :loading="createRepoModal.loading" @click="submitCreateRepo">{{ __('Create & Connect') }}</Button>
				</div>
			</div>
		</div>

		<!-- Selective Upload Modal -->
		<div v-if="selectiveUploadModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-lg rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold">{{ __('Upload Files & Folders') }}</h3>
				<div class="flex flex-wrap gap-2">
					<Button size="sm" variant="outline" @click="folderInput?.click()">{{ __('Upload Entire Folder') }}</Button>
					<Button size="sm" variant="outline" @click="singleFileInput?.click()">{{ __('Select Individual Files') }}</Button>
				</div>
				<div v-if="selectiveUploadModal.items.length" class="space-y-2">
					<div class="flex items-center justify-between text-xs text-gray-600">
						<span>{{ __('Selected Files:') }} {{ selectiveUploadModal.items.filter(i => i.checked).length }} / {{ selectiveUploadModal.items.length }}</span>
						<button type="button" class="text-blue-600 hover:underline" @click="selectiveUploadModal.items = []">{{ __('Clear All') }}</button>
					</div>
					<div class="max-h-56 overflow-y-auto rounded border border-gray-200 divide-y text-xs">
						<label
							v-for="(item, idx) in selectiveUploadModal.items"
							:key="item.path + idx"
							class="flex items-center justify-between gap-2 px-2.5 py-1.5 hover:bg-gray-50 dark:hover:bg-gray-800 cursor-pointer"
						>
							<div class="flex items-center gap-2 min-w-0">
								<input v-model="item.checked" type="checkbox" class="rounded" />
								<span class="truncate">{{ item.path }}</span>
							</div>
							<button type="button" class="text-red-500 hover:underline shrink-0" @click.prevent="selectiveUploadModal.items.splice(idx, 1)">✕</button>
						</label>
					</div>
				</div>
				<div v-else class="rounded border border-dashed border-gray-300 p-4 text-center text-xs text-gray-500">
					{{ __('Choose "Upload Entire Folder" or "Select Individual Files" to stage files for upload.') }}
				</div>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="selectiveUploadModal.open = false">{{ __('Cancel') }}</Button>
					<Button
						size="sm"
						variant="solid"
						:disabled="!selectiveUploadModal.items.some(i => i.checked)"
						:loading="uploadingFolder"
						@click="confirmSelectiveUpload"
					>
						{{ __('Upload Selected') }}
					</Button>
				</div>
			</div>
		</div>

		<!-- GitHub Commit & Push Modal -->
		<div v-if="commitPushModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-md rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold">{{ __('Commit & Push to GitHub') }}</h3>
				<div class="space-y-3 text-xs">
					<div class="rounded bg-gray-50 dark:bg-gray-800 px-3 py-2">
						<span class="font-medium">{{ __('Branch:') }}</span> {{ ghBranch }}
					</div>
					<div>
						<label class="block font-medium mb-1">{{ __('Commit Message') }}</label>
						<input v-model="commitPushModal.message" type="text" placeholder="Update workspace files" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
					</div>
					<div class="grid grid-cols-2 gap-3">
						<div>
							<label class="block font-medium mb-1">{{ __('Destination Directory (optional)') }}</label>
							<input v-model="commitPushModal.destDir" type="text" placeholder="e.g. src/python" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
						</div>
						<div>
							<label class="block font-medium mb-1">{{ __('If File Exists') }}</label>
							<select v-model="commitPushModal.conflictMode" class="w-full rounded border border-gray-300 px-2 py-1.5 bg-white dark:bg-gray-800">
								<option value="overwrite">{{ __('Overwrite') }}</option>
								<option value="skip">{{ __('Skip') }}</option>
							</select>
						</div>
					</div>
					<div v-if="commitPushModal.items.length" class="space-y-1.5">
						<div class="flex items-center justify-between text-gray-600">
							<span class="font-medium">{{ __('Select Files / Folders to Push') }} ({{ commitPushModal.items.filter(i => i.checked).length }}/{{ commitPushModal.items.length }})</span>
							<button type="button" class="text-blue-600 hover:underline" @click="commitPushModal.items.forEach(i => i.checked = !i.checked)">{{ __('Toggle All') }}</button>
						</div>
						<div class="max-h-48 overflow-y-auto rounded border border-gray-200 divide-y">
							<label
								v-for="item in commitPushModal.items"
								:key="item.path"
								class="flex items-center gap-2 py-1.5 pr-2.5 hover:bg-gray-50 dark:hover:bg-gray-800 cursor-pointer"
								:style="{ paddingLeft: `${(item.depth || 0) * 14 + 10}px` }"
							>
								<input
									:checked="item.checked"
									type="checkbox"
									class="rounded"
									@change="togglePushItem(item, $event.target.checked)"
								/>
								<span class="text-[11px]">{{ item.type === 'folder' ? '📁' : '📄' }}</span>
								<span class="truncate" :class="item.type === 'folder' ? 'font-semibold' : ''">{{ item.name || item.path }}</span>
							</label>
						</div>
					</div>
				</div>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="commitPushModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" :loading="ghSyncing === 'push'" @click="submitCommitPush">{{ __('Commit & Push') }}</Button>
				</div>
			</div>
		</div>

		<!-- GitHub Pull Modal -->
		<div v-if="pullModal.open" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
			<div class="w-full max-w-md rounded-xl border border-gray-200 bg-white dark:bg-gray-900 p-5 shadow-xl space-y-4 text-gray-900 dark:text-gray-100">
				<h3 class="text-sm font-semibold">{{ __('Pull from GitHub') }}</h3>
				<div class="space-y-3 text-xs">
					<div class="rounded bg-gray-50 dark:bg-gray-800 px-3 py-2">
						<span class="font-medium">{{ __('Branch:') }}</span> {{ ghBranch }}
					</div>
					<div>
						<label class="block font-medium mb-1">{{ __('Specific File or Folder Path (optional)') }}</label>
						<input v-model="pullModal.targetPath" type="text" placeholder="Leave empty to pull entire repository" class="w-full rounded border border-gray-300 px-2.5 py-1.5 bg-white dark:bg-gray-800" />
					</div>
				</div>
				<div class="flex justify-end gap-2">
					<Button size="sm" variant="outline" @click="pullModal.open = false">{{ __('Cancel') }}</Button>
					<Button size="sm" variant="solid" :loading="ghSyncing === 'pull'" @click="submitPull">{{ __('Pull') }}</Button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'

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
import { Badge, Button, call, toast } from 'frappe-ui'
import * as monaco from 'monaco-editor'
import WorkspaceTreeNode from './WorkspaceTreeNode.vue'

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
const currentWorkspaceName = ref('')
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
			dirtyFiles.value[activeFile.value] = true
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

async function ensureWorkspace() {
	if (currentWorkspaceName.value) return currentWorkspaceName.value
	const course =
		(typeof props.course === 'string' ? props.course : props.course?.name) ||
		route.params.courseName ||
		route.query.course ||
		null
	const batch =
		(typeof props.batch === 'string' ? props.batch : props.batch?.name) ||
		route.params.batchName ||
		route.query.batch ||
		null
	if (!course) return ''
	try {
		const ws = await call('lms.ide_integration.api.launch.get_assigned_workspace', {
			course,
			batch,
		})
		if (ws?.name) {
			currentWorkspaceName.value = ws.name
		}
	} catch (e) {
		// Workspace may not be enabled for this course/batch
	}
	return currentWorkspaceName.value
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
	await ensureWorkspace()
	await refreshWorkspaceTree()
	await refreshHistory()
})

onBeforeUnmount(() => {
	if (editorInstance) editorInstance.dispose()
})
const folderInput = ref(null)
const singleFileInput = ref(null)
const uploadingFolder = ref(false)
const uploadConflictMode = ref('merge')
const uploadTargetFolder = ref('')
const uploadProgress = ref({ active: false, current: 0, total: 0 })

const workspaceTree = ref([])
const explorerCounts = ref({ files: 0, folders: 0 })
const treeLoading = ref(false)
const treeError = ref('')
const expandedFolders = ref({})
const selectedFolder = ref('')
const dirtyFiles = ref({})
const checkedPaths = ref({})

function toggleCheck(node) {
	checkedPaths.value[node.path] = !checkedPaths.value[node.path]
}

async function handleDropFiles({ event, targetFolder }) {
	const fileList = Array.from(event.dataTransfer?.files || [])
	if (!fileList.length) return
	await uploadFileList(fileList, targetFolder || '')
}

const contextMenu = ref({ open: false, x: 0, y: 0, node: null })
const itemModal = ref({ open: false, mode: 'create_file', title: '', value: '', basePath: '', loading: false })
const deleteModal = ref({ open: false, path: '', isFolder: false, hasUnsaved: false, loading: false })
const createRepoModal = ref({
	open: false,
	name: '',
	description: '',
	visibility: 'private',
	org: '',
	auto_init: true,
	loading: false,
})
const selectiveUploadModal = ref({ open: false, items: [] })
const commitPushModal = ref({ open: false, message: 'Update workspace files', items: [] })
const pullModal = ref({ open: false, targetPath: '' })

function flattenTreePaths(nodes, depth = 0, acc = []) {
	for (const n of nodes || []) {
		acc.push({ path: n.path, name: n.name, type: n.type, depth })
		if (n.children?.length) flattenTreePaths(n.children, depth + 1, acc)
	}
	return acc
}

function togglePushItem(item, checked) {
	item.checked = checked
	if (item.type === 'folder') {
		const prefix = item.path + '/'
		for (const other of commitPushModal.value.items) {
			if (other.path.startsWith(prefix)) {
				other.checked = checked
			}
		}
	}
}

function openPullModal() {
	pullModal.value = { open: true, targetPath: '' }
}

async function submitPull() {
	pullModal.value.open = false
	await pullGitHubRepo(pullModal.value.targetPath)
}

function openCreateRepoModal() {
	createRepoModal.value = {
		open: true,
		name: '',
		description: '',
		visibility: 'private',
		org: '',
		auto_init: true,
		loading: false,
	}
}

async function submitCreateRepo() {
	const name = (createRepoModal.value.name || '').trim()
	if (!name) {
		toast.error(__('Repository name is required.'))
		return
	}
	const course =
		(typeof props.course === 'string' ? props.course : props.course?.name) ||
		route.params.courseName ||
		route.query.course ||
		null
	const batch =
		(typeof props.batch === 'string' ? props.batch : props.batch?.name) ||
		route.params.batchName ||
		route.query.batch ||
		null
	createRepoModal.value.loading = true
	try {
		const payload = {
			name,
			description: (createRepoModal.value.description || '').trim(),
			visibility: createRepoModal.value.visibility,
			auto_init: createRepoModal.value.auto_init ? 1 : 0,
			org: (createRepoModal.value.org || '').trim(),
		}
		if (course) payload.course = course
		if (batch) payload.batch = batch
		const created = await call('lms.lms.github_api.create_github_repository', payload)
		if (created?.full_name) {
			await call('lms.lms.github_api.link_github_repository', {
				repo_full_name: created.full_name,
				course,
				batch,
			})
			toast.success(__('Repository "{0}" created and connected!', [created.full_name]))
			createRepoModal.value.open = false
			await loadGitHubState()
		}
	} catch (err) {
		toast.error(err?.message || __('Failed to create repository.'))
	} finally {
		createRepoModal.value.loading = false
	}
}

function openSelectiveUploadModal() {
	selectiveUploadModal.value = { open: true, items: [] }
}

async function confirmSelectiveUpload() {
	const selectedFiles = selectiveUploadModal.value.items.filter((i) => i.checked).map((i) => i.file)
	if (!selectedFiles.length) return
	selectiveUploadModal.value.open = false
	await uploadFileList(selectedFiles, uploadTargetFolder.value)
	uploadTargetFolder.value = ''
}

function openCommitPushModal() {
	const checked = Object.keys(checkedPaths.value).filter((k) => checkedPaths.value[k])
	const allNodes = workspaceTree.value.length
		? flattenTreePaths(workspaceTree.value)
		: Object.keys(files.value).map((p) => ({ path: p, name: p, type: 'file', depth: 0 }))
	const items = checked.length
		? allNodes.filter((n) => checked.includes(n.path) || checked.some((c) => n.path.startsWith(c + '/')))
		: allNodes
	commitPushModal.value = {
		open: true,
		message: 'Update workspace files',
		destDir: '',
		conflictMode: 'overwrite',
		items: items.map((n) => ({ ...n, checked: true })),
	}
}

async function submitCommitPush() {
	const selected = commitPushModal.value.items.filter((i) => i.checked).map((i) => i.path)
	if (!selected.length) {
		toast.error(__('Select at least one file or folder to push.'))
		return
	}
	commitPushModal.value.open = false
	const wsName = await ensureWorkspace()
	if (!wsName || !ghStatus.value?.linked_repository) {
		await pushGitHubRepo(commitPushModal.value.message, selected)
		return
	}
	ghSyncing.value = 'push'
	try {
		const res = await call('lms.lms.github_api.push_selected_to_github', {
			workspace_name: wsName,
			repo_full_name: ghStatus.value.linked_repository,
			branch: ghBranch.value || 'main',
			selected_paths: JSON.stringify(selected),
			dest_dir: commitPushModal.value.destDir || '',
			commit_message: commitPushModal.value.message || 'Update workspace files',
			conflict_mode: commitPushModal.value.conflictMode || 'overwrite',
		})
		const pushedCount = res?.pushed?.length || 0
		const skippedCount = res?.skipped?.length || 0
		const failedCount = res?.failed?.length || 0
		if (pushedCount > 0) toast.success(__('Pushed {0} file(s) to GitHub.', [pushedCount]))
		if (skippedCount > 0) toast.info(__('Skipped {0} existing file(s).', [skippedCount]))
		if (failedCount > 0) toast.error(__('{0} file(s) failed to push.', [failedCount]))
	} catch (err) {
		toast.error(err?.message || __('Failed to push selected files.'))
	} finally {
		ghSyncing.value = null
	}
}

function closeContextMenu() {
	contextMenu.value.open = false
}

if (typeof window !== 'undefined') {
	window.addEventListener('click', closeContextMenu)
}

async function refreshWorkspaceTree() {
	const wsName = await ensureWorkspace()
	if (!wsName) return
	treeLoading.value = true
	treeError.value = ''
	try {
		const res = await call('lms.ide_integration.api.workspace.get_workspace_file_tree', {
			workspace_name: wsName,
		})
		workspaceTree.value = res?.tree || []
		explorerCounts.value = {
			files: res?.file_count || 0,
			folders: res?.folder_count || 0,
		}
	} catch (err) {
		treeError.value = err?.message || __('Failed to load workspace explorer.')
	} finally {
		treeLoading.value = false
	}
}

function toggleFolder(node) {
	selectedFolder.value = node.path
	expandedFolders.value[node.path] = !expandedFolders.value[node.path]
}

async function openWorkspaceFile(node) {
	const ext = (node.name.split('.').pop() || '').toLowerCase()
	const binaryExts = new Set(['vsix', 'zip', 'tar', 'gz', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'ico', 'pdf', 'exe', 'bin', 'pyc', 'woff', 'woff2', 'ttf'])
	if (binaryExts.has(ext)) {
		toast.error(__('Binary files cannot be opened in the text editor.'))
		return
	}
	const wsName = await ensureWorkspace()
	if (!wsName) return
	try {
		const res = await call('lms.ide_integration.api.workspace.read_workspace_file', {
			workspace_name: wsName,
			file_path: node.path,
		})
		files.value[node.path] = res?.content ?? ''
		activeFile.value = node.path
		dirtyFiles.value[node.path] = false
		if (editorInstance) {
			const ext = (node.name.split('.').pop() || '').toLowerCase()
			const langMap = { py: 'python', js: 'javascript', ts: 'typescript', html: 'html', css: 'css', json: 'json', md: 'markdown' }
			const model = editorInstance.getModel()
			if (model && langMap[ext]) {
				monaco.editor.setModelLanguage(model, langMap[ext])
			}
			editorInstance.setValue(files.value[node.path])
		}
	} catch (err) {
		toast.error(err?.message || __('Failed to open file.'))
	}
}

function openContextMenu({ event, node }) {
	const menuWidth = 200
	const menuHeight = node?.type === 'folder' ? 280 : 180
	const x = Math.max(8, Math.min(event.clientX, window.innerWidth - menuWidth))
	const y = Math.max(8, Math.min(event.clientY, window.innerHeight - menuHeight))
	contextMenu.value = {
		open: true,
		x,
		y,
		node,
	}
}

async function handleContextAction(action) {
	const node = contextMenu.value.node
	closeContextMenu()
	if (!node) return

	if (action === 'open') {
		await openWorkspaceFile(node)
	} else if (action === 'toggle') {
		toggleFolder(node)
	} else if (action === 'new_file') {
		openCreateDialog('file', node.path)
	} else if (action === 'new_folder') {
		openCreateDialog('folder', node.path)
	} else if (action === 'upload_files') {
		uploadTargetFolder.value = node.path
		singleFileInput.value?.click()
	} else if (action === 'upload_folder') {
		uploadTargetFolder.value = node.path
		folderInput.value?.click()
	} else if (action === 'download_folder') {
		await downloadWorkspaceFolder(node.path)
	} else if (action === 'refresh') {
		await refreshWorkspaceTree()
	} else if (action === 'copy_path') {
		navigator.clipboard?.writeText(node.path)
		toast.success(__('Copied path: {0}', [node.path]))
	} else if (action === 'rename') {
		if (dirtyFiles.value[node.path]) {
			toast.error(__('Please save unsaved changes before renaming.'))
		}
		itemModal.value = {
			open: true,
			mode: 'rename',
			title: __('Rename "{0}"', [node.name]),
			value: node.name,
			basePath: node.path,
			loading: false,
		}
	} else if (action === 'download') {
		await downloadWorkspaceItem(node.path)
	} else if (action === 'delete') {
		deleteModal.value = {
			open: true,
			path: node.path,
			isFolder: node.type === 'folder',
			hasUnsaved: !!dirtyFiles.value[node.path],
			loading: false,
		}
	}
}

function openCreateDialog(type, baseFolder = '') {
	itemModal.value = {
		open: true,
		mode: type === 'folder' ? 'create_folder' : 'create_file',
		title: type === 'folder' ? __('New Folder') : __('New File'),
		value: '',
		basePath: baseFolder || '',
		loading: false,
	}
}

async function submitItemModal() {
	const val = (itemModal.value.value || '').trim()
	if (!val) return
	const wsName = await ensureWorkspace()
	if (!wsName) return

	itemModal.value.loading = true
	try {
		if (itemModal.value.mode === 'create_file') {
			const targetPath = itemModal.value.basePath ? `${itemModal.value.basePath}/${val}` : val
			await call('lms.ide_integration.api.workspace.create_workspace_file', {
				workspace_name: wsName,
				file_path: targetPath,
				content: '',
			})
			if (itemModal.value.basePath) expandedFolders.value[itemModal.value.basePath] = true
			await refreshWorkspaceTree()
			await openWorkspaceFile({ name: val, path: targetPath, type: 'file' })
		} else if (itemModal.value.mode === 'create_folder') {
			const targetPath = itemModal.value.basePath ? `${itemModal.value.basePath}/${val}` : val
			await call('lms.ide_integration.api.workspace.create_workspace_folder', {
				workspace_name: wsName,
				folder_path: targetPath,
			})
			if (itemModal.value.basePath) expandedFolders.value[itemModal.value.basePath] = true
			expandedFolders.value[targetPath] = true
			await refreshWorkspaceTree()
		} else if (itemModal.value.mode === 'rename') {
			const oldPath = itemModal.value.basePath
			const parts = oldPath.split('/')
			parts[parts.length - 1] = val
			const newPath = parts.join('/')
			await call('lms.ide_integration.api.workspace.rename_workspace_item', {
				workspace_name: wsName,
				old_path: oldPath,
				new_path: newPath,
			})
			if (activeFile.value === oldPath) {
				files.value[newPath] = files.value[oldPath]
				delete files.value[oldPath]
				activeFile.value = newPath
			}
			await refreshWorkspaceTree()
		}
		itemModal.value.open = false
	} catch (err) {
		toast.error(err?.message || __('Operation failed.'))
	} finally {
		itemModal.value.loading = false
	}
}

async function confirmDelete() {
	const wsName = await ensureWorkspace()
	if (!wsName) return
	deleteModal.value.loading = true
	try {
		if (deleteModal.value.isFolder) {
			await call('lms.ide_integration.api.workspace.delete_workspace_folder', {
				workspace_name: wsName,
				folder_path: deleteModal.value.path,
			})
			if (activeFile.value.startsWith(deleteModal.value.path + '/')) {
				delete files.value[activeFile.value]
				activeFile.value = ''
				if (editorInstance) editorInstance.setValue('')
			}
		} else {
			await call('lms.ide_integration.api.workspace.delete_workspace_file', {
				workspace_name: wsName,
				file_path: deleteModal.value.path,
			})
			delete files.value[deleteModal.value.path]
			if (activeFile.value === deleteModal.value.path) {
				activeFile.value = ''
				if (editorInstance) editorInstance.setValue('')
			}
		}
		deleteModal.value.open = false
		toast.success(__('Deleted successfully.'))
		await refreshWorkspaceTree()
	} catch (err) {
		toast.error(err?.message || __('Failed to delete.'))
	} finally {
		deleteModal.value.loading = false
	}
}

async function downloadWorkspaceItem(filePath) {
	const wsName = await ensureWorkspace()
	if (!wsName) return
	try {
		const res = await call('lms.ide_integration.api.workspace.download_workspace_file', {
			workspace_name: wsName,
			file_path: filePath,
		})
		const bytes = Uint8Array.from(atob(res.content_base64 || ''), (c) => c.charCodeAt(0))
		const blob = new Blob([bytes])
		const url = URL.createObjectURL(blob)
		const a = document.createElement('a')
		a.href = url
		a.download = res.filename || 'file'
		a.click()
		URL.revokeObjectURL(url)
	} catch (err) {
		toast.error(err?.message || __('Failed to download file.'))
	}
}

async function downloadWorkspaceFolder(folderPath = '') {
	const wsName = await ensureWorkspace()
	if (!wsName) return
	try {
		const res = await call('lms.ide_integration.api.workspace.download_workspace_folder', {
			workspace_name: wsName,
			folder_path: folderPath,
		})
		const bytes = Uint8Array.from(atob(res.content_base64 || ''), (c) => c.charCodeAt(0))
		const blob = new Blob([bytes], { type: 'application/zip' })
		const url = URL.createObjectURL(blob)
		const a = document.createElement('a')
		a.href = url
		a.download = res.filename || 'workspace.zip'
		a.click()
		URL.revokeObjectURL(url)
	} catch (err) {
		toast.error(err?.message || __('Failed to download folder.'))
	}
}

async function handleSingleFileUpload(event) {
	const fileList = Array.from(event.target?.files || [])
	if (!fileList.length) return
	if (selectiveUploadModal.value.open) {
		const staged = fileList.map((file) => ({
			path: file.webkitRelativePath || file.name,
			file,
			checked: true,
		}))
		selectiveUploadModal.value.items.push(...staged)
		if (event.target) event.target.value = ''
		return
	}
	await uploadFileList(fileList, uploadTargetFolder.value)
	uploadTargetFolder.value = ''
	if (event.target) event.target.value = ''
}

const handleFolderUpload = async (event) => {
	const fileList = Array.from(event.target?.files || [])
	if (!fileList.length) return
	if (selectiveUploadModal.value.open) {
		const ignoredSegments = new Set(['.git', 'node_modules', '__pycache__', '.venv', 'venv'])
		const staged = fileList
			.filter((file) => !(file.webkitRelativePath || file.name || '').split('/').some((seg) => ignoredSegments.has(seg)))
			.map((file) => ({
				path: file.webkitRelativePath || file.name,
				file,
				checked: true,
			}))
		selectiveUploadModal.value.items.push(...staged)
		if (event.target) event.target.value = ''
		return
	}
	await uploadFileList(fileList, '')
	if (event.target) event.target.value = ''
}

async function uploadFileList(fileList, targetFolder = '') {
	const wsName = await ensureWorkspace()
	if (!wsName) {
		toast.error(__('Workspace is not ready yet.'))
		return
	}

	const ignoredSegments = new Set(['.git', 'node_modules', '__pycache__', '.venv', 'venv'])
	const filteredList = fileList.filter((file) => {
		const rel = file.webkitRelativePath || file.name || ''
		return !rel.split('/').some((seg) => ignoredSegments.has(seg))
	})
	if (!filteredList.length) {
		toast.error(__('No uploadable files found in the selected folder.'))
		return
	}

	uploadingFolder.value = true
	uploadProgress.value = { active: true, current: 0, total: filteredList.length }
	let uploadedCount = 0
	let failedItems = []

	try {
		let firstRelPath = ''
		const chunkSize = 15
		for (let i = 0; i < filteredList.length; i += chunkSize) {
			const chunk = filteredList.slice(i, i + chunkSize)
			const payload = await Promise.all(
				chunk.map(
					(file) =>
						new Promise((resolve) => {
							const relPath = file.webkitRelativePath || file.name
							if (!firstRelPath) firstRelPath = relPath
							const reader = new FileReader()
							reader.onload = () => {
								const result = reader.result || ''
								const base64 = typeof result === 'string' ? result.split(',')[1] || '' : ''
								try {
									const decoded = atob(base64)
									if (!/[\x00-\x08\x0E-\x1F]/.test(decoded)) {
										files.value[relPath] = decoded
									}
								} catch {}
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
				conflict_mode: uploadConflictMode.value,
				target_folder: targetFolder,
			})
			uploadedCount += res?.uploaded?.length || 0
			if (res?.failed?.length) {
				failedItems.push(...res.failed)
			}
			uploadProgress.value.current = Math.min(i + chunk.length, fileList.length)
		}

		await refreshWorkspaceTree()
		if (firstRelPath && files.value[firstRelPath] !== undefined) {
			activeFile.value = firstRelPath
		}
		if (uploadedCount > 0) {
			toast.success(__('Uploaded {0} file(s) to workspace.', [uploadedCount]))
		}
		if (failedItems.length > 0) {
			const reasons = failedItems.slice(0, 3).map((f) => `${f.path}: ${f.error}`).join('; ')
			toast.error(__('{0} file(s) failed: {1}', [failedItems.length, reasons]))
		}
		await refreshProjects()
	} catch (err) {
		toast.error(err?.message || __('Failed to upload folder.'))
	} finally {
		uploadingFolder.value = false
		uploadProgress.value.active = false
	}
}
const ghStatus = ref(null)
const ghBranches = ref([])
const ghBranch = ref('main')
const ghSyncing = ref(null)

async function loadGitHubState() {
	const course = typeof props.course === 'string' ? props.course : props.course?.name || route.params.courseName || null
	const batch = typeof props.batch === 'string' ? props.batch : props.batch?.name || route.params.batchName || null
	if (!course && !batch) return
	try {
		const res = await call('lms.lms.github_api.get_github_status', { course, batch })
		ghStatus.value = res
		if (res?.enabled && res?.connected && res?.linked_repository) {
			const bRes = await call('lms.ide_integration.api.github_workspace.list_github_branches', {
				repo_full_name: res.linked_repository,
			})
			ghBranches.value = Array.isArray(bRes) ? bRes : []
			if (ghBranches.value.length && !ghBranches.value.includes(ghBranch.value)) {
				ghBranch.value = ghBranches.value[0]
			}
		}
	} catch {}
}

async function createGitHubBranch() {
	if (!ghStatus.value?.linked_repository) return
	const name = window.prompt(__('Enter new branch name (from {0}):', [ghBranch.value || 'main']))
	if (!name) return
	try {
		await call('lms.lms.github_api.create_github_branch', {
			repo_full_name: ghStatus.value.linked_repository,
			branch_name: name,
			base_branch: ghBranch.value || 'main',
		})
		await loadGitHubState()
		ghBranch.value = name
		toast.success(__('Created branch {0}', [name]))
	} catch (err) {
		toast.error(err?.message || __('Failed to create branch'))
	}
}

async function pullGitHubRepo() {
	if (!ghStatus.value?.linked_repository) return
	ghSyncing.value = 'pull'
	try {
		await call('lms.ide_integration.api.github_workspace.pull_github_to_workspace', {
			workspace_name: currentWorkspaceName.value,
			repo_full_name: ghStatus.value.linked_repository,
			branch: ghBranch.value || 'main',
		})
		toast.success(__('Pulled {0} ({1})', [ghStatus.value.linked_repository, ghBranch.value || 'main']))
		await refreshProjects()
	} catch (err) {
		toast.error(err?.message || __('Failed to pull from GitHub'))
	} finally {
		ghSyncing.value = null
	}
}

async function pushGitHubRepo() {
	if (!ghStatus.value?.linked_repository) return
	const msg = window.prompt(__('Enter commit message:'), 'Updated project files')
	if (!msg) return
	ghSyncing.value = 'push'
	try {
		await call('lms.ide_integration.api.github_workspace.push_workspace_to_github', {
			workspace_name: currentWorkspaceName.value,
			commit_message: msg,
			branch: ghBranch.value || 'main',
		})
		toast.success(__('Pushed to {0} ({1})', [ghStatus.value.linked_repository, ghBranch.value || 'main']))
	} catch (err) {
		toast.error(err?.message || __('Failed to push to GitHub'))
	} finally {
		ghSyncing.value = null
	}
}

onMounted(() => {
	loadGitHubState()
})
</script>
