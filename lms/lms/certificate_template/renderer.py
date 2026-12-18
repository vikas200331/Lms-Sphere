import io
import json
import os

import cv2
import fitz  # PyMuPDF
import frappe
import numpy as np
from frappe import _
from frappe.utils import formatdate, get_url
from PIL import Image

from lms.lms.certificate_template.analyzer import _parse_selected_pages, resolve_file_path


def _hex_to_rgb_float(hex_color: str | None) -> tuple[float, float, float]:
	if not hex_color or not hex_color.startswith("#") or len(hex_color) != 7:
		return (0.0, 0.0, 0.0)
	r = int(hex_color[1:3], 16) / 255.0
	g = int(hex_color[3:5], 16) / 255.0
	b = int(hex_color[5:7], 16) / 255.0
	return (r, g, b)


def _map_font_name(font_name: str | None) -> str:
	if not font_name:
		return "helv"
	low = font_name.lower()
	is_bold = "bold" in low or "black" in low or "heavy" in low
	is_italic = "italic" in low or "oblique" in low
	if "times" in low or "serif" in low or "georgia" in low:
		if is_bold and is_italic:
			return "tibi"
		if is_bold:
			return "tibo"
		if is_italic:
			return "tiit"
		return "tiro"
	if "courier" in low or "mono" in low:
		return "cobo" if is_bold else "cour"
	if is_bold and is_italic:
		return "hebi"
	if is_bold:
		return "hebo"
	if is_italic:
		return "heit"
	return "helv"


def resolve_lms_certificate_context(doc) -> dict[str, str]:
	"""Build a controlled, validated dictionary of LMS fields for a certificate."""
	get = (lambda k: doc.get(k)) if isinstance(doc, dict) else (lambda k: getattr(doc, k, None))
	name = get("name") or ""
	member = get("member") or ""
	member_name = get("member_name") or (
		frappe.db.get_value("User", member, "full_name") if member else ""
	)
	course = get("course") or ""
	course_title = get("course_title") or (
		frappe.db.get_value("LMS Course", course, "title") if course else ""
	)
	batch_name = get("batch_name") or ""
	batch_title = get("batch_title") or (
		frappe.db.get_value("LMS Batch", batch_name, "title") if batch_name else ""
	)

	start_date = ""
	end_date = ""
	if batch_name:
		batch_dates = frappe.db.get_value("LMS Batch", batch_name, ["start_date", "end_date"], as_dict=True)
		if batch_dates:
			start_date = formatdate(batch_dates.start_date) if batch_dates.start_date else ""
			end_date = formatdate(batch_dates.end_date) if batch_dates.end_date else ""

	issue_date = formatdate(get("issue_date")) if get("issue_date") else ""
	expiry_date = formatdate(get("expiry_date")) if get("expiry_date") else ""
	evaluator_name = get("evaluator_name") or ""

	grade = ""
	score = ""
	if member and course and frappe.db.exists("DocType", "LMS Certificate Evaluation"):
		eval_data = frappe.db.get_value(
			"LMS Certificate Evaluation",
			{"member": member, "course": course},
			["rating", "status"],
			as_dict=True,
		)
		if eval_data:
			score = str(eval_data.get("rating") or "")
			grade = str(eval_data.get("status") or "")

	verify_url = get_url(f"/certificate?certificate_id={name}") if name else ""

	return {
		"name": str(name),
		"member": str(member),
		"member_name": str(member_name or ""),
		"course": str(course),
		"course_title": str(course_title or ""),
		"batch_name": str(batch_name),
		"batch_title": str(batch_title or ""),
		"issue_date": str(issue_date),
		"expiry_date": str(expiry_date),
		"evaluator_name": str(evaluator_name),
		"start_date": str(start_date),
		"end_date": str(end_date),
		"grade": grade,
		"score": score,
		"qr_code": verify_url,
	}


def _insert_fitted_text(page: fitz.Page, rect: fitz.Rect, text: str, fontname: str, fontsize: float, color: tuple, alignment: str = "center"):
	align_map = {"left": 0, "center": 1, "right": 2, "justify": 3}
	align = align_map.get((alignment or "center").lower(), 1)

	# Expand rect slightly vertically so single-line text doesn't clip
	is_vertical = rect.height > rect.width * 1.5
	rotate = 90 if is_vertical else 0
	expanded = fitz.Rect(rect.x0 - 2, rect.y0 - 2, rect.x1 + 4, rect.y1 + 4)
	size = max(6.0, float(fontsize or 12.0))
	while size >= 6.0:
		rc = page.insert_textbox(
			expanded,
			text,
			fontsize=size,
			fontname=fontname,
			color=color,
			align=align,
			rotate=rotate,
		)
		if rc >= 0:
			return
		size -= 0.5
	# Final fallback at 6pt
	page.insert_textbox(expanded, text, fontsize=6.0, fontname=fontname, color=color, align=align, rotate=rotate)


