import base64
import json
import os
import re
import urllib.error
import urllib.request

import fitz  # PyMuPDF
import frappe
import pytesseract
from frappe import _
from PIL import Image

SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif"}
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MB

ALLOWED_LMS_FIELDS = [
	{"fieldname": "member_name", "label": "Student Name"},
	{"fieldname": "member", "label": "Student ID / Email"},
	{"fieldname": "course_title", "label": "Course Name"},
	{"fieldname": "course", "label": "Course ID"},
	{"fieldname": "batch_title", "label": "Batch Name"},
	{"fieldname": "batch_name", "label": "Batch ID"},
	{"fieldname": "issue_date", "label": "Issue Date"},
	{"fieldname": "expiry_date", "label": "Expiry Date"},
	{"fieldname": "name", "label": "Certificate Number"},
	{"fieldname": "evaluator_name", "label": "Evaluator Name"},
	{"fieldname": "start_date", "label": "Start Date"},
	{"fieldname": "end_date", "label": "Completion Date"},
	{"fieldname": "grade", "label": "Grade"},
	{"fieldname": "score", "label": "Score"},
	{"fieldname": "qr_code", "label": "Verification QR Code"},
]


def resolve_file_path(file_url: str) -> str:
	"""Safely resolve a Frappe File URL to an absolute path on disk."""
	if not file_url:
		frappe.throw(_("No certificate file attached."))

	file_doc = frappe.db.get_value(
		"File",
		{"file_url": file_url},
		["file_url", "is_private"],
		as_dict=True,
	)
	if file_url.startswith("/private/files/"):
		rel = file_url.lstrip("/")
		path = frappe.get_site_path(rel)
	elif file_url.startswith("/files/"):
		rel = file_url.lstrip("/")
		path = frappe.get_site_path("public", rel)
	else:
		frappe.throw(_("Invalid file path: {0}").format(file_url))

	real_site = os.path.realpath(frappe.get_site_path())
	real_path = os.path.realpath(path)
	if not real_path.startswith(real_site):
		frappe.throw(_("Access denied for file path."))

	if not os.path.exists(real_path):
		frappe.throw(_("Attached file not found on disk: {0}").format(file_url))

	ext = os.path.splitext(real_path)[1].lower()
	if ext not in SUPPORTED_EXTENSIONS:
		frappe.throw(
			_("Unsupported file format {0}. Supported: PDF, PNG, JPG, JPEG, TIFF.").format(ext)
		)

	if os.path.getsize(real_path) > MAX_FILE_SIZE_BYTES:
		frappe.throw(_("File size exceeds maximum allowed limit (25 MB)."))

	return real_path


def _parse_selected_pages(selected_pages: str | None, total_pages: int) -> list[int]:
	if not selected_pages:
		return [0]
	pages = []
	for part in str(selected_pages).split(","):
		part = part.strip()
		if not part:
			continue
		if "-" in part:
			start, end = part.split("-", 1)
			for p in range(int(start), int(end) + 1):
				if 1 <= p <= total_pages:
					pages.append(p - 1)
		else:
			p = int(part)
			if 1 <= p <= total_pages:
				pages.append(p - 1)
	return sorted(set(pages)) or [0]


def _int_color_to_hex(color_int: int) -> str:
	r = (color_int >> 16) & 0xFF
	g = (color_int >> 8) & 0xFF
	b = color_int & 0xFF
	return f"#{r:02x}{g:02x}{b:02x}"


def extract_document_elements(file_path: str, selected_pages: str | None = "1") -> dict:
	"""Extract native PDF text/fonts/bboxes or OCR data for scanned PDFs/images."""
	ext = os.path.splitext(file_path)[1].lower()
	is_pdf = ext == ".pdf"

	pages_data = []
	if is_pdf:
		doc = fitz.open(file_path)
		page_indices = _parse_selected_pages(selected_pages, len(doc))
		for idx in page_indices:
			page = doc[idx]
			rect = page.rect
			w, h = float(rect.width), float(rect.height)
			orientation = "Landscape" if w > h else "Portrait"

			text_dict = page.get_text("dict")
			elements = []
			for block in text_dict.get("blocks", []):
				if block.get("type") != 0:
					continue
				for line in block.get("lines", []):
					for span in line.get("spans", []):
						txt = span.get("text", "").strip()
						if not txt:
							continue
						x0, y0, x1, y1 = span["bbox"]
						elements.append(
							{
								"text": txt,
								"bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
								"norm_bbox": [
									round(x0 / w, 5),
									round(y0 / h, 5),
									round(x1 / w, 5),
									round(y1 / h, 5),
								],
								"font": span.get("font", "Helvetica"),
								"size": round(float(span.get("size", 12)), 2),
								"color": _int_color_to_hex(int(span.get("color", 0))),
								"flags": int(span.get("flags", 0)),
								"source": "pdf_native",
							}
						)

			is_scanned = len(elements) == 0
			pix = page.get_pixmap(dpi=150)
			img_bytes = pix.tobytes("png")

			if is_scanned:
				pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
				elements = _ocr_image_elements(pil_img, w, h, pix.width, pix.height)

			pages_data.append(
				{
					"page_number": idx + 1,
					"width": w,
					"height": h,
					"orientation": orientation,
					"is_scanned": is_scanned,
					"elements": elements,
					"preview_png_b64": base64.b64encode(img_bytes).decode("ascii"),
				}
			)
		doc.close()
	else:
		pil_img = Image.open(file_path).convert("RGB")
		w, h = float(pil_img.width), float(pil_img.height)
		orientation = "Landscape" if w > h else "Portrait"
		elements = _ocr_image_elements(pil_img, w, h, pil_img.width, pil_img.height)
		import io

		buf = io.BytesIO()
		pil_img.save(buf, format="PNG")
		pages_data.append(
			{
				"page_number": 1,
				"width": w,
				"height": h,
				"orientation": orientation,
				"is_scanned": True,
				"elements": elements,
				"preview_png_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
			}
		)

	return {
		"file_type": "pdf" if is_pdf else "image",
		"pages": pages_data,
	}


