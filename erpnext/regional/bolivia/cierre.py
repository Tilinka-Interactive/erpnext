"""Cierre de mes (Bolivia): resumen/checklist, asiento de IT y bloqueo del mes."""

import calendar

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from erpnext.regional.bolivia.constants import IT_RATE, IVA_RATE
from erpnext.regional.bolivia.utils import company_setting, is_bolivia

DOCTYPES_BORRADOR = ("Sales Invoice", "Purchase Invoice", "Journal Entry", "Payment Entry", "Purchase Receipt", "Delivery Note")
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def rango_mes(year, month):
	year, month = cint(year), cint(month)
	return getdate(f"{year}-{month:02d}-01"), getdate(f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}")


def _check(company):
	if not is_bolivia(company):
		frappe.throw(_("La empresa {0} no está en Bolivia.").format(company))


def _saldo(company, account, desde, hasta, signo=1):
	if not account:
		return 0.0
	r = frappe.db.sql(
		"""select coalesce(sum(debit - credit), 0) from `tabGL Entry`
		where company=%s and account=%s and is_cancelled=0 and posting_date between %s and %s
		and voucher_type != 'Period Closing Voucher'""",
		(company, account, desde, hasta),
	)
	return flt(r[0][0]) * signo


def ventas_brutas(company, desde, hasta):
	"""Total facturado del mes (con IVA), neto de devoluciones = base del IT."""
	r = frappe.db.sql(
		"""select coalesce(sum(base_grand_total), 0) from `tabSales Invoice`
		where company=%s and docstatus=1 and posting_date between %s and %s""",
		(company, desde, hasta),
	)
	return flt(r[0][0])


def ingresos_por_unidad(company, desde, hasta):
	"""Ingresos del mes por centro de costo (para repartir el IT)."""
	return frappe.db.sql(
		"""select gle.cost_center, sum(gle.credit - gle.debit) as monto
		from `tabGL Entry` gle join `tabAccount` acc on acc.name = gle.account
		where gle.company=%s and gle.is_cancelled=0 and acc.root_type='Income'
		and gle.posting_date between %s and %s and gle.voucher_type != 'Period Closing Voucher'
		group by gle.cost_center having monto > 0""",
		(company, desde, hasta),
		as_dict=True,
	)


def _marca_it(year, month):
	return f"[IT-BO-{cint(year)}-{cint(month):02d}]"


@frappe.whitelist()
def resumen_mes(company: str, year: int, month: int):
	_check(company)
	desde, hasta = rango_mes(year, month)

	borradores = {
		dt: frappe.db.count(dt, {"company": company, "docstatus": 0, "posting_date": ("between", (desde, hasta))})
		for dt in DOCTYPES_BORRADOR
	}
	iva_debito = _saldo(company, company_setting(company, "bo_cuenta_iva_debito"), desde, hasta, -1)
	iva_credito = _saldo(company, company_setting(company, "bo_cuenta_iva_credito"), desde, hasta, 1)
	brutas = ventas_brutas(company, desde, hasta)
	it_calculado = flt(brutas * IT_RATE / 100, 2)
	it_registrado = _saldo(company, company_setting(company, "bo_cuenta_it_gasto"), desde, hasta, 1)
	asiento_it = frappe.db.get_value(
		"Journal Entry",
		{"company": company, "docstatus": ("<", 2), "user_remark": ("like", f"%{_marca_it(year, month)}%")},
		["name", "docstatus"],
		as_dict=True,
	)
	depreciacion = frappe.db.count(
		"Journal Entry",
		{"company": company, "docstatus": 1, "voucher_type": "Depreciation Entry", "posting_date": ("between", (desde, hasta))},
	)
	activos = frappe.db.count("Asset", {"company": company, "docstatus": 1, "status": ("not in", ("Fully Depreciated", "Sold", "Scrapped"))})
	sin_clasificar = company_setting(company, "bo_centro_costo_sin_clasificar")
	gastos_sin_clasificar = 0.0
	if sin_clasificar:
		gastos_sin_clasificar = flt(
			frappe.db.sql(
				"""select coalesce(sum(gle.debit - gle.credit),0) from `tabGL Entry` gle
				join `tabAccount` acc on acc.name=gle.account
				where gle.company=%s and gle.is_cancelled=0 and acc.report_type='Profit and Loss'
				and gle.cost_center=%s and gle.posting_date between %s and %s and gle.voucher_type != 'Period Closing Voucher'""",
				(company, sin_clasificar, desde, hasta),
			)[0][0]
		)
	periodo = frappe.db.get_value(
		"Accounting Period", {"company": company, "start_date": ("<=", desde), "end_date": (">=", hasta), "disabled": 0}, "name"
	)
	return frappe._dict(
		company=company,
		desde=desde,
		hasta=hasta,
		mes=f"{MESES[cint(month)]} {cint(year)}",
		borradores=borradores,
		total_borradores=sum(borradores.values()),
		iva_debito=iva_debito,
		iva_credito=iva_credito,
		iva_saldo=flt(iva_debito - iva_credito, 2),
		ventas_brutas=brutas,
		iva_esperado_ventas=flt(brutas * IVA_RATE / 100, 2),
		it_calculado=it_calculado,
		it_registrado=it_registrado,
		asiento_it=asiento_it,
		depreciacion=depreciacion,
		activos_vigentes=activos,
		gastos_sin_clasificar=gastos_sin_clasificar,
		periodo_bloqueado=periodo,
	)


