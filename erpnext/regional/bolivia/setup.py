"""Instalación de la localización Bolivia.

- `after_migrate`: crea/actualiza los campos personalizados si hay una empresa boliviana.
- `configurar_empresa(company)`: configura impuestos, unidades de negocio, ítems de gasto y formatos
  de UNA empresa. Se ejecuta a mano (cambia la configuración contable):
  bench --site <sitio> execute erpnext.regional.bolivia.setup.configurar_empresa --kwargs "{'company': 'Tilinka'}"
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from erpnext.regional.bolivia import constants as C
from erpnext.regional.bolivia.utils import any_bolivia_company, is_bolivia


def setup(company=None, patch=True):
	make_custom_fields()


def after_migrate():
	if any_bolivia_company():
		make_custom_fields()


# ---------------------------------------------------------------- campos


def _f(fieldname, label, fieldtype="Data", **kw):
	return dict(fieldname=fieldname, label=label, fieldtype=fieldtype, **kw)


def get_custom_fields():
	tipos_doc = "\n".join(C.TIPOS_DOCUMENTO)
	return {
		"Company": [
			_f("bo_section", "Bolivia (impuestos)", "Section Break", insert_after="default_operating_cost_account", collapsible=1),
			_f("bo_cuenta_iva_debito", "Cuenta IVA débito fiscal", "Link", options="Account", insert_after="bo_section"),
			_f("bo_cuenta_iva_credito", "Cuenta IVA crédito fiscal", "Link", options="Account", insert_after="bo_cuenta_iva_debito"),
			_f("bo_col_1", "", "Column Break", insert_after="bo_cuenta_iva_credito"),
			_f("bo_cuenta_it_gasto", "Cuenta gasto IT", "Link", options="Account", insert_after="bo_col_1"),
			_f("bo_cuenta_it_por_pagar", "Cuenta IT por pagar", "Link", options="Account", insert_after="bo_cuenta_it_gasto"),
			_f("bo_col_2", "", "Column Break", insert_after="bo_cuenta_it_por_pagar"),
			_f(
				"bo_exigir_unidad_negocio",
				"Exigir unidad de negocio en gastos e ingresos",
				"Check",
				insert_after="bo_col_2",
				description="Las cuentas de resultados no se pueden registrar en el centro de costo «sin clasificar».",
			),
			_f(
				"bo_centro_costo_sin_clasificar",
				"Centro de costo «sin clasificar»",
				"Link",
				options="Cost Center",
				insert_after="bo_exigir_unidad_negocio",
			),
		],
		"Customer": [
			_f("bo_section", "Datos fiscales (Bolivia)", "Section Break", insert_after="tax_id", collapsible=1),
			_f("bo_tipo_documento", "Tipo de documento", "Select", options=tipos_doc, default="5 - NIT", insert_after="bo_section"),
			_f("bo_complemento", "Complemento (CI)", insert_after="bo_tipo_documento"),
			_f("bo_col_1", "", "Column Break", insert_after="bo_complemento"),
			_f(
				"bo_razon_social",
				"Razón social para factura",
				insert_after="bo_col_1",
				description="Si se deja vacío se usa el nombre del cliente. El número va en «Tax ID» (NIT/CI).",
			),
		],
		"Employee": [
			_f(
				"bo_tipo_contrato",
				"Tipo de contrato (Bolivia)",
				"Select",
				options="\n".join(C.TIPOS_CONTRATO),
				default=C.TIPOS_CONTRATO[0],
				insert_after="date_of_joining",
				description="Los contratos sin beneficios de ley no entran en planilla; se pagan como servicios (factura o retención).",
			),
		],
		"Item": [
			_f("bo_section", "Códigos SIN (Bolivia)", "Section Break", insert_after="description", collapsible=1),
			_f("bo_codigo_actividad", "Código de actividad económica", insert_after="bo_section"),
			_f("bo_codigo_producto_sin", "Código de producto SIN", insert_after="bo_codigo_actividad"),
			_f("bo_col_1", "", "Column Break", insert_after="bo_codigo_producto_sin"),
			_f("bo_unidad_medida_sin", "Unidad de medida SIN", insert_after="bo_col_1"),
		],
		"Sales Invoice": [
			_f("bo_section", "Datos fiscales (Bolivia)", "Section Break", insert_after="customer_name", collapsible=1),
			_f(
				"bo_tipo_documento",
				"Tipo de documento",
				"Select",
				options=tipos_doc,
				fetch_from="customer.bo_tipo_documento",
				fetch_if_empty=1,
				insert_after="bo_section",
			),
			_f("bo_nit_ci", "NIT / CI del cliente", fetch_from="customer.tax_id", fetch_if_empty=1, insert_after="bo_tipo_documento"),
			_f("bo_complemento", "Complemento", fetch_from="customer.bo_complemento", fetch_if_empty=1, insert_after="bo_nit_ci"),
			_f("bo_col_1", "", "Column Break", insert_after="bo_complemento"),
			_f("bo_razon_social", "Razón social", fetch_from="customer.bo_razon_social", fetch_if_empty=1, insert_after="bo_col_1"),
			_f("bo_numero_factura", "Nº de factura (SIN)", insert_after="bo_razon_social", no_copy=1),
			_f("bo_codigo_autorizacion", "Código de autorización / CUF", insert_after="bo_numero_factura", no_copy=1),
			_f("bo_col_2", "", "Column Break", insert_after="bo_codigo_autorizacion"),
			_f("bo_codigo_control", "Código de control", insert_after="bo_col_2", no_copy=1),
			_f("bo_importe_exento", "Importe exento / no sujeto a IVA", "Currency", insert_after="bo_codigo_control", no_copy=1),
			_f("bo_sin_iva", "Venta sin IVA (exenta / tasa cero)", "Check", insert_after="bo_importe_exento"),
		],
		"Purchase Invoice": [
			_f("bo_section", "Factura del proveedor (Bolivia)", "Section Break", insert_after="supplier_name", collapsible=0),
			_f("bo_con_factura", "Con factura", "Check", default="1", insert_after="bo_section"),
			_f(
				"bo_nit_proveedor",
				"NIT del proveedor",
				fetch_from="supplier.tax_id",
				fetch_if_empty=1,
				insert_after="bo_con_factura",
				depends_on="bo_con_factura",
			),
			_f("bo_codigo_autorizacion", "Código de autorización / CUF", insert_after="bo_nit_proveedor", depends_on="bo_con_factura"),
			_f("bo_col_1", "", "Column Break", insert_after="bo_codigo_autorizacion"),
			_f("bo_codigo_control", "Código de control", insert_after="bo_col_1", default="0", depends_on="bo_con_factura"),
			_f(
				"bo_tipo_compra",
				"Tipo de compra (RCV)",
				"Select",
				options="\n".join(C.TIPOS_COMPRA),
				default=C.TIPOS_COMPRA[0],
				insert_after="bo_codigo_control",
				depends_on="bo_con_factura",
			),
			_f("bo_col_2", "", "Column Break", insert_after="bo_tipo_compra"),
			_f("bo_importe_ice", "Importe ICE / IEHD / tasas", "Currency", insert_after="bo_col_2", depends_on="bo_con_factura"),
			_f(
				"bo_importe_exento",
				"Importe exento / no sujeto a crédito fiscal",
				"Currency",
				insert_after="bo_importe_ice",
				depends_on="bo_con_factura",
			),
		],
	}


def make_custom_fields(update=True):
	create_custom_fields(get_custom_fields(), update=update)


# ---------------------------------------------------------------- empresa


def _account(company, account_name, exclude=None):
	filters = {"company": company, "account_name": account_name, "is_group": 0}
	name = frappe.db.get_value("Account", filters, "name")
	if not name:
		rows = frappe.get_all(
			"Account",
			filters={"company": company, "account_name": ("like", f"%{account_name}%"), "is_group": 0},
			pluck="name",
		)
		rows = [r for r in rows if not exclude or exclude.lower() not in r.lower()]
		name = rows[0] if rows else None
	return name


@frappe.whitelist()
def configurar_empresa(company: str, unidades: list | str | None = None, crear_items_gasto: int = 1):
	"""Configura una empresa boliviana. Idempotente: se puede ejecutar varias veces."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	if not is_bolivia(company):
		frappe.throw(_("La empresa {0} no está en Bolivia.").format(company))
	if isinstance(unidades, str):
		unidades = frappe.parse_json(unidades)

	make_custom_fields()
	resumen = {}
	comp = frappe.get_doc("Company", company)

	# 1) cuentas de impuestos
	cuentas = {
		"bo_cuenta_iva_debito": _account(company, C.CUENTA_IVA_DEBITO),
		"bo_cuenta_iva_credito": _account(company, C.CUENTA_IVA_CREDITO),
		"bo_cuenta_it_gasto": _account(company, C.CUENTA_IT_GASTO),
		"bo_cuenta_it_por_pagar": _account(company, C.CUENTA_IT_POR_PAGAR, exclude="NO USAR"),
	}
	for field, value in cuentas.items():
		if value and not comp.get(field):
			comp.set(field, value)
	resumen["cuentas"] = {k: comp.get(k) for k in cuentas}

	# cuentas por defecto que falten (sin ellas, clientes/proveedores nuevos y ventas con stock fallan)
	defaults = {
		"default_receivable_account": ("Receivable", "Cuentas por Cobrar"),
		"default_payable_account": ("Payable", "Cuentas por Pagar"),
		"default_expense_account": ("Cost of Goods Sold", "Costo"),
	}
	resumen["cuentas_por_defecto_completadas"] = {}
	for field, (account_type, preferida) in defaults.items():
		if comp.get(field):
			continue
		opciones = frappe.get_all(
			"Account", filters={"company": company, "account_type": account_type, "is_group": 0}, pluck="name", order_by="lft"
		)
		elegida = next((o for o in opciones if preferida.lower() in o.lower()), opciones[0] if opciones else None)
		if elegida:
			comp.set(field, elegida)
			resumen["cuentas_por_defecto_completadas"][field] = elegida

	# 2) plantillas de IVA
	resumen["plantillas"] = _configurar_plantillas(comp)

	# 3) unidades de negocio (centros de costo)
	resumen["unidades_negocio"] = _configurar_unidades(comp, unidades or C.UNIDADES_NEGOCIO)
	if not comp.bo_centro_costo_sin_clasificar:
		comp.bo_centro_costo_sin_clasificar = comp.cost_center
	comp.bo_exigir_unidad_negocio = 1

	comp.flags.ignore_mandatory = True
	comp.save(ignore_permissions=True)

	# 4) ítems de gasto
	if int(crear_items_gasto):
		resumen["items_gasto"] = _configurar_items_gasto(company)

	# 5) retenciones (desactivadas) y grupo de proveedores de servicios personales
	resumen["retenciones"] = _configurar_retenciones(comp)
	if not frappe.db.exists("Supplier Group", C.GRUPO_PROVEEDOR_SERVICIOS):
		frappe.get_doc(
			{"doctype": "Supplier Group", "supplier_group_name": C.GRUPO_PROVEEDOR_SERVICIOS, "parent_supplier_group": "All Supplier Groups"}
		).insert(ignore_permissions=True)

	# 6) formatos
	resumen["formatos"] = _configurar_formatos()

	frappe.clear_cache()
	return resumen


