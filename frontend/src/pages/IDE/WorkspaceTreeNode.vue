<template>
	<div>
		<div
			class="group flex items-center gap-1.5 rounded px-1.5 py-1 text-xs cursor-pointer select-none transition-colors"
			:class="
				isSelected
					? 'bg-surface-gray-2 font-semibold text-ink-gray-9'
					: 'text-ink-gray-7 hover:bg-surface-gray-1'
			"
			:style="{ paddingLeft: `${depth * 12 + 6}px` }"
			@click="onClick"
			@contextmenu.prevent="$emit('context-menu', { event: $event, node })"
			@dragover.prevent
			@drop.prevent="onDrop"
		>
			<input
				type="checkbox"
				class="h-3 w-3 rounded border-gray-300 shrink-0"
				:checked="!!checkedPaths[node.path]"
				@click.stop
				@change="$emit('toggle-check', node)"
			/>
			<span v-if="node.type === 'folder'" class="w-3.5 text-center text-[10px] text-ink-gray-5 shrink-0">
				{{ isExpanded ? '▾' : '▸' }}
			</span>
			<span v-else class="w-3.5 shrink-0"></span>

			<span class="shrink-0 text-[12px]" aria-hidden="true">{{ icon }}</span>

			<span class="truncate flex-1">{{ node.name }}</span>

			<span
				v-if="node.type === 'file' && dirtyFiles?.[node.path]"
				class="w-1.5 h-1.5 rounded-full bg-amber-500 shrink-0"
				:title="__('Unsaved changes')"
			></span>
		</div>

		<div v-if="node.type === 'folder' && isExpanded && node.children?.length">
			<WorkspaceTreeNode
				v-for="child in node.children"
				:key="child.path"
				:node="child"
				:depth="depth + 1"
				:expanded-folders="expandedFolders"
				:selected-path="selectedPath"
				:active-file="activeFile"
				:dirty-files="dirtyFiles"
				:checked-paths="checkedPaths"
				@select-file="$emit('select-file', $event)"
				@toggle-folder="$emit('toggle-folder', $event)"
				@context-menu="$emit('context-menu', $event)"
				@toggle-check="$emit('toggle-check', $event)"
				@drop-files="$emit('drop-files', $event)"
			/>
		</div>
	</div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
	node: { type: Object, required: true },
	depth: { type: Number, default: 0 },
	expandedFolders: { type: Object, required: true },
	selectedPath: { type: String, default: '' },
	activeFile: { type: String, default: '' },
	dirtyFiles: { type: Object, default: () => ({}) },
	checkedPaths: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['select-file', 'toggle-folder', 'context-menu', 'toggle-check', 'drop-files'])

const isExpanded = computed(() => !!props.expandedFolders[props.node.path])
const isSelected = computed(
	() => props.activeFile === props.node.path || props.selectedPath === props.node.path
)

const icon = computed(() => {
	if (props.node.type === 'folder') {
		return isExpanded.value ? '📂' : '📁'
	}
	const ext = (props.node.name.split('.').pop() || '').toLowerCase()
	const map = {
		py: '🐍',
		js: '📜',
		ts: '📘',
		vue: '💚',
		html: '🌐',
		css: '🎨',
		json: '📋',
		md: '📝',
		txt: '📄',
		sh: '⚙️',
		sql: '🗄️',
	}
	return map[ext] || '📄'
})

function onClick() {
	if (props.node.type === 'folder') {
		emit('toggle-folder', props.node)
	} else {
		emit('select-file', props.node)
	}
}

function onDrop(event) {
	const targetFolder = props.node.type === 'folder' ? props.node.path : props.node.path.split('/').slice(0, -1).join('/')
	emit('drop-files', { event, targetFolder })
}
</script>
