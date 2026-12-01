"""UFV diaria del Banco Central de Bolivia (BCB).

Fuente: https://www.bcb.gob.bo/librerias/indicadores/ufv/anualpdf1.php (PDF «Valores del … al …»,
una fila por día: «Nro. Fecha Valor»). La tarea diaria baja desde el último valor guardado hasta
un mes adelante (el BCB publica valores por adelantado).

Carga histórica (una vez):
  bench --site <sitio> execute erpnext.regional.bolivia.ufv.descargar --kwargs "{'desde': '2020-01-01'}"
"""

import io
import re

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from erpnext.regional.bolivia.utils import any_bolivia_company

URL_PDF = "https://www.bcb.gob.bo/librerias/indicadores/ufv/anualpdf1.php"
FILA = re.compile(r"^\s*\d+\s+(\d{2})/(\d{2})/(\d{4})\s+([\d.,]+)\s*$", re.M)


def parse_pdf(contenido: bytes):
	"""Devuelve [(fecha, valor)] a partir del PDF del BCB."""
	from pypdf import PdfReader

	texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(contenido)).pages)
	filas = []
	for dd, mm, aaaa, valor in FILA.findall(texto):
		valor = valor.replace(",", ".") if valor.count(",") == 1 and "." not in valor else valor.replace(",", "")
		filas.append((getdate(f"{aaaa}-{mm}-{dd}"), flt(valor, 5)))
	return filas


def _bajar_pdf(desde, hasta):
	import requests

	desde, hasta = getdate(desde), getdate(hasta)
	params = {
		"txtRango": f"{desde.month}*{desde.day}*{desde.year}**{hasta.month}*{hasta.day}*{hasta.year}*",
		"sdd": desde.day,
		"smm": desde.month,
		"saa": desde.year,
		"edd": hasta.day,
		"emm": hasta.month,
		"eaa": hasta.year,
	}
	r = requests.get(URL_PDF, params=params, timeout=60)
	r.raise_for_status()
	if "pdf" not in r.headers.get("content-type", ""):
		frappe.throw(_("El BCB no devolvió un PDF de UFV ({0}).").format(r.headers.get("content-type")))
	return r.content


def guardar(filas):
	nuevos = 0
	for fecha, valor in filas:
		if not valor:
			continue
		nombre = str(fecha)
		if frappe.db.exists("UFV Valor", nombre):
			frappe.db.set_value("UFV Valor", nombre, "valor", valor, update_modified=False)
		else:
			frappe.get_doc({"doctype": "UFV Valor", "fecha": fecha, "valor": valor, "fuente": "BCB"}).insert(ignore_permissions=True)
			nuevos += 1
	return nuevos


@frappe.whitelist()
def descargar(desde: str, hasta: str | None = None):
	"""Baja y guarda la UFV entre dos fechas (por tramos de un año)."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	desde, hasta = getdate(desde), getdate(hasta or add_days(nowdate(), 31))
	total, nuevos = 0, 0
	while desde <= hasta:
		fin = min(hasta, getdate(f"{desde.year}-12-31"))
		filas = parse_pdf(_bajar_pdf(desde, fin))
		total += len(filas)
		nuevos += guardar(filas)
		desde = add_days(fin, 1)
	frappe.db.commit()
	return {"leidos": total, "nuevos": nuevos}


def actualizar_diario():
	"""Tarea programada (diaria)."""
	if not any_bolivia_company():
		return
	ultimo = ultima_fecha()
	desde = add_days(ultimo, 1) if ultimo else add_days(nowdate(), -31)
	try:
		frappe.set_user("Administrator")
		descargar(desde)
	except Exception:
		frappe.log_error("No se pudo actualizar la UFV desde el BCB")


def ultima_fecha():
	return frappe.db.sql("select max(fecha) from `tabUFV Valor`")[0][0]


def get_ufv(fecha, exacta=False):
	"""Valor de la UFV de una fecha. Si falta ese día, usa el último anterior (salvo exacta=True)."""
	fecha = getdate(fecha)
	valor = frappe.db.get_value("UFV Valor", str(fecha), "valor")
	if valor or exacta:
		return flt(valor)
	ultima = ultima_fecha()
	if ultima and fecha > getdate(ultima):
		frappe.throw(_("El BCB todavía no publicó la UFV del {0} (la última es del {1}).").format(fecha, ultima))
	row = frappe.db.sql("select valor from `tabUFV Valor` where fecha <= %s order by fecha desc limit 1", fecha)
	if not row:
		frappe.throw(_("No hay valor de UFV para {0}. Descárgalo con «Actualizar UFV».").format(fecha))
	return flt(row[0][0])


def factor(desde, hasta):
	"""Factor de actualización UFV(hasta) / UFV(desde)."""
	return flt(get_ufv(hasta) / get_ufv(desde), 9)
