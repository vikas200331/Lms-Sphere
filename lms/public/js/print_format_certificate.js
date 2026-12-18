frappe.ui.form.on("Print Format", {
	refresh(frm) {
		if (!frm.doc.is_original_certificate_template || frm.is_new()) {
			return;
		}

		if (frm.doc.original_certificate_file) {
			frm.add_custom_button(
				__("Analyze Certificate"),
				() => {
					frappe.call({
						method: "lms.lms.certificate_template.analyzer.analyze_certificate_template",
						args: {
							print_format_name: frm.doc.name,
							run_async: 0,
						},
						freeze: true,
						freeze_message: __("Analyzing certificate layout with AI..."),
						callback(r) {
							if (!r.exc) {
								frappe.show_alert({
									message: __("Certificate analyzed successfully."),
									indicator: "green",
								});
								frm.reload_doc();
							}
						},
					});
				},
				__("Certificate Template")
			);
		}

		if (frm.doc.certificate_template_config) {
			frm.add_custom_button(
				__("Configure Field Mappings"),
				() => open_mapping_dialog(frm),
				__("Certificate Template")
			);

			frm.add_custom_button(
				__("Preview & Validate"),
				() => open_preview_dialog(frm),
				__("Certificate Template")
			);
		}
	},

	is_original_certificate_template(frm) {
		if (frm.doc.is_original_certificate_template) {
			frm.set_value("custom_format", 1);
			frm.set_value("pdf_generator", "chrome");
			if (!frm.doc.doc_type) {
				frm.set_value("doc_type", "LMS Certificate");
			}
			if (!frm.doc.html) {
				frm.set_value("html", "<!-- Rendered by Original Certificate PDF Template Engine -->");
			}
		}
	},
});

function open_mapping_dialog(frm) {
	let config = {};
	try {
		config = JSON.parse(frm.doc.certificate_template_config || "{}");
	} catch (e) {
		frappe.msgprint(__("Invalid template configuration JSON."));
		return;
	}

	const mappings = config.dynamic_mappings || [];
	frappe.call({
		method: "lms.lms.certificate_template.api.get_allowed_lms_fields",
		callback(r) {
			const fields = r.message || [];
			const options = fields.map((f) => `${f.fieldname} (${f.label})`).join("\n");

			const d = new frappe.ui.Dialog({
				title: __("Confirm Dynamic Field Mappings"),
				size: "large",
				fields: [
					{
						fieldname: "mappings_table",
						fieldtype: "Table",
						label: __("Detected Dynamic Fields"),
						cannot_add_rows: true,
						data: mappings.map((m, idx) => ({
							idx_ref: idx,
							approved: m.approved ? 1 : 0,
							original_text: m.original_text,
							lms_field: m.lms_field,
							page: m.page,
						})),
						fields: [
							{
								fieldname: "approved",
								fieldtype: "Check",
								label: __("Use"),
								in_list_view: 1,
								columns: 1,
							},
							{
								fieldname: "original_text",
								fieldtype: "Data",
								label: __("Detected Text"),
								in_list_view: 1,
								read_only: 1,
								columns: 4,
							},
							{
								fieldname: "lms_field",
								fieldtype: "Select",
								label: __("LMS Field"),
								options: fields.map((f) => f.fieldname).join("\n"),
								in_list_view: 1,
								columns: 4,
							},
							{
								fieldname: "page",
								fieldtype: "Int",
								label: __("Page"),
								in_list_view: 1,
								read_only: 1,
								columns: 1,
							},
						],
					},
				],
				primary_action_label: __("Save Mappings"),
				primary_action(values) {
					const rows = values.mappings_table || [];
					rows.forEach((row, i) => {
						if (mappings[i]) {
							mappings[i].approved = !!row.approved;
							mappings[i].lms_field = row.lms_field;
						}
					});
					config.dynamic_mappings = mappings;
					frm.set_value("certificate_template_config", JSON.stringify(config, null, 2));
					frm.set_value("certificate_validation_status", "Validated");
					frm.save().then(() => {
						d.hide();
						frappe.show_alert({ message: __("Mappings saved."), indicator: "green" });
					});
				},
			});
			d.show();
		},
	});
}

function open_preview_dialog(frm) {
	frappe.call({
		method: "lms.lms.certificate_template.api.preview_certificate_template",
		args: { print_format_name: frm.doc.name },
		freeze: true,
		freeze_message: __("Generating side-by-side preview..."),
		callback(r) {
			if (!r.message) return;
			const { original_png_b64, generated_png_b64 } = r.message;
			const html = `
				<div style="display:flex; gap:16px; align-items:flex-start;">
					<div style="flex:1; text-align:center;">
						<h5>${__("Original Uploaded Document")}</h5>
						<img src="data:image/png;base64,${original_png_b64}" style="max-width:100%; border:1px solid #d1d8dd;" />
					</div>
					<div style="flex:1; text-align:center;">
						<h5>${__("Generated Certificate (Sample Data)")}</h5>
						<img src="data:image/png;base64,${generated_png_b64}" style="max-width:100%; border:1px solid #d1d8dd;" />
					</div>
				</div>
			`;
			const d = new frappe.ui.Dialog({
				title: __("Side-by-Side Visual Validation"),
				size: "extra-large",
				fields: [{ fieldname: "preview_html", fieldtype: "HTML", options: html }],
				primary_action_label: __("Approve Template"),
				primary_action() {
					frappe.call({
						method: "lms.lms.certificate_template.api.approve_certificate_template",
						args: { print_format_name: frm.doc.name },
						callback() {
							d.hide();
							frm.reload_doc();
							frappe.show_alert({
								message: __("Certificate template approved!"),
								indicator: "green",
							});
						},
					});
				},
			});
			d.show();
		},
	});
}
