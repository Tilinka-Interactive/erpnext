"""Libro de Ventas IVA (Bolivia) — columnas del Registro de Ventas (RCV) del SIN.

Incluye facturas anuladas (estado A) con importes en cero. Las notas de crédito (devoluciones) no
entran aquí. VALIDAR con la contadora el formato exacto de exportación al SIAT.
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
		_c("fecha_factura", _("Fecha factura"), "Date", 100),
		_c("numero_factura", _("Nº factura"), width=100),
		_c("codigo_autorizacion", _("Código de autorización"), width=200),
		_c("nit_ci", _("NIT/CI cliente"), width=110),
		_c("complemento", _("Complemento"), width=80),
		_c("razon_social", _("Nombre o razón social"), width=200),
		_c("importe_total", _("Importe total venta"), "Currency", 120),
		_c("importe_ice", _("ICE/IEHD/IPJ/tasas"), "Currency", 100),
		_c("importe_exento", _("Exportaciones y operaciones exentas"), "Currency", 110),
		_c("tasa_cero", _("Ventas gravadas tasa cero"), "Currency", 100),
		_c("subtotal", _("Subtotal"), "Currency", 110),
		_c("descuentos", _("Descuentos y bonificaciones"), "Currency", 100),
		_c("gift_card", _("Importe gift card"), "Currency", 90),
		_c("base_debito_fiscal", _("Importe base débito fiscal"), "Currency", 120),
		_c("debito_fiscal", _("Débito fiscal"), "Currency", 110),
		_c("debito_registrado", _("Débito fiscal registrado (ERP)"), "Currency", 120),
		_c("estado", _("Estado"), width=60),
		_c("codigo_control", _("Código de control"), width=110),
		_c("tipo_venta", _("Tipo de venta"), width=60),
		_c("factura_erp", _("Factura ERP"), "Link", 160, options="Sales Invoice"),
	]


def get_data(filters):
	cuenta_iva = frappe.get_cached_value("Company", filters.company, "bo_cuenta_iva_debito")
	conditions = ["si.company = %(company)s", "si.docstatus in (1, 2)", "si.is_return = 0"]
	conditions.append("si.posting_date between %(from_date)s and %(to_date)s")
	if filters.customer:
		conditions.append("si.customer = %(customer)s")

	rows = frappe.db.sql(
		f"""
		select si.name, si.docstatus, si.posting_date, si.customer_name, si.bo_nit_ci, si.bo_complemento,
			si.bo_razon_social, si.bo_numero_factura, si.bo_codigo_autorizacion, si.bo_codigo_control,
			si.base_grand_total, si.bo_importe_exento, si.bo_sin_iva,
			(select coalesce(sum(t.base_tax_amount_after_discount_amount), 0) from `tabSales Taxes and Charges` t
				where t.parent = si.name and t.parenttype = 'Sales Invoice' and t.account_head = %(cuenta_iva)s) as iva
		from `tabSales Invoice` si
		where {" and ".join(conditions)}
		order by si.posting_date, si.name
		""",
		{**filters, "cuenta_iva": cuenta_iva},
		as_dict=True,
	)

	data = []
	for i, r in enumerate(rows, 1):
		anulada = r.docstatus == 2
		total = 0 if anulada else flt(r.base_grand_total, 2)
		exento = 0 if anulada else flt(r.bo_importe_exento, 2)
		if r.bo_sin_iva and not anulada:
			exento = total
		subtotal = flt(total - exento, 2)
		data.append(
			{
				"nro": i,
				"especificacion": 2,
				"fecha_factura": r.posting_date,
				"numero_factura": r.bo_numero_factura or r.name,
				"codigo_autorizacion": r.bo_codigo_autorizacion,
				"nit_ci": r.bo_nit_ci or "0",
				"complemento": r.bo_complemento,
				"razon_social": r.bo_razon_social or r.customer_name,
				"importe_total": total,
				"importe_ice": 0,
				"importe_exento": exento,
				"tasa_cero": 0,
				"subtotal": subtotal,
				"descuentos": 0,
				"gift_card": 0,
				"base_debito_fiscal": subtotal,
				"debito_fiscal": flt(subtotal * IVA_RATE / 100, 2),
				"debito_registrado": 0 if anulada else flt(r.iva, 2),
				"estado": "A" if anulada else "V",
				"codigo_control": r.bo_codigo_control or "0",
				"tipo_venta": "0",
				"factura_erp": r.name,
			}
		)
	return data