def _configurar_plantillas(comp):
	out = {}
	iva_deb, iva_cred = comp.bo_cuenta_iva_debito, comp.bo_cuenta_iva_credito
	if not (iva_deb and iva_cred):
		return {"error": "Faltan las cuentas de IVA en la empresa"}

	specs = (
		("Sales Taxes and Charges Template", C.PLANTILLA_VENTA, iva_deb, {}),
		("Purchase Taxes and Charges Template", C.PLANTILLA_COMPRA, iva_cred, {"category": "Total", "add_deduct_tax": "Add"}),
	)
	for doctype, title, account, extra in specs:
		name = frappe.db.get_value(doctype, {"title": title, "company": comp.name})
		doc = frappe.get_doc(doctype, name) if name else frappe.new_doc(doctype)
		doc.update({"title": title, "company": comp.name, "is_default": 1, "disabled": 0})
		doc.set(
			"taxes",
			[
				{
					"charge_type": "On Net Total",
					"account_head": account,
					"description": "IVA 13%",
					"rate": C.IVA_RATE_INCLUIDO,
					"included_in_print_rate": 1,
					**extra,
				}
			],
		)
		doc.save(ignore_permissions=True)
		out[doctype] = doc.name

		# desactivar las demás plantillas que usan las mismas cuentas de IVA
		child = "Sales Taxes and Charges" if doctype.startswith("Sales") else "Purchase Taxes and Charges"
		otras = frappe.get_all(
			child,
			filters={"parenttype": doctype, "account_head": account, "parent": ("!=", doc.name)},
			pluck="parent",
			distinct=True,
		)
		for otra in otras:
			if frappe.db.get_value(doctype, otra, "company") == comp.name:
				frappe.db.set_value(doctype, otra, {"disabled": 1, "is_default": 0})
		out[f"{doctype} desactivadas"] = otras

	# plantillas de impuesto por ítem con IVA al 13 % → tasa incluida equivalente
	rows = frappe.get_all(
		"Item Tax Template Detail",
		filters={"tax_type": ("in", [iva_deb, iva_cred]), "tax_rate": C.IVA_RATE},
		fields=["name", "parent"],
	)
	for r in rows:
		frappe.db.set_value("Item Tax Template Detail", r.name, "tax_rate", C.IVA_RATE_INCLUIDO)
	out["Item Tax Template corregidas"] = sorted({r.parent for r in rows})
	return out


