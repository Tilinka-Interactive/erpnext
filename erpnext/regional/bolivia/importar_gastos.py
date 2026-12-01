"""Importa gastos desde Excel/CSV como BORRADORES.

- Con factura  -> Purchase Invoice (borrador) con IVA crédito fiscal y datos para el Libro de Compras.
- Sin factura  -> Journal Entry (borrador): gasto contra la cuenta con que se pagó.

Columnas (encabezados en la primera fila; mayúsculas/acentos/espacios no importan):
  fecha | proveedor | nit | numero_factura | codigo_autorizacion | codigo_control | con_factura (SI/NO)
  | item_gasto | descripcion | monto | unidad_negocio | proyecto | pagado_con | cuenta_gasto

Uso (primero en modo prueba, no crea nada):
  erpnext.regional.bolivia.importar_gastos.importar(company, file_url, dry_run=1)
"""

import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from erpnext.accounts.services.taxes import TaxService
from erpnext.regional.bolivia.constants import PLANTILLA_COMPRA
from erpnext.regional.bolivia.utils import is_bolivia

COLUMNAS = [
	"fecha",
	"proveedor",
	"nit",
	"numero_factura",
	"codigo_autorizacion",
	"codigo_control",
	"con_factura",
	"item_gasto",
	"descripcion",
	"monto",
	"unidad_negocio",
	"proyecto",
	"pagado_con",
	"cuenta_gasto",
]
SI = {"si", "sí", "s", "1", "x", "true", "con factura"}


def _norm(text):
	text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
	return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def _monto(value):
	if isinstance(value, (int, float)):
		return flt(value, 2)
	s = str(value or "").strip().replace("Bs", "").replace(" ", "")
	if "," in s and "." in s:
		s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
	elif "," in s:
		s = s.replace(",", ".")
	return flt(s, 2)


def _fecha(value):
	if not value:
		return None
	if hasattr(value, "year"):
		return getdate(value)
	s = str(value).strip()
	m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", s)
	if m:
		return getdate(f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}")
	return getdate(s)


def leer_archivo(file_url):
	file = frappe.get_doc("File", {"file_url": file_url})
	content = file.get_content()
	if file.file_name.lower().endswith((".xlsx", ".xlsm")):
		from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

		rows = read_xlsx_file_from_attached_file(fcontent=content)
	else:
		from frappe.utils.csvutils import read_csv_content

		rows = read_csv_content(content)
	return filas_a_dicts(rows)


def filas_a_dicts(rows):
	rows = [r for r in rows if any(str(c or "").strip() for c in r)]
	if not rows:
		return []
	header = [_norm(h) for h in rows[0]]
	return [dict(zip(header, r)) for r in rows[1:]]


def _cost_center(company, nombre):
	if not nombre:
		return None
	return frappe.db.get_value("Cost Center", {"company": company, "cost_center_name": str(nombre).strip(), "is_group": 0}) or (
		frappe.db.exists("Cost Center", str(nombre).strip()) and str(nombre).strip()
	)


def _account(company, nombre):
	if not nombre:
		return None
	nombre = str(nombre).strip()
	if frappe.db.exists("Account", {"name": nombre, "company": company}):
		return nombre
	return frappe.db.get_value(
		"Account", {"company": company, "is_group": 0, "account_name": nombre}
	) or frappe.db.get_value("Account", {"company": company, "is_group": 0, "account_number": nombre})


def _item_expense_account(item_code, company):
	return frappe.db.get_value("Item Default", {"parent": item_code, "company": company}, "expense_account")


