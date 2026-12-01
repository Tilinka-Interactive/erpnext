"""Checklist de cierre de mes (Bolivia)."""

import frappe
from frappe import _
from frappe.utils import flt

from erpnext.regional.bolivia.cierre import resumen_mes

OK, PENDIENTE, INFO = "OK", "Pendiente", "Revisar"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	r = resumen_mes(filters.company, filters.year, filters.month)
	columns = [
		dict(fieldname="paso", label=_("Paso"), fieldtype="Data", width=300),
		dict(fieldname="estado", label=_("Estado"), fieldtype="Data", width=100),
		dict(fieldname="monto", label=_("Monto"), fieldtype="Currency", width=130),
		dict(fieldname="detalle", label=_("Detalle"), fieldtype="Data", width=500),
	]
	fmt = lambda v: frappe.format(v, "Currency")  # noqa: E731

	pend = {k: v for k, v in r.borradores.items() if v}
	it_ok = bool(r.asiento_it) and abs(flt(r.it_registrado) - flt(r.it_calculado)) <= 1
	data = [
		dict(
			paso=_("1. Documentos en borrador"),
			estado=OK if not pend else PENDIENTE,
			detalle=", ".join(f"{_(k)}: {v}" for k, v in pend.items()) or _("Ninguno"),
		),
		dict(
			paso=_("2. Conciliación bancaria"),
			estado=INFO,
			detalle=_("Revisar en «Bank Reconciliation Tool» que todos los movimientos del mes estén conciliados."),
		),
		dict(
			paso=_("3. Gastos/ingresos sin unidad de negocio"),
			estado=OK if not flt(r.gastos_sin_clasificar) else PENDIENTE,
			monto=r.gastos_sin_clasificar,
			detalle=_("Resultado neto registrado en el centro de costo «sin clasificar»."),
		),
		dict(
			paso=_("4. IVA débito fiscal (ventas)"),
			estado=OK if abs(flt(r.iva_debito) - flt(r.iva_esperado_ventas)) <= 1 else INFO,
			monto=r.iva_debito,
			detalle=_("13 % de lo facturado ({0}) = {1}").format(fmt(r.ventas_brutas), fmt(r.iva_esperado_ventas)),
		),
		dict(paso=_("5. IVA crédito fiscal (compras)"), estado=INFO, monto=r.iva_credito, detalle=_("Comparar con el Libro de Compras IVA.")),
		dict(
			paso=_("6. Saldo IVA (Form. 200)"),
			estado=INFO,
			monto=r.iva_saldo,
			detalle=_("Positivo = a pagar; negativo = saldo a favor (antes de saldos de meses anteriores)."),
		),
		dict(
			paso=_("7. IT del mes (Form. 400)"),
			estado=OK if it_ok else PENDIENTE,
			monto=r.it_calculado,
			detalle=_("3 % de {0}. Registrado: {1}. Asiento: {2}").format(
				fmt(r.ventas_brutas),
				fmt(r.it_registrado),
				(r.asiento_it.name + (" (borrador)" if r.asiento_it.docstatus == 0 else "")) if r.asiento_it else _("no creado"),
			),
		),
		dict(
			paso=_("8. Depreciación"),
			estado=OK if r.depreciacion or not r.activos_vigentes else PENDIENTE,
			detalle=_("Asientos de depreciación del mes: {0}. Activos vigentes: {1}.").format(r.depreciacion, r.activos_vigentes),
		),
		dict(
			paso=_("9. Bloquear el mes"),
			estado=OK if r.periodo_bloqueado else PENDIENTE,
			detalle=r.periodo_bloqueado or _("Usa el botón «Bloquear mes» cuando todo lo anterior esté listo."),
		),
	]
	message = _("Cierre de {0} — {1}").format(r.mes, r.company)
	return columns, data, message