def _insert_qr_code(page: fitz.Page, rect: fitz.Rect, data: str):
	if not data:
		return
	try:
		import qrcode

		qr = qrcode.QRCode(box_size=6, border=1)
		qr.add_data(data)
		qr.make(fit=True)
		img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
		buf = io.BytesIO()
		img.save(buf, format="PNG")
		page.insert_image(rect, stream=buf.getvalue())
	except ImportError:
		pass


def render_certificate_pdf(print_format_doc, doc) -> bytes:
	"""Render a dynamic PDF by preserving the original certificate design and replacing approved fields."""
	file_path = resolve_file_path(print_format_doc.original_certificate_file)
	config = json.loads(print_format_doc.certificate_template_config or "{}")
	mappings = [m for m in config.get("dynamic_mappings", []) if m.get("approved", True)]
	context = resolve_lms_certificate_context(doc)

	ext = os.path.splitext(file_path)[1].lower()
	if ext == ".pdf":
		src_doc = fitz.open(file_path)
		page_indices = _parse_selected_pages(print_format_doc.selected_pages, len(src_doc))
		out_doc = fitz.open()
		for idx in page_indices:
			out_doc.insert_pdf(src_doc, from_page=idx, to_page=idx)
		src_doc.close()
	else:
		pil_img = Image.open(file_path).convert("RGB")
		w, h = float(pil_img.width), float(pil_img.height)
		out_doc = fitz.open()
		page = out_doc.new_page(width=w, height=h)
		buf = io.BytesIO()
		pil_img.save(buf, format="PNG")
		page.insert_image(fitz.Rect(0, 0, w, h), stream=buf.getvalue())

	pages_meta = {p["page_number"]: p for p in config.get("pages", [])}

	for out_idx in range(len(out_doc)):
		page = out_doc[out_idx]
		page_num = out_idx + 1
		page_mappings = [m for m in mappings if int(m.get("page", 1)) == page_num]
		if not page_mappings:
			continue

		is_scanned = pages_meta.get(page_num, {}).get("is_scanned", False) or ext != ".pdf"

		if is_scanned:
			# Background-aware inpainting for scanned PDFs/images
			pix = page.get_pixmap(dpi=150)
			img_np = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
			if pix.n == 4:
				img_np = cv2.cvtColor(img_np, cv2.COLOR_RGBA2RGB)
			mask = np.zeros((pix.height, pix.width), dtype=np.uint8)
			sx = pix.width / page.rect.width
			sy = pix.height / page.rect.height
			for m in page_mappings:
				x0, y0, x1, y1 = m["bbox"]
				cv2.rectangle(
					mask,
					(max(0, int(x0 * sx) - 35), max(0, int(y0 * sy) - 35)),
					(min(pix.width, int(x1 * sx) + 35), min(pix.height, int(y1 * sy) + 35)),
					255,
					-1,
				)
			inpainted = cv2.inpaint(img_np, mask, 3, cv2.INPAINT_TELEA)
			pil_clean = Image.fromarray(inpainted)
			buf = io.BytesIO()
			pil_clean.save(buf, format="PNG")
			page.clean_contents()
			page.insert_image(page.rect, stream=buf.getvalue())
		else:
			# Native PDF text redaction (preserves vector artwork & images)
			for m in page_mappings:
				rect = fitz.Rect(m["bbox"])
				page.add_redact_annot(rect, fill=None)
			page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

		# Insert replacement values
		for m in page_mappings:
			rect = fitz.Rect(m["bbox"])
			field = m.get("lms_field", "")
			value = context.get(field, "")
			if field == "qr_code":
				_insert_qr_code(page, rect, value)
			elif value:
				align_val = m.get("alignment", "center")
				if align_val == "left" and field in (
					"member_name",
					"course_title",
					"batch_title",
					"issue_date",
					"expiry_date",
					"name",
					"evaluator_name",
					"start_date",
					"end_date",
				):
					align_val = "center"
				_insert_fitted_text(
					page,
					rect,
					value,
					_map_font_name(m.get("font")),
					m.get("size", 12),
					_hex_to_rgb_float(m.get("color")),
					align_val,
				)

	pdf_bytes = out_doc.tobytes(deflate=True)
	out_doc.close()
	return pdf_bytes
