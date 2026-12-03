import frappe
from frappe import _
from frappe.utils import cint, flt

from erpnext.regional.bolivia.constants import COUNTRY_NAMES, IVA_RATE, TOLERANCIA_IVA

JOURNAL_TYPES_CON_UNIDAD = ("Journal Entry", "Bank Entry", "Cash Entry", "Credit Card Entry")


def is_bolivia(company):
	if not company:
		return False
	return frappe.get_cached_value("Company", company, "country") in COUNTRY_NAMES


def any_bolivia_company():
	return bool(frappe.db.exists("Company", {"country": ("in", COUNTRY_NAMES)}))


def company_setting(company, field):
	return frappe.get_cached_value("Company", company, field)


# ---------------------------------------------------------------- monto en letras


def monto_literal(amount, moneda="BOLIVIANOS"):
	"""1251.5 -> 'MIL DOSCIENTOS CINCUENTA Y UNO 50/100 BOLIVIANOS'"""
	from num2words import num2words

	amount = flt(amount, 2)
	entero = int(abs(amount))
	centavos = int(round((abs(amount) - entero) * 100))
	if centavos == 100:
		entero, centavos = entero + 1, 0
	palabras = num2words(entero, lang="es").upper()
	if palabras.endswith("UNO"):
		palabras = palabras[:-1]  # "UN BOLIVIANOS" en lugar de "UNO"
	return f"{palabras} {centavos:02d}/100 {moneda}"


def monto_literal_bob(amount):
	"""Para formatos de impresión (Jinja): {{ monto_literal_bob(doc.grand_total) }}"""
	return monto_literal(amount, "BOLIVIANOS")


# ---------------------------------------------------------------- validaciones


def _tax_total(doc, account):
	if not account:
		return 0.0
	return sum(
		flt(t.base_tax_amount_after_discount_amount)
		for t in doc.get("taxes") or []
		if t.account_head == account and t.get("add_deduct_tax", "Add") != "Deduct"
	)


def _warn(msg):
	frappe.msgprint(msg, title=_("Revisión fiscal Bolivia"), indicator="orange")


def aplicar_iva_automatico(doc, method=None):
	"""before_validate de facturas de compra y venta.

	Si la factura llega sin filas de impuesto (por ejemplo, creada por el chatbot a través de la API),
	aplica la plantilla de IVA 13 % de la empresa. Por la API, ERPNext no llena las filas a partir de
	`taxes_and_charges`, así que también se completan cuando solo viene el nombre de la plantilla.
	"""
	if not is_bolivia(doc.company) or doc.get("taxes") or cint(doc.get("is_return")) or doc.docstatus != 0:
		return
	if doc.doctype == "Purchase Invoice":
		if not cint(doc.get("bo_con_factura")):
			return
		plantilla_doctype = "Purchase Taxes and Charges Template"
	else:
		if cint(doc.get("bo_sin_iva")):
			return
		plantilla_doctype = "Sales Taxes and Charges Template"

	if not doc.get("taxes_and_charges"):
		doc.taxes_and_charges = frappe.db.get_value(
			plantilla_doctype, {"company": doc.company, "is_default": 1, "disabled": 0}, "name"
		)
	if doc.get("taxes_and_charges"):
		from erpnext.accounts.services.taxes import TaxService

		TaxService(doc).append_taxes_from_master()


def validate_factura_duplicada(doc):
	"""Una factura de venta con el mismo Nº (SIN) no puede registrarse dos veces en la empresa."""
	numero = (doc.get("bo_numero_factura") or "").strip()
	if not numero or cint(doc.get("is_return")):
		return
	otra = frappe.db.get_value(
		"Sales Invoice",
		{"company": doc.company, "bo_numero_factura": numero, "docstatus": ("<", 2), "is_return": 0, "name": ("!=", doc.name)},
		"name",
	)
	if otra:
		frappe.throw(
			_("La factura de venta Nº {0} ya está registrada en {1}.").format(numero, frappe.bold(otra)),
			title=_("Factura duplicada"),
		)


