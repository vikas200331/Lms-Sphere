<template>
	<div class="">
		<CollapsibleSection :label="__('Visibility')">
			<div class="flex flex-col gap-y-4">
				<BooleanSwitch
					size="sm"
					v-model="doc.upcoming"
					:label="__('Upcoming')"
					:description="__('Not yet open for enrollment.')"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					size="sm"
					v-model="doc.featured"
					:label="__('Featured')"
					:description="__('Highlight on the homepage.')"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					size="sm"
					v-model="selfEnrollment"
					:label="__('Self enrollment')"
					:description="__('Let users enroll themselves.')"
				/>
			</div>
		</CollapsibleSection>

		<CollapsibleSection :label="__('Practical Learning & IDE Configuration')">
			<div class="flex flex-col gap-y-4">
				<BooleanSwitch
					size="sm"
					v-model="doc.enable_elab"
					:label="__('Enable e-Lab')"
					:description="__('Enable the online programming laboratory for this course.')"
					@update:modelValue="(v) => { if (!v) doc.enable_ide_workspace = 0; markDirty() }"
				/>
				<BooleanSwitch
					v-if="doc.enable_elab"
					size="sm"
					v-model="doc.enable_ide_workspace"
					:label="__('Enable IDE Workspace')"
					:description="__('Allow students to use the browser & external IDE Workspace (VS Code) in this course.')"
					@update:modelValue="markDirty()"
				/>
				<FormControl
					v-if="doc.enable_elab && doc.enable_ide_workspace"
					v-model="doc.allowed_ide_environments"
					type="text"
					:label="__('Allowed IDE Environments')"
					placeholder="vscode, vscode_web"
					:description="__('Comma-separated: vscode, vscode_web')"
					variant="outline"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					v-if="doc.enable_elab && doc.enable_ide_workspace"
					size="sm"
					v-model="doc.enable_code_execution"
					:label="__('Enable Code Execution')"
					:description="__('Allow sandboxed code execution for this course.')"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					v-if="doc.enable_elab && doc.enable_ide_workspace"
					size="sm"
					v-model="doc.enable_git_integration"
					:label="__('Enable Git Integration')"
					:description="__('Allow Git repository sync for student workspaces.')"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					v-if="doc.enable_elab && doc.enable_ide_workspace"
					size="sm"
					v-model="doc.enable_assignment_submission"
					:label="__('Enable Assignment Submission')"
					:description="__('Allow students to submit practical assignments from IDE.')"
					@update:modelValue="markDirty()"
				/>
				<FormControl
					v-if="doc.enable_elab"
					v-model="doc.supported_programming_languages"
					type="text"
					:label="__('Supported Programming Languages')"
					placeholder="Python, Java, C, C++, SQL"
					:description="__('Comma-separated: Python, Java, C, C++, SQL')"
					variant="outline"
					@update:modelValue="markDirty()"
				/>
				<BooleanSwitch
					v-if="doc.enable_elab"
					size="sm"
					v-model="doc.allow_batch_level_customization"
					:label="__('Allow Batch-Level Customization')"
					:description="__('Allow batches to customize or restrict lab settings within course limits.')"
					@update:modelValue="markDirty()"
				/>
			</div>
		</CollapsibleSection>

		<CollapsibleSection :label="__('New Content Release Mode')">
			<div class="flex flex-col gap-y-4">
				<FormControl
					v-model="doc.content_release_mode"
					type="select"
					:label="__('Release Mode for Added Content')"
					:description="
						__(
							'Controls how newly added chapters and lessons are released once this course is published.'
						)
					"
					:options="[
						{ label: __('None (Publish immediately)'), value: 'None' },
						{ label: __('Teacher Can Publish'), value: 'Teacher Can Publish' },
						{ label: __('Principal Approval Required'), value: 'Principal Approval Required' },
						{ label: __('Teacher Choice'), value: 'Teacher Choice' },
					]"
					variant="outline"
					@update:modelValue="markDirty()"
				/>
			</div>
		</CollapsibleSection>

		<CollapsibleSection :label="__('Expiry Settings')">
			<div class="flex flex-col gap-y-4">
				<FormControl
					v-model="doc.start_date"
					type="date"
					:label="__('Start Date')"
					variant="outline"
					@update:modelValue="markDirty()"
					@input="markDirty()"
				/>
				<FormControl
					v-model="doc.validity_days"
					type="number"
					min="0"
					:label="__('Validity Days')"
					:description="__('Number of days after the Start Date before this course expires.')"
					variant="outline"
					@update:modelValue="markDirty()"
					@input="markDirty()"
				/>
				<Button
					v-if="doc.start_date || doc.validity_days || doc.expiry_date"
					variant="outline"
					size="sm"
					@click="resetExpirySettings"
				>
					{{ __('Reset Expiry') }}
				</Button>
			</div>
		</CollapsibleSection>

		<CollapsibleSection :label="__('Pricing and certification')">
			<div class="flex flex-col gap-y-4">
				<BooleanSwitch
					size="sm"
					:modelValue="Boolean(doc?.paid_course)"
					:label="__('Paid course')"
					:description="__('Charge learners to enroll in this course.')"
					@update:modelValue="setPaidCourse"
				/>

				<template v-if="doc?.paid_course">
					<Link
						v-model="doc.currency"
						doctype="Currency"
						:label="__('Currency')"
						:filters="{ enabled: 1 }"
						:placeholder="__('Select currency')"
						variant="outline"
						:required="true"
						@update:modelValue="markDirty()"
					/>
					<FormControl
						v-model="doc.course_price"
						type="number"
						min="0"
						:label="__('Course price')"
						variant="outline"
						:required="true"
						@input="markDirty()"
					/>
					<div class="border-t -mx-5" />
					<BooleanSwitch
						size="sm"
						v-model="doc.enable_certification"
						:label="__('Completion certificate')"
						:description="
							__('Issue a free certificate when learners complete the course.')
						"
						@update:modelValue="markDirty()"
					/>
				</template>

				<template v-else>
					<div class="border-t -mx-5" />
					<BooleanSwitch
						size="sm"
						v-model="doc.enable_certification"
						:label="__('Completion certificate')"
						:description="
							__('Issue a free certificate when learners complete the course.')
						"
						@update:modelValue="markDirty()"
					/>
					<BooleanSwitch
						size="sm"
						:modelValue="doc.paid_certificate"
						:label="__('Paid certificate')"
						:description="
							__(
								'Sell an evaluator-graded certificate alongside this free course.'
							)
						"
						@update:modelValue="setPaidCertificate"
					/>
					<template v-if="doc.paid_certificate">
						<Link
							v-model="doc.currency"
							doctype="Currency"
							:label="__('Currency')"
							:filters="{ enabled: 1 }"
							:placeholder="__('Select currency')"
							variant="outline"
							:required="true"
							@update:modelValue="markDirty()"
						/>
						<FormControl
							v-model="doc.course_price"
							type="number"
							min="0"
							:label="__('Certificate price')"
							variant="outline"
							:required="true"
							@input="markDirty()"
						/>
						<Link
							ref="evaluatorLinkRef"
							v-model="doc.evaluator"
							doctype="Course Evaluator"
							:label="__('Evaluator')"
							:placeholder="__('Select evaluator')"
							variant="outline"
							:onCreate="openEvaluatorModal"
							@update:modelValue="markDirty()"
						/>
						<FormControl
							v-model="doc.timezone"
							type="combobox"
							:label="__('Timezone')"
							:options="timezoneOptions"
							:placeholder="__('Select timezone')"
							variant="outline"
							@update:modelValue="markDirty()"
						/>
					</template>
				</template>
				<div class="border-t -mx-5" />
				<BooleanSwitch
					size="sm"
					v-model="doc.enable_github"
					:label="__('Enable GitHub Integration')"
					:description="
						__('Allow teachers and students to connect GitHub and link repositories to this course.')
					"
					@update:modelValue="markDirty()"
				/>

				<div
					v-if="doc?.enable_certification || doc?.paid_certificate"
					class="flex flex-wrap items-center gap-1 text-p-sm text-ink-gray-6"
				>
					<span>
						{{
							__(
								'Certificates render from a Print Format. Build or customize templates from the desk.'
							)
						}}
					</span>
					<button
						type="button"
						class="font-medium text-ink-gray-8 underline"
						@click="openPrintFormats"
					>
						{{ __('Manage templates') }}
					</button>
				</div>
			</div>
		</CollapsibleSection>
	</div>

	<NewMemberModal
		v-model="showMemberModal"
		:defaultRoles="['batch_evaluator']"
		@created="onEvaluatorCreated"
	/>

	<Dialog
		v-model:open="showPaymentsAppModal"
		:title="__('Payments app required')"
		:actions="[
			{
				label: __('Get the Payments app'),
				variant: 'solid',
				onClick: ({ close }: any) => {
					openPaymentsApp()
					close()
				},
			},
		]"
	>
		<template #default>
			<p class="text-p-base text-ink-gray-7">
				{{
					__(
						'Selling a paid course or certificate needs the Payments app. Install it from the Frappe Marketplace, then turn on pricing here.'
					)
				}}
			</p>
		</template>
	</Dialog>
