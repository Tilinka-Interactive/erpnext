"""Escenario de prueba end-to-end de la localización Bolivia.

Se ejecuta contra un sitio con una empresa boliviana ya configurada (configurar_empresa) y por
defecto deshace todo al final (rollback):

  bench --site dev.localhost execute erpnext.regional.bolivia.escenario_prueba.run --kwargs "{'company': 'Tilinka'}"
"""

import traceback

import frappe
from frappe.utils import flt, getdate, nowdate

from erpnext.accounts.services.taxes import TaxService
from erpnext.regional.bolivia import constants as C

RESULTADOS = []


def check(nombre, cond, detalle=""):
	RESULTADOS.append({"prueba": nombre, "ok": bool(cond), "detalle": str(detalle)[-1200:]})


def debe_fallar(nombre, fn, contiene=""):
	try:
		with_savepoint(fn)
	except Exception as e:
		msg = str(e)
		check(nombre, contiene.lower() in msg.lower(), msg)
		return
	check(nombre, False, "no lanzó error")


def seccion(nombre, fn, *args):
	"""Corre una sección; si lanza un error lo registra como falla y sigue con las demás."""
	try:
		with_savepoint(lambda: fn(*args))
	except Exception as e:
		check(f"{nombre}: sección completa", False, f"{type(e).__name__}: {e}")


def with_savepoint(fn):
	frappe.db.savepoint("bo_test")
	try:
		return fn()
	except Exception:
		frappe.db.rollback(save_point="bo_test")
		raise


def _cc(company, nombre):
	return frappe.db.get_value("Cost Center", {"company": company, "cost_center_name": nombre, "is_group": 0})


def _servicio(company):
	"""Ítem de venta no inventariable para facturar."""
	code = "BO-TEST-SERVICIO"
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": "Servicio de prueba Bolivia",
				"item_group": "Services" if frappe.db.exists("Item Group", "Services") else "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 0,
				"is_sales_item": 1,
			}
		).insert(ignore_permissions=True)
	return code


def _cliente():
	name = "BO TEST CLIENTE SRL"
	if not frappe.db.exists("Customer", name):
		frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": name,
				"customer_type": "Company",
				"tax_id": "1020304050",
				"bo_tipo_documento": "5 - NIT",
				"bo_razon_social": "BO TEST CLIENTE S.R.L.",
			}
		).insert(ignore_permissions=True)
	return name


def _proveedor():
	name = "BO TEST PROVEEDOR"
	if not frappe.db.exists("Supplier", name):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": name,
				"tax_id": "7654321",
				"supplier_group": frappe.db.get_value("Supplier Group", {"is_group": 0}),
			}
		).insert(ignore_permissions=True)
	return name


def venta(company, monto, cost_center, submit=True, **extra):
	si = frappe.new_doc("Sales Invoice")
	si.update({"company": company, "customer": _cliente(), "posting_date": nowdate(), "due_date": nowdate(), **extra})
	si.append("items", {"item_code": _servicio(company), "qty": 1, "rate": monto, "cost_center": cost_center})
	si.taxes_and_charges = frappe.db.get_value("Sales Taxes and Charges Template", {"company": company, "title": C.PLANTILLA_VENTA})
	TaxService(si).append_taxes_from_master()
	si.insert(ignore_permissions=True)
	if submit:
		si.submit()
	return si


def compra(company, monto, cost_center, con_factura=1, con_iva=True, submit=True, item_code="GASTO-TRANSPORTE"):
	pi = frappe.new_doc("Purchase Invoice")
	pi.update(
		{
			"company": company,
			"supplier": _proveedor(),
			"posting_date": nowdate(),
			"bill_no": frappe.generate_hash(length=6),
			"bill_date": nowdate(),
			"bo_con_factura": con_factura,
			"bo_codigo_autorizacion": "ABC123",
		}
	)
	pi.append("items", {"item_code": item_code, "qty": 1, "rate": monto, "cost_center": cost_center})
	if con_iva:
		pi.taxes_and_charges = frappe.db.get_value(
			"Purchase Taxes and Charges Template", {"company": company, "title": C.PLANTILLA_COMPRA}
		)
		TaxService(pi).append_taxes_from_master()
	pi.insert(ignore_permissions=True)
	if submit:
		pi.submit()
	return pi