def _ocr_image_elements(pil_img: Image.Image, doc_w: float, doc_h: float, img_w: int, img_h: int) -> list[dict]:
	try:
		data = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
	except (pytesseract.TesseractNotFoundError, FileNotFoundError):
		frappe.log_error(
			"tesseract binary not found; falling back to AI Vision bounding-box detection.",
			"Certificate Template Analyzer",
		)
		return []
	lines = {}
	n = len(data.get("text", []))
	for i in range(n):
		txt = (data["text"][i] or "").strip()
		if not txt:
			continue
		key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
		x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
		if key not in lines:
			lines[key] = {"words": [], "x0": x, "y0": y, "x1": x + w, "y1": y + h}
		lines[key]["words"].append(txt)
		lines[key]["x0"] = min(lines[key]["x0"], x)
		lines[key]["y0"] = min(lines[key]["y0"], y)
		lines[key]["x1"] = max(lines[key]["x1"], x + w)
		lines[key]["y1"] = max(lines[key]["y1"], y + h)

	scale_x = doc_w / float(img_w)
	scale_y = doc_h / float(img_h)
	elements = []
	for line in lines.values():
		x0 = line["x0"] * scale_x
		y0 = line["y0"] * scale_y
		x1 = line["x1"] * scale_x
		y1 = line["y1"] * scale_y
		elements.append(
			{
				"text": " ".join(line["words"]),
				"bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
				"norm_bbox": [
					round(x0 / doc_w, 5),
					round(y0 / doc_h, 5),
					round(x1 / doc_w, 5),
					round(y1 / doc_h, 5),
				],
				"font": "Helvetica",
				"size": round(max(8.0, (y1 - y0) * 0.75), 2),
				"color": "#000000",
				"flags": 0,
				"source": "ocr",
			}
		)
	return elements


def _get_gemini_api_key() -> str | None:
	return frappe.conf.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY")


def _classify_with_gemini(page_data: dict, api_key: str) -> list[dict] | None:
	allowed_names = [f["fieldname"] for f in ALLOWED_LMS_FIELDS]
	if not page_data["elements"]:
		# Scanned document without local Tesseract: ask Gemini Vision for text + normalized 0..1000 bbox
		prompt = (
			"You are analyzing a certificate or completion letter image.\n"
			"Identify ONLY the dynamic, student-specific text fields that change per student.\n"
			f"Map each to one fieldname from: {allowed_names}.\n"
			"Return ONLY valid JSON: {\"mappings\": [{\"text\": \"Vikas K S\", \"lms_field\": \"member_name\", "
			"\"box_2d\": [ymin, xmin, ymax, xmax], \"confidence\": 0.95}]}.\n"
			"box_2d coordinates must be normalized integers from 0 to 1000 and must tightly enclose the ENTIRE text string with a small margin so no characters are cut off."
		)
	else:
		elements_summary = [
			{"index": idx, "text": el["text"], "norm_bbox": el["norm_bbox"], "size": el["size"]}
			for idx, el in enumerate(page_data["elements"])
		]
		prompt = (
			"You are analyzing a certificate or completion letter template.\n"
			"Classify each text element as 'static' (institution name, headings, fixed paragraphs, logos, signatures) "
			"or 'dynamic' (student-specific values that change per student).\n"
			f"For dynamic elements, suggest one fieldname from: {allowed_names}.\n"
			"Return ONLY valid JSON: {\"mappings\": [{\"index\": 0, \"category\": \"dynamic\", \"lms_field\": \"member_name\", \"confidence\": 0.95}]}.\n"
			"Only include dynamic elements in mappings.\n"
			f"Elements: {json.dumps(elements_summary)}"
		)

	payload = {
		"contents": [
			{
				"parts": [
					{"text": prompt},
					{
						"inline_data": {
							"mime_type": "image/png",
							"data": page_data["preview_png_b64"],
						}
					},
				]
			}
		],
		"generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
	}

	url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={api_key}"
	req = urllib.request.Request(
		url,
		data=json.dumps(payload).encode("utf-8"),
		headers={"Content-Type": "application/json"},
		method="POST",
	)
	try:
		with urllib.request.urlopen(req, timeout=60) as resp:
			body = json.loads(resp.read().decode("utf-8"))
			text_out = body["candidates"][0]["content"]["parts"][0]["text"]
			parsed = json.loads(text_out)
			return parsed.get("mappings", [])
	except Exception as exc:
		frappe.log_error(f"Gemini Vision analysis failed: {exc}", "Certificate Template Analyzer")
		return None