</template>

<script setup lang="ts">
import { Dialog, FormControl, createResource } from 'frappe-ui'
import BooleanSwitch from '@/components/Controls/BooleanSwitch.vue'
import { computed, inject, ref } from 'vue'
import CollapsibleSection from '@/components/CollapsibleSection.vue'
import Link from '@/components/Controls/Link.vue'
import NewMemberModal from '@/components/Modals/NewMemberModal.vue'
import { useSettings } from '@/stores/settings'
import type { CourseFormContext, Resource } from '@/types'
import { openExternal } from '@/utils/openExternal'

const { resource, markDirty } = inject<CourseFormContext>('courseForm')!
const dayjs = inject('$dayjs') as typeof import('dayjs')

const settingsStore = useSettings()
// Only block when we positively know the app is missing; if settings haven't
// loaded yet, let it through (the backend validation is the hard guard).
const paymentsAppMissing = computed<boolean>(
	() =>
		!!settingsStore.settings.data &&
		!settingsStore.settings.data.is_payments_app_installed
)

const doc = computed(() => resource.doc)
const evaluatorLinkRef = ref<{ reload: () => void } | null>(null)
const showMemberModal = ref<boolean>(false)
const showPaymentsAppModal = ref<boolean>(false)

const publishedOnLabel = computed<string>(() =>
	doc.value?.published_on
		? dayjs(doc.value.published_on).format('DD MMM YYYY')
		: ''
)

