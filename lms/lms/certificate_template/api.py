import base64
import io
import json

import fitz
import frappe
from frappe import _
from pypdf import PdfReader, PdfWriter

from lms.lms.certificate_template.analyzer import ALLOWED_LMS_FIELDS, resolve_file_path
from lms.lms.certificate_template.renderer import render_certificate_pdf


@frappe.whitelist(allow_guest=True)
def download_pdf(
	doctype: str,
	name: str,
	format: str | None = None,
	doc=None,
	no_letterhead: int | bool = 0,
	language: str | None = None,
	letterhead: str | None = None,
	pdf_generator: str | None = None,
):
	"""Override frappe.utils.print_format.download_pdf for original-certificate Print Formats."""
	if format and format != "Standard" and frappe.db.exists("Print Format", format):
		pf_doc = frappe.get_cached_doc("Print Format", format)
		if getattr(pf_doc, "is_original_certificate_template", 0):
			from frappe.utils.print_format import validate_print_permission

			doc_obj = doc or frappe.get_doc(doctype, name)
			validate_print_permission(doc_obj)
			pdf_bytes = render_certificate_pdf(pf_doc, doc_obj)
			frappe.local.response.filename = "{name}.pdf".format(
				name=name.replace(" ", "-").replace("/", "-")
			)
			frappe.local.response.filecontent = pdf_bytes
			frappe.local.response.type = "pdf"
			return

	from frappe.utils.print_format import download_pdf as frappe_download_pdf

	return frappe_download_pdf(
		doctype=doctype,
		name=name,
		format=format,
		doc=doc,
		no_letterhead=no_letterhead,
		language=language,
		letterhead=letterhead,
		pdf_generator=pdf_generator,
	)


def set_original_pdf_generator():
	"""before_request hook: route original-certificate Print Formats to pdf_generator_hook."""
	if frappe.local.request and "download_pdf" in (frappe.local.request.path or ""):
		pf_name = frappe.local.form_dict.get("format")
		if pf_name and pf_name != "Standard" and frappe.db.exists("Print Format", pf_name):
			if frappe.db.get_value("Print Format", pf_name, "is_original_certificate_template"):
				frappe.local.form_dict.pdf_generator = "original_pdf"


def pdf_generator_hook(print_format=None, html=None, options=None, output=None, pdf_generator=None):
	"""Frappe pdf_generator hook: render original-PDF-based Print Formats."""
	pf_name = print_format or frappe.local.form_dict.get("format")
	if not pf_name or pf_name == "Standard":
		return None

	if not frappe.db.exists("Print Format", pf_name):
		return None

	pf_doc = frappe.get_cached_doc("Print Format", pf_name)
	if not getattr(pf_doc, "is_original_certificate_template", 0):
		return None

	if not pf_doc.original_certificate_file:
		frappe.throw(_("Original certificate file is missing on Print Format {0}.").format(pf_name))

	doc = frappe.local.form_dict.get("doc")
	if not doc:
		doctype = frappe.local.form_dict.get("doctype")
		name = frappe.local.form_dict.get("name")
		if doctype and name:
			doc = frappe.get_doc(doctype, name)
		else:
			doc = {}

	pdf_bytes = render_certificate_pdf(pf_doc, doc)

	if output is not None and isinstance(output, PdfWriter):
		reader = PdfReader(io.BytesIO(pdf_bytes))
		for page in reader.pages:
			output.add_page(page)
		return output

	return pdf_bytes


@frappe.whitelist()
def get_allowed_lms_fields():
	return ALLOWED_LMS_FIELDS


@frappe.whitelist()
def preview_certificate_template(print_format_name: str, certificate_name: str | None = None, sample_data: str | None = None):
	"""Return base64 PNGs of original vs generated certificate for side-by-side validation."""
	frappe.has_permission("Print Format", "read", throw=True)
	pf_doc = frappe.get_doc("Print Format", print_format_name)

	if certificate_name:
		doc = frappe.get_doc("LMS Certificate", certificate_name)
	elif sample_data:
		doc = json.loads(sample_data) if isinstance(sample_data, str) else sample_data
	else:
		doc = {
			"name": "CERT-2026-0001",
			"member": "student@example.com",
			"member_name": "Sample Student",
			"course_title": "Sample Course",
			"batch_title": "Batch 2026",
			"issue_date": frappe.utils.nowdate(),
			"evaluator_name": "Program Director",
		}

	generated_pdf = render_certificate_pdf(pf_doc, doc)
	gen_doc = fitz.open(stream=generated_pdf, filetype="pdf")
	gen_png = base64.b64encode(gen_doc[0].get_pixmap(dpi=130).tobytes("png")).decode("ascii")
	gen_doc.close()

	orig_path = resolve_file_path(pf_doc.original_certificate_file)
	if orig_path.lower().endswith(".pdf"):
		orig_doc = fitz.open(orig_path)
		orig_png = base64.b64encode(orig_doc[0].get_pixmap(dpi=130).tobytes("png")).decode("ascii")
		orig_doc.close()
	else:
		with open(orig_path, "rb") as f:
			orig_png = base64.b64encode(f.read()).decode("ascii")

	return {
		"original_png_b64": orig_png,
		"generated_png_b64": gen_png,
		"validation_status": pf_doc.certificate_validation_status,
	}


@frappe.whitelist()
def approve_certificate_template(print_format_name: str):
	"""Mark an analyzed certificate Print Format as Approved for production use."""
	frappe.has_permission("Print Format", "write", throw=True)
	pf_doc = frappe.get_doc("Print Format", print_format_name)
	pf_doc.certificate_validation_status = "Approved"
	pf_doc.certificate_approved_by = frappe.session.user
	pf_doc.save(ignore_permissions=True)
	return {"status": "Approved", "approved_by": frappe.session.user}
