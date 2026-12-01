"""Valores fiscales de Bolivia usados por la localización.

Los valores marcados "VALIDAR" deben confirmarse con la contadora antes de producción.
"""

# Nombres con los que puede venir el país en Company.country
COUNTRY_NAMES = ("Bolivia, Plurinational State of", "Bolivia")

# IVA: 13 % sobre el precio total (impuesto incluido en el precio).
IVA_RATE = 13.0
# ERPNext calcula el impuesto incluido como precio * r / (100 + r); para que salga
# el 13 % del total la tasa debe ser 13 / 87 * 100 = 14,9425… %
IVA_RATE_INCLUIDO = round(IVA_RATE / (100 - IVA_RATE) * 100, 9)

# IT: 3 % sobre ingresos brutos facturados (gasto de la empresa, no se cobra al cliente).
IT_RATE = 3.0

# Tolerancia para avisar diferencias de IVA (redondeos).
TOLERANCIA_IVA = 0.05

# Tipos de documento de identidad del SIN (catálogo "tipo documento identidad"). VALIDAR
TIPOS_DOCUMENTO = ["1 - CI", "2 - CEX", "3 - PAS", "4 - OD", "5 - NIT"]

# Tipos de compra del Registro de Compras (RCV). VALIDAR
TIPOS_COMPRA = [
	"1 - Mercado interno, actividades gravadas",
	"2 - Mercado interno, actividades no gravadas",
	"3 - Sujetas a proporcionalidad",
	"4 - Destinadas a exportaciones",
	"5 - Interno y exportaciones",
]

ESTADOS_VENTA = ["V - Válida", "A - Anulada", "E - Extraviada", "N - No utilizada", "C - Emitida en contingencia"]

# Unidades de negocio sugeridas (centros de costo). VALIDAR con la contadora
UNIDADES_NEGOCIO = ["BOGS", "Domus", "Ovum", "Onustrack", "PoseBooth", "ERP", "Administración"]

# Ítems de gasto sugeridos → nombre de la cuenta (account_name) a la que van. VALIDAR
ITEMS_GASTO = [
	("GASTO-SERV-TERCEROS", "Servicios por terceros", "Servicios por Terceros"),
	("GASTO-MATERIALES", "Materiales, adaptadores y cables", "Materiales y Suministros - Adaptador, Memoria y Cables"),
	("GASTO-TRANSPORTE", "Transporte y movilización", "Transporte y Movilización"),
	("GASTO-MANTENIMIENTO", "Mantenimiento y reparaciones", "Mantenimiento y Reparaciones"),
	("GASTO-SUSCRIPCIONES", "Suscripciones y licencias", "Suscripciones y Licencias"),
	("GASTO-TELECOM", "Telecomunicaciones (internet, telefonía)", "Servicios de Telecomunicaciones"),
	("GASTO-EVENTOS", "Material de eventos y premios", "Material de Eventos y Premios"),
	("GASTO-CAPACITACION", "Capacitación y formación", "Gastos de Capacitación y Formación"),
]
ITEM_GROUP_GASTOS = "Gastos"

# Patrones (account_name) para encontrar las cuentas de impuestos en el plan de cuentas.
CUENTA_IVA_DEBITO = "Débito Fiscal IVA"
CUENTA_IVA_CREDITO = "Crédito Fiscal IVA"
CUENTA_IT_GASTO = "IT - Impuesto a las Transacciones"
CUENTA_IT_POR_PAGAR = "IT por Pagar"

PLANTILLA_VENTA = "IVA Ventas 13%"
PLANTILLA_COMPRA = "IVA Compras 13% (crédito fiscal)"
PRINT_FORMAT_FACTURA = "Factura Bolivia"

# Retenciones a compras SIN factura (IUE + IT). Se crean DESACTIVADAS: activarlas solo cuando se usen.
# Si la empresa asume el impuesto (grossing-up), el importe bruto = neto pagado / (1 - tasa total).
CUENTA_RET_IUE = "Retenciones IUE por Pagar"
CUENTA_RET_IT = "Retenciones IT por Pagar"
RETENCIONES = [
	# (título plantilla, tasa IUE, tasa IT)  VALIDAR
	("Retención servicios (IUE 12,5% + IT 3%)", 12.5, 3.0),
	("Retención bienes (IUE 5% + IT 3%)", 5.0, 3.0),
]

# Tipo de contrato del personal (para no mezclar planilla con servicios sin beneficios). VALIDAR
TIPOS_CONTRATO = [
	"Dependiente con beneficios de ley (planilla)",
	"Servicios / consultoría sin beneficios de ley",
]
GRUPO_PROVEEDOR_SERVICIOS = "Servicios personales (sin beneficios)"