def validar_fila(company, row):
	g = lambda k: row.get(k) if row.get(k) not in ("", None) else None  # noqa: E731
	errores = []
	d = frappe._dict(
		fecha=_fecha(g("fecha")),
		proveedor=(g("proveedor") or "").strip() if g("proveedor") else None,
		nit=str(g("nit")).strip().removesuffix(".0") if g("nit") else None,
		numero_factura=str(g("numero_factura")).strip().removesuffix(".0") if g("numero_factura") else None,
		codigo_autorizacion=str(g("codigo_autorizacion")).strip() if g("codigo_autorizacion") else None,
		codigo_control=str(g("codigo_control")).strip() if g("codigo_control") else "0",
		con_factura=_norm(g("con_factura") or "no") in SI,
		item_gasto=g("item_gasto"),
		descripcion=g("descripcion"),
		monto=_monto(g("monto")),
		unidad_negocio=_cost_center(company, g("unidad_negocio")),
		proyecto=g("proyecto"),
		pagado_con=_account(company, g("pagado_con")),
		cuenta_gasto=_account(company, g("cuenta_gasto")),
	)
	if not d.fecha:
		errores.append("falta fecha")
	if d.monto <= 0:
		errores.append("monto inválido")
	if g("unidad_negocio") and not d.unidad_negocio:
		errores.append(f"unidad de negocio «{g('unidad_negocio')}» no existe")
	if not d.unidad_negocio:
		errores.append("falta unidad de negocio")
	if g("pagado_con") and not d.pagado_con:
		errores.append(f"cuenta de pago «{g('pagado_con')}» no existe")
	if g("cuenta_gasto") and not d.cuenta_gasto:
		errores.append(f"cuenta de gasto «{g('cuenta_gasto')}» no existe")
	if d.item_gasto:
		item = frappe.db.get_value("Item", {"item_code": d.item_gasto}) or frappe.db.get_value("Item", {"item_name": d.item_gasto})
		if not item:
			errores.append(f"ítem de gasto «{d.item_gasto}» no existe")
		d.item_gasto = item
		if item and not d.cuenta_gasto:
			d.cuenta_gasto = _item_expense_account(item, company)
	if not d.cuenta_gasto:
		errores.append("falta ítem de gasto o cuenta de gasto")
	if d.proyecto and not frappe.db.exists("Project", d.proyecto):
		d.proyecto = frappe.db.get_value("Project", {"project_name": d.proyecto})
		if not d.proyecto:
			errores.append(f"proyecto «{g('proyecto')}» no existe")

	if d.con_factura:
		if not d.proveedor:
			errores.append("falta proveedor")
		if not d.numero_factura:
			errores.append("falta número de factura")
		if not d.nit:
			errores.append("falta NIT")
	elif not d.pagado_con:
		errores.append("sin factura: falta «pagado_con» (cuenta de caja/banco)")
	return d, errores


def _supplier(d, crear):
	name = frappe.db.get_value("Supplier", {"supplier_name": d.proveedor}) or (
		d.nit and frappe.db.get_value("Supplier", {"tax_id": d.nit})
	)
	if name or not crear:
		return name
	s = frappe.get_doc({"doctype": "Supplier", "supplier_name": d.proveedor, "tax_id": d.nit, "supplier_group": _default_supplier_group()})
	s.insert(ignore_permissions=True)
	return s.name


def _default_supplier_group():
	return frappe.db.get_single_value("Buying Settings", "supplier_group") or frappe.db.get_value("Supplier Group", {"is_group": 0})


def crear_compra(company, d, supplier):
	pi = frappe.new_doc("Purchase Invoice")
	pi.update(
		{
			"company": company,
			"supplier": supplier,
			"posting_date": d.fecha,
			"set_posting_time": 1,
			"bill_no": d.numero_factura,
			"bill_date": d.fecha,
			"bo_con_factura": 1,
			"bo_nit_proveedor": d.nit,
			"bo_codigo_autorizacion": d.codigo_autorizacion,
			"bo_codigo_control": d.codigo_control,
			"cost_center": d.unidad_negocio,
			"project": d.proyecto,
		}
	)
	item = {
		"qty": 1,
		"rate": d.monto,
		"expense_account": d.cuenta_gasto,
		"cost_center": d.unidad_negocio,
		"project": d.proyecto,
		"description": d.descripcion or d.item_gasto or "Gasto",
	}
	if d.item_gasto:
		item["item_code"] = d.item_gasto
	else:
		item.update({"item_name": (d.descripcion or "Gasto")[:140], "uom": "Nos" if frappe.db.exists("UOM", "Nos") else "Unit"})
	pi.append("items", item)

	plantilla = frappe.db.get_value("Purchase Taxes and Charges Template", {"company": company, "title": PLANTILLA_COMPRA})
	if plantilla:
		pi.taxes_and_charges = plantilla
		TaxService(pi).append_taxes_from_master()
	if d.pagado_con:
		pi.is_paid = 1
		pi.cash_bank_account = d.pagado_con
	pi.flags.ignore_permissions = True
	pi.insert()
	if d.pagado_con:
		pi.paid_amount = pi.grand_total
		pi.base_paid_amount = pi.base_grand_total
		pi.save()
	return pi.name