@frappe.whitelist()
def crear_asiento_it(company: str, year: int, month: int):
	"""Crea en BORRADOR el asiento del IT del mes (3 % de lo facturado), repartido por unidad de negocio."""
	frappe.only_for(("System Manager", "Accounts Manager", "Accounts User"))
	_check(company)
	desde, hasta = rango_mes(year, month)
	marca = _marca_it(year, month)

	existente = frappe.db.get_value(
		"Journal Entry", {"company": company, "docstatus": ("<", 2), "user_remark": ("like", f"%{marca}%")}, "name"
	)
	if existente:
		frappe.throw(_("Ya existe el asiento de IT de este mes: {0}").format(existente))

	gasto = company_setting(company, "bo_cuenta_it_gasto")
	por_pagar = company_setting(company, "bo_cuenta_it_por_pagar")
	if not (gasto and por_pagar):
		frappe.throw(_("Configura las cuentas de IT en la empresa (sección Bolivia)."))

	total = flt(ventas_brutas(company, desde, hasta) * IT_RATE / 100, 2)
	if total <= 0:
		frappe.throw(_("No hay ventas facturadas en {0}.").format(f"{MESES[cint(month)]} {cint(year)}"))

	sin_clasificar = company_setting(company, "bo_centro_costo_sin_clasificar")
	unidades = [u for u in ingresos_por_unidad(company, desde, hasta) if u.cost_center]
	base = sum(flt(u.monto) for u in unidades)
	filas = []
	if base:
		acumulado = 0.0
		for i, u in enumerate(unidades):
			monto = flt(total - acumulado, 2) if i == len(unidades) - 1 else flt(total * flt(u.monto) / base, 2)
			acumulado += monto
			filas.append({"account": gasto, "debit_in_account_currency": monto, "cost_center": u.cost_center})
	else:
		filas.append({"account": gasto, "debit_in_account_currency": total, "cost_center": sin_clasificar})

	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"company": company,
			"voucher_type": "Journal Entry",
			"posting_date": hasta,
			"title": f"IT {MESES[cint(month)]} {cint(year)}",
			"user_remark": f"Impuesto a las Transacciones {IT_RATE:g}% sobre ventas facturadas de {MESES[cint(month)]} {cint(year)} {marca}",
		}
	)
	for f in filas:
		je.append("accounts", f)
	je.append("accounts", {"account": por_pagar, "credit_in_account_currency": total})
	je.flags.ignore_permissions = True
	je.insert()
	return je.name


@frappe.whitelist()
def cerrar_mes(company: str, year: int, month: int):
	"""Bloquea el mes con un Accounting Period (nadie puede registrar con fecha de ese mes)."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	_check(company)
	desde, hasta = rango_mes(year, month)
	abbr = frappe.get_cached_value("Company", company, "abbr")
	nombre = f"{cint(year)}-{cint(month):02d} - {abbr}"
	if frappe.db.exists("Accounting Period", nombre):
		return nombre
	ap = frappe.get_doc(
		{"doctype": "Accounting Period", "period_name": f"{cint(year)}-{cint(month):02d}", "company": company, "start_date": desde, "end_date": hasta}
	)
	ap.bootstrap_doctypes_for_closing()
	ap.insert(ignore_permissions=True)
	return ap.name