def run(company="Tilinka", keep=0):
	RESULTADOS.clear()
	frappe.flags.mute_messages = True
	try:
		_run(company)
	except Exception:
		check("escenario completo sin excepciones", False, traceback.format_exc()[-1500:])
	finally:
		frappe.flags.mute_messages = False
		if not int(keep):
			frappe.db.rollback()

	ok = sum(r["ok"] for r in RESULTADOS)
	print(f"\n=== Escenario Bolivia: {ok}/{len(RESULTADOS)} OK ===")
	for r in RESULTADOS:
		print(("  OK   " if r["ok"] else "  FAIL ") + r["prueba"] + ("" if r["ok"] else f"  -> {r['detalle']}"))
	return f"{ok}/{len(RESULTADOS)} OK"


def _run(company):
	from erpnext.regional.bolivia.cierre import crear_asiento_it, resumen_mes
	from erpnext.regional.bolivia.importar_gastos import importar
	from erpnext.regional.bolivia.utils import monto_literal
	from erpnext.regional.report.libro_de_compras_iva.libro_de_compras_iva import execute as libro_compras
	from erpnext.regional.report.libro_de_ventas_iva.libro_de_ventas_iva import execute as libro_ventas
	from erpnext.regional.report.cierre_mensual_bolivia.cierre_mensual_bolivia import execute as cierre

	comp = frappe.get_cached_doc("Company", company)
	bogs, ovum = _cc(company, "BOGS"), _cc(company, "Ovum")
	check("configuración: unidades de negocio creadas", bogs and ovum, f"{bogs} {ovum}")
	check("configuración: cuentas IVA/IT en la empresa", all(comp.get(f) for f in ("bo_cuenta_iva_debito", "bo_cuenta_iva_credito", "bo_cuenta_it_gasto", "bo_cuenta_it_por_pagar")))

	# 1. monto en letras
	check("monto literal 1251,50", monto_literal(1251.5) == "MIL DOSCIENTOS CINCUENTA Y UN 50/100 BOLIVIANOS", monto_literal(1251.5))
	check("monto literal 1000,00", monto_literal(1000) == "MIL 00/100 BOLIVIANOS", monto_literal(1000))

	# 2. venta: IVA 13 % del total
	si = venta(company, 1000, bogs)
	iva = sum(flt(t.tax_amount) for t in si.taxes if t.account_head == comp.bo_cuenta_iva_debito)
	check("venta 1000: IVA = 130", flt(iva, 2) == 130, iva)
	check("venta 1000: neto = 870 y total = 1000", flt(si.net_total, 2) == 870 and flt(si.grand_total, 2) == 1000, f"{si.net_total} {si.grand_total}")
	check("venta: datos fiscales traídos del cliente", si.bo_nit_ci == "1020304050" and si.bo_razon_social == "BO TEST CLIENTE S.R.L.", f"{si.bo_nit_ci} {si.bo_razon_social}")
	gl = frappe.get_all("GL Entry", {"voucher_no": si.name, "is_cancelled": 0}, ["account", "debit", "credit", "cost_center"])
	check("venta: asiento IVA débito 130 en el mayor", any(g.account == comp.bo_cuenta_iva_debito and flt(g.credit) == 130 for g in gl), gl)

	# 3. venta sin unidad de negocio -> bloqueada
	debe_fallar("venta en «sin clasificar» bloqueada", lambda: venta(company, 500, comp.bo_centro_costo_sin_clasificar), "unidad de negocio")

	# 4. compra con factura: crédito fiscal 13 % del total
	pi = compra(company, 289, ovum)
	cf = sum(flt(t.tax_amount) for t in pi.taxes if t.account_head == comp.bo_cuenta_iva_credito)
	check("compra 289: crédito fiscal = 37,57", flt(cf, 2) == 37.57, cf)
	check("compra 289: total a pagar = 289 (no suma IVA encima)", flt(pi.grand_total, 2) == 289, pi.grand_total)
	check("compra: NIT del proveedor traído", pi.bo_nit_proveedor == "7654321", pi.bo_nit_proveedor)

	# 5. compra sin factura con IVA -> bloqueada; sin IVA -> ok
	debe_fallar("compra sin factura con IVA bloqueada", lambda: compra(company, 100, ovum, con_factura=0), "sin factura")
	pi2 = compra(company, 100, ovum, con_factura=0, con_iva=False)
	check("compra sin factura sin IVA: total 100", flt(pi2.grand_total) == 100, pi2.grand_total)

	# 6. asientos manuales y unidad de negocio
	gasto = comp.bo_cuenta_it_gasto
	caja = frappe.db.get_value("Account", {"company": company, "account_type": "Cash", "is_group": 0})

	def je(cc):
		d = frappe.new_doc("Journal Entry")
		d.update({"company": company, "posting_date": nowdate(), "voucher_type": "Journal Entry"})
		d.append("accounts", {"account": gasto, "debit_in_account_currency": 50, "cost_center": cc})
		d.append("accounts", {"account": caja, "credit_in_account_currency": 50})
		d.insert(ignore_permissions=True)
		return d

	debe_fallar("asiento de gasto sin unidad bloqueado", lambda: je(comp.bo_centro_costo_sin_clasificar), "unidad de negocio")
	check("asiento de gasto con unidad aceptado", je(bogs).name)

	# 7. libros IVA
	hoy = getdate(nowdate())
	filtros = {"company": company, "from_date": hoy.replace(day=1), "to_date": hoy}
	_, compras = libro_compras(filtros)
	fila = next((r for r in compras if r["factura_erp"] == pi.name), None)
	check("libro de compras incluye la compra con factura", fila is not None)
	check("libro de compras: crédito calculado = registrado", fila and fila["credito_fiscal"] == fila["credito_registrado"] == 37.57, fila)
	check("libro de compras excluye compras sin factura", not any(r["factura_erp"] == pi2.name for r in compras))
	_, ventas = libro_ventas(filtros)
	fila = next((r for r in ventas if r["factura_erp"] == si.name), None)
	check("libro de ventas: débito 130, NIT y estado V", fila and fila["debito_fiscal"] == 130 and fila["nit_ci"] == "1020304050" and fila["estado"] == "V", fila)
	si.cancel()
	_, ventas = libro_ventas(filtros)
	fila = next((r for r in ventas if r["factura_erp"] == si.name), None)
	check("libro de ventas: factura anulada con estado A e importes 0", fila and fila["estado"] == "A" and fila["importe_total"] == 0, fila)

	# 8. cierre de mes + IT
	venta(company, 2000, bogs)
	venta(company, 1000, ovum)
	r = resumen_mes(company, hoy.year, hoy.month)
	check("resumen: IT calculado = 3 % de ventas", flt(r.it_calculado, 2) == flt(r.ventas_brutas * 0.03, 2), r.it_calculado)
	nombre = crear_asiento_it(company, hoy.year, hoy.month)
	je_it = frappe.get_doc("Journal Entry", nombre)
	debitos = [a for a in je_it.accounts if flt(a.debit_in_account_currency)]
	check("asiento IT en borrador y cuadrado", je_it.docstatus == 0 and flt(je_it.total_debit, 2) == flt(r.it_calculado, 2), f"{je_it.total_debit} vs {r.it_calculado}")
	check("asiento IT repartido por unidad de negocio", {a.cost_center for a in debitos} >= {bogs, ovum}, [(a.cost_center, a.debit_in_account_currency) for a in debitos])
	debe_fallar("asiento IT no se duplica", lambda: crear_asiento_it(company, hoy.year, hoy.month), "ya existe")
	cols, data, msg = cierre({"company": company, "year": hoy.year, "month": hoy.month})[:3]
	check("reporte de cierre genera 9 pasos", len(data) == 9, msg)

	# 9. formato de impresión
	si3 = venta(company, 1251.5, bogs)
	html = frappe.get_print("Sales Invoice", si3.name, print_format=C.PRINT_FORMAT_FACTURA, doc=si3)
	check("formato Factura Bolivia: monto en letras y NIT", "CINCUENTA Y UN 50/100 BOLIVIANOS" in html and "1020304050" in html)

	# 10. importador de gastos
	filas = [
		{
			"Fecha": hoy.strftime("%d/%m/%Y"),
			"Proveedor": "BO TEST PROVEEDOR",
			"NIT": "7654321",
			"Número factura": "9001",
			"Código autorización": "XYZ",
			"Con factura": "SI",
			"Ítem gasto": "GASTO-MATERIALES",
			"Descripción": "Cables HDMI",
			"Monto": "1.150,00",
			"Unidad negocio": "PoseBooth",
		},
		{
			"Fecha": hoy.isoformat(),
			"Proveedor": "Taxi",
			"Con factura": "NO",
			"Ítem gasto": "GASTO-TRANSPORTE",
			"Monto": 35,
			"Unidad negocio": "Domus",
			"Pagado con": caja,
		},
		{"Fecha": hoy.isoformat(), "Con factura": "NO", "Monto": 10, "Unidad negocio": "No existe"},
	]
	prueba = importar(company, rows=filas, dry_run=1)
	check("importador (prueba): 2 ok y 1 error", [p["estado"] for p in prueba] == ["ok", "ok", "error"], prueba)
	real = importar(company, rows=filas[:2], dry_run=0)
	check("importador: crea compra y asiento en borrador", [p["estado"] for p in real] == ["creado", "creado"], real)
	if real and real[0].get("documento"):
		p = frappe.get_doc("Purchase Invoice", real[0]["documento"])
		cf = sum(flt(t.tax_amount) for t in p.taxes if t.account_head == comp.bo_cuenta_iva_credito)
		check("importador: compra 1.150 con crédito 149,50", p.docstatus == 0 and flt(cf, 2) == 149.5, cf)
	dup = importar(company, rows=filas[:1], dry_run=1)
	check("importador detecta factura duplicada", dup[0]["estado"] == "duplicado", dup)

	# 11. inventario: compra con stock -> venta con stock -> costo de venta
	seccion("inventario", _inventario, company, comp, bogs)

	# 12. retenciones (plantillas desactivadas por defecto)
	seccion("retenciones", _retenciones, company, comp, ovum)

	# 13. UFV y actualización de activos
	seccion("UFV", _ufv)

	# 14. chatbot: QR + registro de un gasto
	from erpnext.regional.bolivia.importar_gastos import leer_qr_factura, registrar

	q = leer_qr_factura("https://siat.impuestos.gob.bo/consulta/QR?nit=7654321&cuf=ABCDEF123&numero=77&t=2")
	check("QR SIAT: NIT, CUF y número", (q.nit, q.codigo_autorizacion, q.numero_factura) == ("7654321", "ABCDEF123", "77"), q)
	q2 = leer_qr_factura("7654321|1500|29040011007|01/12/2026|116.00|116.00|7B-F3-48-A8|1020304050|0|0|0|0")
	check("QR antiguo: código de control y monto", q2.codigo_control == "7B-F3-48-A8" and q2.monto == "116.00", q2)
	r = registrar(
		company,
		{"fecha": nowdate(), "proveedor": "BO TEST PROVEEDOR", "monto": 116, "item_gasto": "GASTO-TELECOM", "unidad_negocio": "ERP"},
		qr="https://siat.impuestos.gob.bo/consulta/QR?nit=7654321&cuf=CUFCHATBOT&numero=78&t=2",
	)
	ok = r.get("estado") == "creado" and frappe.db.get_value("Purchase Invoice", r.get("documento"), ["bo_codigo_autorizacion", "bill_no", "docstatus"]) == ("CUFCHATBOT", "78", 0)
	check("chatbot: gasto con QR queda en borrador con CUF y número", ok, r)

	# 15. chatbot por la API: facturas creadas sin filas de impuesto
	seccion("chatbot API", _chatbot_api, company, bogs)

	# 16. contratos
	check("empleado: campo tipo de contrato", frappe.get_meta("Employee").has_field("bo_tipo_contrato"))