def crear_asiento(company, d):
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"company": company,
			"voucher_type": "Journal Entry",
			"posting_date": d.fecha,
			"user_remark": " · ".join(filter(None, ["Gasto sin factura", d.proveedor, d.descripcion])),
		}
	)
	je.append(
		"accounts",
		{"account": d.cuenta_gasto, "debit_in_account_currency": d.monto, "cost_center": d.unidad_negocio, "project": d.proyecto},
	)
	je.append("accounts", {"account": d.pagado_con, "credit_in_account_currency": d.monto})
	je.flags.ignore_permissions = True
	je.insert()
	return je.name


@frappe.whitelist()
def importar(company: str, file_url: str | None = None, rows: list | str | None = None, dry_run: int = 1, crear_proveedores: int = 0):
	frappe.only_for(("System Manager", "Accounts Manager", "Accounts User"))
	if not is_bolivia(company):
		frappe.throw(_("La empresa {0} no está en Bolivia.").format(company))
	if isinstance(rows, str):
		rows = frappe.parse_json(rows)
	datos = leer_archivo(file_url) if file_url else (rows or [])

	resultado = []
	for i, row in enumerate(datos, 2):  # fila 1 = encabezados
		d, errores = validar_fila(company, {_norm(k): v for k, v in row.items()})
		res = {"fila": i, "tipo": "Compra con factura" if d.con_factura else "Gasto sin factura", "monto": d.monto}
		supplier = None
		if d.con_factura and not errores:
			supplier = _supplier(d, crear=False)
			if not supplier and not cint(crear_proveedores):
				errores.append(f"proveedor «{d.proveedor}» no existe (usa crear_proveedores=1)")
			elif supplier and frappe.db.exists(
				"Purchase Invoice", {"supplier": supplier, "bill_no": d.numero_factura, "docstatus": ("<", 2)}
			):
				res.update(estado="duplicado", mensaje=f"ya existe la factura {d.numero_factura} de {d.proveedor}")
				resultado.append(res)
				continue
		if errores:
			res.update(estado="error", mensaje="; ".join(errores))
		elif cint(dry_run):
			res.update(estado="ok", mensaje="listo para importar")
		else:
			frappe.db.savepoint("importar_gasto")
			try:
				if d.con_factura:
					supplier = supplier or _supplier(d, crear=True)
					res.update(estado="creado", documento=crear_compra(company, d, supplier))
				else:
					res.update(estado="creado", documento=crear_asiento(company, d))
			except Exception as e:
				frappe.db.rollback(save_point="importar_gasto")
				frappe.clear_last_message()
				res.update(estado="error", mensaje=str(e)[:300])
		resultado.append(res)
	return resultado


# ---------------------------------------------------------------- chatbot


def leer_qr_factura(texto: str):
	"""Extrae los datos de la factura del QR del proveedor. VALIDAR con facturas reales.

	- Facturación en línea (SIAT): URL «…/consulta/QR?nit=…&cuf=…&numero=…&t=…»
	- Facturas antiguas con código de control: «NIT|Nº factura|Nº autorización|dd/mm/aaaa|total|base CF|código control|…»
	"""
	from urllib.parse import parse_qs, urlparse

	texto = (texto or "").strip()
	if texto.lower().startswith("http"):
		q = {k.lower(): v[0] for k, v in parse_qs(urlparse(texto).query).items()}
		return frappe._dict(nit=q.get("nit"), codigo_autorizacion=q.get("cuf"), numero_factura=q.get("numero"), codigo_control="0")
	partes = texto.split("|")
	if len(partes) >= 7:
		return frappe._dict(
			nit=partes[0],
			numero_factura=partes[1],
			codigo_autorizacion=partes[2],
			fecha=partes[3],
			monto=partes[4],
			codigo_control=partes[6],
		)
	frappe.throw(_("No se reconoce el contenido del QR."))


@frappe.whitelist()
def registrar(company: str, datos: dict | str, qr: str | None = None, crear_proveedores: int = 1):
	"""Registra UN gasto en BORRADOR (para el chatbot).

	datos: mismas claves que las columnas del importador (fecha, proveedor, monto, con_factura, item_gasto,
	unidad_negocio, …). Si viene `qr`, completa NIT, número, código de autorización y control desde el QR.
	Devuelve {"estado": "creado"|"error"|"duplicado", "documento"?, "mensaje"?}.
	"""
	datos = frappe.parse_json(datos) if isinstance(datos, str) else dict(datos)
	if qr:
		for k, v in leer_qr_factura(qr).items():
			if v and not datos.get(k):
				datos[k] = v
		datos.setdefault("con_factura", "SI")
	return importar(company, rows=[datos], dry_run=0, crear_proveedores=crear_proveedores)[0]