def _cuenta_hermana(comp, nombre, referencia):
	"""Crea (si falta) una cuenta de pasivo junto a la cuenta de referencia."""
	existente = _account(comp.name, nombre)
	if existente:
		return existente
	ref = referencia and frappe.db.get_value("Account", referencia, ["parent_account", "root_type"], as_dict=True)
	if not ref:
		return None
	acc = frappe.get_doc(
		{
			"doctype": "Account",
			"account_name": nombre,
			"parent_account": ref.parent_account,
			"company": comp.name,
			"is_group": 0,
			"root_type": ref.root_type,
			"account_type": "Tax",
		}
	).insert(ignore_permissions=True)
	return acc.name


def _configurar_retenciones(comp):
	iue = _cuenta_hermana(comp, C.CUENTA_RET_IUE, _account(comp.name, "IUE por Pagar"))
	it = _cuenta_hermana(comp, C.CUENTA_RET_IT, comp.bo_cuenta_it_por_pagar)
	if not (iue and it):
		return {"error": "No se encontraron las cuentas IUE/IT por pagar para crear las de retenciones"}
	out = {"cuentas": [iue, it], "plantillas": []}
	for title, tasa_iue, tasa_it in C.RETENCIONES:
		name = frappe.db.get_value("Purchase Taxes and Charges Template", {"title": title, "company": comp.name})
		if name:
			out["plantillas"].append(name)
			continue
		doc = frappe.new_doc("Purchase Taxes and Charges Template")
		doc.update({"title": title, "company": comp.name, "disabled": 1, "is_default": 0})
		for account, rate, desc in ((iue, tasa_iue, "Retención IUE"), (it, tasa_it, "Retención IT")):
			doc.append(
				"taxes",
				{
					"charge_type": "On Net Total",
					"account_head": account,
					"rate": rate,
					"description": f"{desc} {rate:g}%",
					"category": "Total",
					"add_deduct_tax": "Deduct",
				},
			)
		doc.save(ignore_permissions=True)
		out["plantillas"].append(doc.name)
	return out


