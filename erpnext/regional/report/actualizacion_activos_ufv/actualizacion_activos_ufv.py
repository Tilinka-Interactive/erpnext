"""Hoja de trabajo de cierre de gestión: actualización de activos fijos con UFV y depreciación anual.

Método (por activo, gestión por gestión desde la compra hasta la fecha de cierre):
  factor            = UFV(cierre) / UFV(cierre anterior o fecha de compra)
  valor actualizado = valor anterior × factor
  dep. acumulada    = dep. acumulada anterior × factor + depreciación de la gestión
  depreciación      = valor actualizado × (días de uso en la gestión / 365) / vida útil
La vida útil sale del libro de depreciación del activo (o de su categoría). VALIDAR con la contadora
(años de vida útil según el DS 24051 y tratamiento del primer año).
"""

import frappe
from frappe import _
from frappe.utils import add_years, cint, date_diff, flt, getdate

from erpnext.regional.bolivia.ufv import get_ufv
from erpnext.regional.bolivia.utils import is_bolivia


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not is_bolivia(filters.company):
		frappe.throw(_("La empresa {0} no está en Bolivia.").format(filters.company))
	cierre = getdate(filters.fecha_cierre)
	data = [calcular(a, cierre) for a in get_activos(filters)]
	data = [d for d in data if d]
	ufv_cierre = get_ufv(cierre) if data else 0
	return get_columns(), data, _("UFV al cierre ({0}): {1}").format(frappe.format(cierre, "Date"), ufv_cierre)


def _c(fieldname, label, fieldtype="Currency", width=120, **kw):
	return dict(fieldname=fieldname, label=label, fieldtype=fieldtype, width=width, **kw)


def get_columns():
	return [
		_c("activo", _("Activo"), "Link", 150, options="Asset"),
		_c("nombre", _("Nombre"), "Data", 180),
		_c("categoria", _("Categoría"), "Link", 140, options="Asset Category"),
		_c("fecha_compra", _("Fecha de compra"), "Date", 100),
		_c("vida_util", _("Vida útil (años)"), "Float", 80),
		_c("costo", _("Costo histórico")),
		_c("ufv_inicio", _("UFV inicio gestión"), "Float", 100, precision=5),
		_c("ufv_cierre", _("UFV cierre"), "Float", 100, precision=5),
		_c("valor_inicio", _("Valor al inicio de la gestión")),
		_c("actualizacion_valor", _("Actualización del valor (AITB)")),
		_c("valor_actualizado", _("Valor actualizado al cierre")),
		_c("dep_acum_inicio", _("Dep. acumulada al inicio")),
		_c("actualizacion_dep", _("Actualización dep. acumulada")),
		_c("depreciacion_gestion", _("Depreciación de la gestión")),
		_c("dep_acum_cierre", _("Dep. acumulada al cierre")),
		_c("valor_neto", _("Valor neto al cierre")),
	]


def get_activos(filters):
	docstatus = (0, 1) if cint(filters.incluir_borradores) else (1,)
	cond = {"company": filters.company, "docstatus": ("in", docstatus), "status": ("not in", ("Sold", "Scrapped", "Cancelled"))}
	if filters.asset_category:
		cond["asset_category"] = filters.asset_category
	return frappe.get_all(
		"Asset",
		filters=cond,
		fields=["name", "asset_name", "asset_category", "purchase_date", "available_for_use_date", "net_purchase_amount", "opening_accumulated_depreciation"],
		order_by="purchase_date",
	)


def vida_util(activo):
	fb = frappe.db.get_value(
		"Asset Finance Book", {"parent": activo.name, "parenttype": "Asset"}, ["total_number_of_depreciations", "frequency_of_depreciation"], as_dict=True
	) or frappe.db.get_value(
		"Asset Finance Book",
		{"parent": activo.asset_category, "parenttype": "Asset Category"},
		["total_number_of_depreciations", "frequency_of_depreciation"],
		as_dict=True,
	)
	if not fb:
		return 0
	return flt(cint(fb.total_number_of_depreciations) * cint(fb.frequency_of_depreciation) / 12, 2)


def calcular(activo, cierre):
	inicio = getdate(activo.available_for_use_date or activo.purchase_date)
	if inicio > cierre:
		return None
	vida = flt(activo.get("vida_util")) or vida_util(activo)
	valor = flt(activo.net_purchase_amount)
	dep = flt(activo.opening_accumulated_depreciation)

	# cierres de gestión entre el inicio de uso y la fecha de cierre (mismo día/mes que el cierre)
	cierres = []
	c = cierre
	while c >= inicio:
		cierres.insert(0, c)
		c = add_years(c, -1)

	anterior = inicio
	fila = {}
	for c in cierres:
		ufv_ant, ufv_c = get_ufv(anterior), get_ufv(c)
		f = flt(ufv_c / ufv_ant, 9)
		valor_act = flt(valor * f, 2)
		dep_act = flt(dep * f, 2)
		fraccion = min(1.0, (date_diff(c, anterior) + (1 if anterior == inicio else 0)) / 365)
		dep_gestion = flt(valor_act * fraccion / vida, 2) if vida else 0
		dep_gestion = min(dep_gestion, flt(valor_act - dep_act, 2))
		fila = {
			"ufv_inicio": ufv_ant,
			"ufv_cierre": ufv_c,
			"valor_inicio": valor,
			"actualizacion_valor": flt(valor_act - valor, 2),
			"valor_actualizado": valor_act,
			"dep_acum_inicio": dep,
			"actualizacion_dep": flt(dep_act - dep, 2),
			"depreciacion_gestion": dep_gestion,
			"dep_acum_cierre": flt(dep_act + dep_gestion, 2),
		}
		valor, dep, anterior = valor_act, flt(dep_act + dep_gestion, 2), c

	fila.update(
		{
			"activo": activo.name,
			"nombre": activo.asset_name,
			"categoria": activo.asset_category,
			"fecha_compra": inicio,
			"vida_util": vida,
			"costo": flt(activo.net_purchase_amount),
			"valor_neto": flt(valor - dep, 2),
		}
	)
	return fila