def _insertar_como_api(datos):
	"""Igual que POST /api/resource: frappe.get_doc(dict).insert(), sin TaxService."""
	return frappe.get_doc(datos).insert(ignore_permissions=True)


def _iva(doc, cuenta):
	return sum(flt(t.base_tax_amount_after_discount_amount) for t in doc.taxes if t.account_head == cuenta)


def _chatbot_api(company, cc):
	comp = frappe.get_cached_doc("Company", company)
	base_pi = {
		"doctype": "Purchase Invoice",
		"company": company,
		"supplier": _proveedor(),
		"posting_date": nowdate(),
		"bill_date": nowdate(),
		"items": [{"item_code": "GASTO-TELECOM", "qty": 1, "rate": 116, "cost_center": cc}],
	}
	plantilla = frappe.db.get_value("Purchase Taxes and Charges Template", {"company": company, "title": C.PLANTILLA_COMPRA})
	pi = _insertar_como_api({**base_pi, "bill_no": "API-1", "taxes_and_charges": plantilla})
	check("API compra con plantilla: crédito fiscal 15,08 de 116", flt(_iva(pi, comp.bo_cuenta_iva_credito), 2) == 15.08, pi.taxes)
	check("API compra con plantilla: total 116", flt(pi.grand_total, 2) == 116, pi.grand_total)

	pi = _insertar_como_api({**base_pi, "bill_no": "API-2"})
	check("API compra sin plantilla: aplica IVA por defecto", flt(_iva(pi, comp.bo_cuenta_iva_credito), 2) == 15.08, pi.taxes_and_charges)

	pi = _insertar_como_api({**base_pi, "bill_no": "API-3", "bo_con_factura": 0})
	check("API compra sin factura: sin IVA", not pi.taxes and flt(pi.grand_total) == 116, pi.taxes)

	base_si = {
		"doctype": "Sales Invoice",
		"company": company,
		"customer": _cliente(),
		"posting_date": nowdate(),
		"due_date": nowdate(),
		"items": [{"item_code": _servicio(company), "qty": 1, "rate": 1000, "cost_center": cc}],
	}
	si = _insertar_como_api({**base_si, "bo_numero_factura": "API-900"})
	check("API venta sin plantilla: IVA 130 de 1000", flt(_iva(si, comp.bo_cuenta_iva_debito), 2) == 130 and flt(si.grand_total, 2) == 1000, si.taxes)
	debe_fallar("API venta con Nº de factura repetido bloqueada", lambda: _insertar_como_api({**base_si, "bo_numero_factura": "API-900"}), "ya está registrada")
	si = _insertar_como_api({**base_si, "bo_sin_iva": 1})
	check("API venta exenta: sin IVA", not si.taxes, si.taxes)


