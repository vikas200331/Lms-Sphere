import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def create_print_format_custom_fields():
	"""Add 'Upload Existing Certificate Template' fields to Print Format."""
	custom_fields = {
		"Print Format": [
			{
				"fieldname": "original_certificate_section",
				"fieldtype": "Section Break",
				"label": "Upload Existing Certificate Template",
				"insert_after": "html",
				"collapsible": 1,
			},
			{
				"fieldname": "is_original_certificate_template",
				"fieldtype": "Check",
				"label": "Use Original Certificate PDF/Image",
				"insert_after": "original_certificate_section",
				"default": "0",
				"description": "Preserve the uploaded original certificate design and replace only dynamic fields.",
			},
			{
				"fieldname": "original_certificate_file",
				"fieldtype": "Attach",
				"label": "Original Certificate File",
				"insert_after": "is_original_certificate_template",
				"depends_on": "eval:doc.is_original_certificate_template==1",
				"description": "Supported formats: PDF, PNG, JPG, JPEG, TIFF",
			},
			{
				"fieldname": "selected_pages",
				"fieldtype": "Data",
				"label": "Selected Pages",
				"insert_after": "original_certificate_file",
				"depends_on": "eval:doc.is_original_certificate_template==1",
				"default": "1",
				"description": "Comma-separated page numbers for multi-page PDFs (e.g. 1 or 1,2).",
			},
			{
				"fieldname": "original_certificate_col_break",
				"fieldtype": "Column Break",
				"insert_after": "selected_pages",
			},
			{
				"fieldname": "certificate_template_version",
				"fieldtype": "Int",
				"label": "Template Version",
				"insert_after": "original_certificate_col_break",
				"default": "1",
				"read_only": 1,
				"depends_on": "eval:doc.is_original_certificate_template==1",
			},
			{
				"fieldname": "certificate_validation_status",
				"fieldtype": "Select",
				"label": "Validation Status",
				"options": "Draft\nAnalyzed\nValidated\nApproved",
				"default": "Draft",
				"insert_after": "certificate_template_version",
				"read_only": 1,
				"depends_on": "eval:doc.is_original_certificate_template==1",
			},
			{
				"fieldname": "certificate_approved_by",
				"fieldtype": "Link",
				"options": "User",
				"label": "Approved By",
				"insert_after": "certificate_validation_status",
				"read_only": 1,
				"depends_on": "eval:doc.is_original_certificate_template==1",
			},
			{
				"fieldname": "certificate_template_config",
				"fieldtype": "Code",
				"options": "JSON",
				"label": "Certificate Template Config (JSON)",
				"insert_after": "certificate_approved_by",
				"depends_on": "eval:doc.is_original_certificate_template==1",
				"hidden": 1,
			},
		]
	}
	create_custom_fields(custom_fields, update=True)