def validate_sales_invoice(doc, method=None):
	if not is_bolivia(doc.company):
		return
	validate_factura_duplicada(doc)
	validate_unidad_negocio(doc)

	cuenta = company_setting(doc.company, "bo_cuenta_iva_debito")
	if not cuenta:
		return
	iva = _tax_total(doc, cuenta)
	base = flt(doc.base_grand_total) - flt(doc.get("bo_importe_exento"))
	esperado = flt(base * IVA_RATE / 100, 2)
	if not iva and not cint(doc.get("bo_sin_iva")):
		_warn(_("Esta venta no tiene IVA. Elige la plantilla «IVA Ventas 13%» o marca «Venta sin IVA» si es exenta."))
	elif iva and abs(abs(iva) - abs(esperado)) > TOLERANCIA_IVA:
		_warn(
			_("El IVA de esta venta es {0} y debería ser {1} (13 % del total {2}). Revisa la plantilla de impuestos.").format(
				frappe.format(abs(iva), "Currency"), frappe.format(abs(esperado), "Currency"), frappe.format(abs(base), "Currency")
			)
		)


def validate_purchase_invoice(doc, method=None):
	if not is_bolivia(doc.company):
		return
	validate_unidad_negocio(doc)

	cuenta = company_setting(doc.company, "bo_cuenta_iva_credito")
	iva = _tax_total(doc, cuenta)
	con_factura = cint(doc.get("bo_con_factura"))

	if not con_factura:
		if iva:
			frappe.throw(
				_("Una compra sin factura no genera crédito fiscal. Quita el IVA o marca «Con factura»."),
				title=_("Revisión fiscal Bolivia"),
			)
		return

	faltan = [
		label
		for field, label in (
			("bo_nit_proveedor", _("NIT del proveedor")),
			("bill_no", _("Nº de factura del proveedor")),
			("bo_codigo_autorizacion", _("Código de autorización / CUF")),
		)
		if not doc.get(field)
	]
	if faltan:
		_warn(_("Faltan datos para el Libro de Compras: {0}.").format(", ".join(faltan)))

	if cuenta:
		base = flt(doc.base_grand_total) - flt(doc.get("bo_importe_ice")) - flt(doc.get("bo_importe_exento"))
		esperado = flt(base * IVA_RATE / 100, 2)
		if not iva:
			_warn(_("Esta compra con factura no tiene crédito fiscal. Elige la plantilla «IVA Compras 13% (crédito fiscal)»."))
		elif abs(abs(iva) - abs(esperado)) > TOLERANCIA_IVA:
			_warn(
				_("El crédito fiscal es {0} y debería ser {1} (13 % de {2}).").format(
					frappe.format(abs(iva), "Currency"), frappe.format(abs(esperado), "Currency"), frappe.format(abs(base), "Currency")
				)
			)


def validate_journal_entry(doc, method=None):
	if not is_bolivia(doc.company):
		return
	if doc.voucher_type not in JOURNAL_TYPES_CON_UNIDAD or doc.get("is_opening") == "Yes":
		return
	validate_unidad_negocio(doc)


def validate_unidad_negocio(doc):
	"""Las cuentas de resultados deben ir a una unidad de negocio (centro de costo) distinta de «sin clasificar»."""
	if not cint(company_setting(doc.company, "bo_exigir_unidad_negocio")):
		return
	if doc.get("is_opening") == "Yes" or frappe.flags.in_migrate or frappe.flags.in_install:
		return
	sin_clasificar = company_setting(doc.company, "bo_centro_costo_sin_clasificar")

	filas = []
	if doc.doctype == "Journal Entry":
		filas = [(r.idx, r.account, r.cost_center) for r in doc.accounts]
	else:
		cuenta_item = "income_account" if doc.doctype == "Sales Invoice" else "expense_account"
		filas = [(r.idx, r.get(cuenta_item), r.cost_center) for r in doc.items]
		filas += [(_("Impuestos fila {0}").format(t.idx), t.account_head, t.cost_center) for t in doc.get("taxes") or []]

	errores = []
	for idx, account, cost_center in filas:
		if not account:
			continue
		if frappe.get_cached_value("Account", account, "report_type") != "Profit and Loss":
			continue
		if not cost_center or cost_center == sin_clasificar:
			errores.append(_("Fila {0}: elige la unidad de negocio (centro de costo) para la cuenta {1}.").format(idx, frappe.bold(account)))

	if errores:
		frappe.throw("<br>".join(errores), title=_("Falta la unidad de negocio"))