def _retenciones(company, comp, cc):
	titulo = C.RETENCIONES[0][0]
	plantilla = frappe.db.get_value("Purchase Taxes and Charges Template", {"company": company, "title": titulo})
	check("retenciones: plantilla creada y desactivada", plantilla and frappe.db.get_value("Purchase Taxes and Charges Template", plantilla, "disabled") == 1, plantilla)
	if not plantilla:
		return
	frappe.db.set_value("Purchase Taxes and Charges Template", plantilla, "disabled", 0)
	pi = frappe.new_doc("Purchase Invoice")
	pi.update({"company": company, "supplier": _proveedor(), "posting_date": nowdate(), "bo_con_factura": 0, "taxes_and_charges": plantilla})
	pi.append("items", {"item_code": "GASTO-SERV-TERCEROS", "qty": 1, "rate": 1000, "cost_center": cc})
	TaxService(pi).append_taxes_from_master()
	pi.insert(ignore_permissions=True)
	pi.submit()
	check("retención servicios 1000: se paga 845 (IUE 125 + IT 30)", flt(pi.grand_total, 2) == 845, pi.grand_total)
	frappe.db.set_value("Purchase Taxes and Charges Template", plantilla, "disabled", 1)


def _ufv():
	from erpnext.regional.bolivia.ufv import factor, get_ufv
	from erpnext.regional.report.actualizacion_activos_ufv.actualizacion_activos_ufv import calcular

	check("UFV 01/12/2026 = 3,38493 (BCB)", flt(get_ufv("2026-12-01"), 5) == 3.38493, get_ufv("2026-12-01"))
	debe_fallar("UFV de fecha no publicada avisa", lambda: get_ufv("2027-06-30"), "todavía no publicó")
	activo = frappe._dict(
		name="X", asset_name="Laptop", asset_category=None, purchase_date=getdate("2025-03-01"), available_for_use_date=None,
		net_purchase_amount=10000, opening_accumulated_depreciation=0, vida_util=4,
	)
	f = calcular(activo, getdate("2026-11-30"))
	esperado = flt(10000 * factor("2025-03-01", "2026-11-30"), 2)
	check("activo: valor actualizado = costo × UFV cierre / UFV compra", abs(flt(f["valor_actualizado"]) - esperado) <= 0.05, f"{f['valor_actualizado']} vs {esperado}")
	check(
		"activo: neto = valor actualizado - dep. acumulada, y la gestión deprecia 1/4",
		abs(f["valor_neto"] - (f["valor_actualizado"] - f["dep_acum_cierre"])) <= 0.01 and abs(f["depreciacion_gestion"] - f["valor_actualizado"] / 4) <= 0.05,
		f,
	)


