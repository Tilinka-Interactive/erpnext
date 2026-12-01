"""Libro de Compras IVA (Bolivia) — columnas del Registro de Compras (RCV) del SIN.

VALIDAR con la contadora el orden y formato exacto de exportación al SIAT antes de usarlo para declarar.
"""

import frappe
from frappe import _
from frappe.utils import flt

from erpnext.regional.bolivia.constants import IVA_RATE
from erpnext.regional.bolivia.utils import is_bolivia


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not is_bolivia(filters.company):
		frappe.throw(_("La empresa {0} no está en Bolivia.").format(filters.company))
	return get_columns(), get_data(filters)


def _c(fieldname, label, fieldtype="Data", width=120, **kw):
	return dict(fieldname=fieldname, label=label, fieldtype=fieldtype, width=width, **kw)


def get_columns():
	return [
		_c("nro", _("Nº"), "Int", 50),
		_c("especificacion", _("Especificación"), "Int", 60),
		_c("nit_proveedor", _("NIT proveedor"), width=110),
		_c("razon_social", _("Razón social proveedor"), width=200),
		_c("codigo_autorizacion", _("Código de autorización"), width=200),
		_c("numero_factura", _("Nº factura"), width=100),
		_c("numero_dui", _("Nº DUI/DIM"), width=90),
		_c("fecha_factura", _("Fecha factura"), "Date", 100),
		_c("importe_total", _("Importe total compra"), "Currency", 120),
		_c("importe_ice", _("Importe ICE/IEHD/tasas"), "Currency", 110),
		_c("importe_exento", _("Importes exentos / no sujetos"), "Currency", 110),
		_c("tasa_cero", _("Compras gravadas tasa cero"), "Currency", 100),
		_c("subtotal", _("Subtotal"), "Currency", 110),
		_c("descuentos", _("Descuentos y bonificaciones"), "Currency", 100),
		_c("gift_card", _("Importe gift card"), "Currency", 90),
		_c("base_credito_fiscal", _("Importe base crédito fiscal"), "Currency", 120),
		_c("credito_fiscal", _("Crédito fiscal"), "Currency", 110),
		_c("credito_registrado", _("Crédito fiscal registrado (ERP)"), "Currency", 120),
		_c("tipo_compra", _("Tipo de compra"), width=60),
		_c("codigo_control", _("Código de control"), width=110),
		_c("factura_erp", _("Factura ERP"), "Link", 160, options="Purchase Invoice"),
	]


def get_data(filters):
	cuenta_iva = frappe.get_cached_value("Company", filters.company, "bo_cuenta_iva_credito")
	conditions = ["pi.company = %(company)s", "pi.docstatus = 1", "pi.bo_con_factura = 1", "pi.is_return = 0"]
	conditions.append("pi.posting_date between %(from_date)s and %(to_date)s")
	if filters.supplier:
		conditions.append("pi.supplier = %(supplier)s")

	rows = frappe.db.sql(
		f"""
		select pi.name, pi.posting_date, pi.bill_date, pi.bill_no, pi.supplier_name, pi.bo_nit_proveedor,
			pi.bo_codigo_autorizacion, pi.bo_codigo_control, pi.bo_tipo_compra, pi.base_grand_total,
			pi.bo_importe_ice, pi.bo_importe_exento,
			(select coalesce(sum(t.base_tax_amount_after_discount_amount), 0) from `tabPurchase Taxes and Charges` t
				where t.parent = pi.name and t.parenttype = 'Purchase Invoice' and t.account_head = %(cuenta_iva)s) as iva
		from `tabPurchase Invoice` pi
		where {" and ".join(conditions)}
		order by coalesce(pi.bill_date, pi.posting_date), pi.name
		""",
		{**filters, "cuenta_iva": cuenta_iva},
		as_dict=True,
	)

	data = []
	for i, r in enumerate(rows, 1):
		total = flt(r.base_grand_total, 2)
		ice, exento = flt(r.bo_importe_ice, 2), flt(r.bo_importe_exento, 2)
		subtotal = flt(total - ice - exento, 2)
		base = subtotal
		data.append(
			{
				"nro": i,
				"especificacion": 1,
				"nit_proveedor": r.bo_nit_proveedor,
				"razon_social": r.supplier_name,
				"codigo_autorizacion": r.bo_codigo_autorizacion,
				"numero_factura": r.bill_no,
				"numero_dui": "0",
				"fecha_factura": r.bill_date or r.posting_date,
				"importe_total": total,
				"importe_ice": ice,
				"importe_exento": exento,
				"tasa_cero": 0,
				"subtotal": subtotal,
				"descuentos": 0,
				"gift_card": 0,
				"base_credito_fiscal": base,
				"credito_fiscal": flt(base * IVA_RATE / 100, 2),
				"credito_registrado": flt(r.iva, 2),
				"tipo_compra": (r.bo_tipo_compra or "1").split(" ")[0],
				"codigo_control": r.bo_codigo_control or "0",
				"factura_erp": r.name,
			}
		)
	return data