const selfEnrollment = computed<boolean>({
	get: () => !resource.doc?.disable_self_learning,
	set: (val: boolean) => {
		if (!resource.doc) return
		resource.doc.disable_self_learning = val ? 0 : 1
		markDirty()
	},
})

function setPaidCourse(val: boolean) {
	if (!resource.doc) return
	if (val && paymentsAppMissing.value) {
		showPaymentsAppModal.value = true
		return
	}
	resource.doc.paid_course = val ? 1 : 0
	// A paid course is already monetized: the paid-certificate flow only
	// applies to free courses, so clear it when switching to paid.
	if (val) resource.doc.paid_certificate = 0
	markDirty()
}

function setPaidCertificate(val: boolean) {
	if (!resource.doc) return
	if (val && paymentsAppMissing.value) {
		showPaymentsAppModal.value = true
		return
	}
	resource.doc.paid_certificate = val ? 1 : 0
	markDirty()
}

function openPaymentsApp() {
	openExternal('https://frappecloud.com/marketplace/apps/payments')
}

const timezoneResource = createResource({
	url: 'frappe.geo.country_info.get_country_timezone_info',
	auto: true,
	transform: (data: { all_timezones: string[] }) => data.all_timezones,
}) as Resource<string[] | null>

const timezoneOptions = computed<{ label: string; value: string }[]>(() =>
	(timezoneResource.data || []).map((tz) => ({ label: tz, value: tz }))
)

function openEvaluatorModal() {
	showMemberModal.value = true
}

function openPrintFormats() {
	openExternal('/app/print-format?doc_type=LMS Certificate')
}

function onEvaluatorCreated(created: { name: string }) {
	if (!resource.doc) return
	resource.doc.evaluator = created.name
	evaluatorLinkRef.value?.reload()
	markDirty()
}

function resetExpirySettings() {
	if (!resource.doc) return
	resource.doc.start_date = null
	resource.doc.validity_days = 0
	resource.doc.expiry_date = null
	markDirty()
}
</script>