def _inventario(company, comp, cc):
	code = "BO-TEST-STOCK"
	wh = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0, "warehouse_name": ("like", "%terminados%")}) or frappe.db.get_value(
		"Warehouse", {"company": company, "is_group": 0}
	)
	if not frappe.db.exists("Item", code):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": code,
				"item_name": "Producto de prueba Bolivia",
				"item_group": "Products" if frappe.db.exists("Item Group", "Products") else "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 1,
				"valuation_method": "FIFO",
			}
		).insert(ignore_permissions=True)

	pi = frappe.new_doc("Purchase Invoice")
	pi.update(
		{
			"company": company,
			"supplier": _proveedor(),
			"posting_date": nowdate(),
			"bill_no": frappe.generate_hash(length=6),
			"update_stock": 1,
			"set_warehouse": wh,
			"bo_con_factura": 1,
			"bo_codigo_autorizacion": "STOCK1",
		}
	)
	pi.append("items", {"item_code": code, "qty": 10, "rate": 100, "warehouse": wh, "cost_center": cc})
	pi.taxes_and_charges = frappe.db.get_value("Purchase Taxes and Charges Template", {"company": company, "title": C.PLANTILLA_COMPRA})
	TaxService(pi).append_taxes_from_master()
	pi.insert(ignore_permissions=True)
	pi.submit()
	sle = frappe.get_all("Stock Ledger Entry", {"voucher_no": pi.name, "is_cancelled": 0}, ["actual_qty", "valuation_rate"])
	check("inventario: compra de 10 a Bs 100 (con IVA) entra a costo 87", sle and flt(sle[0].valuation_rate, 2) == 87, sle)

	si = frappe.new_doc("Sales Invoice")
	si.update({"company": company, "customer": _cliente(), "posting_date": nowdate(), "due_date": nowdate(), "update_stock": 1, "set_warehouse": wh})
	si.append("items", {"item_code": code, "qty": 4, "rate": 200, "warehouse": wh, "cost_center": cc})
	si.taxes_and_charges = frappe.db.get_value("Sales Taxes and Charges Template", {"company": company, "title": C.PLANTILLA_VENTA})
	TaxService(si).append_taxes_from_master()
	si.insert(ignore_permissions=True)
	si.submit()
	saldo = frappe.db.get_value("Bin", {"item_code": code, "warehouse": wh}, "actual_qty")
	check("inventario: quedan 6 unidades", flt(saldo) == 6, saldo)
	gl = frappe.get_all("GL Entry", {"voucher_no": si.name, "is_cancelled": 0}, ["account", "debit", "credit"])
	costo = sum(flt(g.debit) for g in gl if frappe.get_cached_value("Account", g.account, "root_type") == "Expense")
	check("inventario: costo de venta = 4 × 87 = 348", flt(costo, 2) == 348, gl)