def _configurar_unidades(comp, unidades):
	parent = frappe.db.get_value("Cost Center", {"company": comp.name, "is_group": 1, "parent_cost_center": ("in", ("", None))})
	creados = []
	for unidad in unidades:
		if frappe.db.exists("Cost Center", {"company": comp.name, "cost_center_name": unidad}):
			continue
		cc = frappe.get_doc(
			{"doctype": "Cost Center", "cost_center_name": unidad, "parent_cost_center": parent, "company": comp.name, "is_group": 0}
		).insert(ignore_permissions=True)
		creados.append(cc.name)
	return {"padre": parent, "creados": creados}


def _configurar_items_gasto(company):
	if not frappe.db.exists("Item Group", C.ITEM_GROUP_GASTOS):
		frappe.get_doc(
			{"doctype": "Item Group", "item_group_name": C.ITEM_GROUP_GASTOS, "parent_item_group": "All Item Groups"}
		).insert(ignore_permissions=True)

	creados, sin_cuenta = [], []
	for code, nombre, account_name in C.ITEMS_GASTO:
		account = _account(company, account_name)
		if not account:
			sin_cuenta.append(account_name)
			continue
		if frappe.db.exists("Item", code):
			item = frappe.get_doc("Item", code)
		else:
			item = frappe.new_doc("Item")
			item.update(
				{
					"item_code": code,
					"item_name": nombre,
					"item_group": C.ITEM_GROUP_GASTOS,
					"stock_uom": "Nos" if frappe.db.exists("UOM", "Nos") else "Unit",
					"is_stock_item": 0,
					"is_sales_item": 0,
					"is_purchase_item": 1,
					"include_item_in_manufacturing": 0,
				}
			)
		row = next((d for d in item.get("item_defaults") or [] if d.company == company), None)
		if not row:
			row = item.append("item_defaults", {"company": company})
		row.expense_account = account
		item.save(ignore_permissions=True)
		creados.append(code)
	return {"items": creados, "cuentas_no_encontradas": sin_cuenta}


def _configurar_formatos():
	out = {}
	if frappe.db.exists("Print Format", "IRS 1099 Form"):
		frappe.db.set_value("Print Format", "IRS 1099 Form", "disabled", 1)
		out["IRS 1099 Form"] = "desactivado"
	if frappe.db.exists("Print Format", C.PRINT_FORMAT_FACTURA):
		make_property_setter("Sales Invoice", None, "default_print_format", C.PRINT_FORMAT_FACTURA, "Data", for_doctype=True)
		out["Sales Invoice"] = C.PRINT_FORMAT_FACTURA

	# formato numérico boliviano
	frappe.db.set_single_value("System Settings", "number_format", "#.###,##")
	frappe.db.set_value("Currency", "BOB", {"number_format": "#.###,##", "symbol": "Bs"})
	out["number_format"] = "#.###,##"
	return out