def _classify_heuristic(elements: list[dict]) -> list[dict]:
	mappings = []
	date_re = re.compile(r"\b\d{1,2}[\s/-](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2})[\s/-]\d{2,4}\b", re.I)
	for idx, el in enumerate(elements):
		txt = el["text"].strip()
		if date_re.search(txt):
			mappings.append({"index": idx, "category": "dynamic", "lms_field": "issue_date", "confidence": 0.6})
		elif re.search(r"\b(CERT|ID|NO)[\s:#-]*[A-Z0-9-]{4,}\b", txt, re.I):
			mappings.append({"index": idx, "category": "dynamic", "lms_field": "name", "confidence": 0.6})
	return mappings


@frappe.whitelist()
def analyze_certificate_template(print_format_name: str, run_async: int | bool = 0):
	"""Analyze uploaded original certificate and store suggested dynamic field mappings."""
	frappe.has_permission("Print Format", "write", throw=True)
	if int(run_async):
		frappe.enqueue(
			"lms.lms.certificate_template.analyzer._run_analysis",
			queue="long",
			print_format_name=print_format_name,
		)
		return {"status": "queued", "message": _("Certificate analysis started in background.")}
	return _run_analysis(print_format_name)


def _run_analysis(print_format_name: str) -> dict:
	pf = frappe.get_doc("Print Format", print_format_name)
	file_path = resolve_file_path(pf.original_certificate_file)
	extracted = extract_document_elements(file_path, pf.selected_pages)

	api_key = _get_gemini_api_key()
	ai_provider = "gemini-3.5-flash-lite" if api_key else "heuristic_fallback"

	dynamic_mappings = []
	pages_meta = []
	for page in extracted["pages"]:
		ai_hits = _classify_with_gemini(page, api_key) if api_key else None
		if ai_hits is None:
			ai_hits = _classify_heuristic(page["elements"])
			ai_provider = "heuristic_fallback"

		if not page["elements"] and ai_hits:
			# Direct Gemini Vision detections (box_2d in 0..1000)
			w, h = page["width"], page["height"]
			for hit in ai_hits:
				box = hit.get("box_2d")
				if not isinstance(box, list) or len(box) != 4:
					continue
				ymin, xmin, ymax, xmax = [v / 1000.0 for v in box]
				x0, y0, x1, y1 = xmin * w, ymin * h, xmax * w, ymax * h
				dynamic_mappings.append(
					{
						"page": page["page_number"],
						"original_text": hit.get("text", ""),
						"lms_field": hit.get("lms_field", "member_name"),
						"approved": True,
						"bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)],
						"norm_bbox": [round(xmin, 5), round(ymin, 5), round(xmax, 5), round(ymax, 5)],
						"font": "Helvetica",
						"size": round(max(8.0, (y1 - y0) * 0.75), 2),
						"color": "#000000",
						"alignment": "center",
						"source": "gemini_vision",
						"confidence": hit.get("confidence", 0.9),
					}
				)
		else:
			hit_by_idx = {h["index"]: h for h in ai_hits if isinstance(h, dict) and "index" in h}
			for idx, el in enumerate(page["elements"]):
				hit = hit_by_idx.get(idx)
				if hit and hit.get("category") == "dynamic":
					dynamic_mappings.append(
						{
							"page": page["page_number"],
							"original_text": el["text"],
							"lms_field": hit.get("lms_field", "member_name"),
							"approved": True,
							"bbox": el["bbox"],
							"norm_bbox": el["norm_bbox"],
							"font": el["font"],
							"size": el["size"],
							"color": el["color"],
							"alignment": "center",
							"source": el["source"],
							"confidence": hit.get("confidence", 0.8),
						}
					)

		pages_meta.append(
			{
				"page_number": page["page_number"],
				"width": page["width"],
				"height": page["height"],
				"orientation": page["orientation"],
				"is_scanned": page["is_scanned"],
				"element_count": len(page["elements"]),
			}
		)

	config = {
		"version": int(pf.certificate_template_version or 1),
		"file_type": extracted["file_type"],
		"ai_provider": ai_provider,
		"pages": pages_meta,
		"dynamic_mappings": dynamic_mappings,
	}

	pf.certificate_template_config = json.dumps(config, indent=2)
	pf.certificate_validation_status = "Analyzed"
	pf.save(ignore_permissions=True)
	frappe.publish_realtime(
		"certificate_analysis_complete",
		{"print_format": print_format_name, "status": "Analyzed"},
		user=frappe.session.user,
	)
	return config
