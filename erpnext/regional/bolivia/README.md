# Localización Bolivia (Tilinka)

Código propio de Tilinka dentro del fork `Tilinka-Interactive/erpnext` (rama `bolivia`). Todo vive en
archivos nuevos bajo `erpnext/regional/`, salvo unas pocas líneas en `erpnext/hooks.py`, para que
sincronizar con el ERPNext oficial genere el mínimo de conflictos.

## Qué incluye (Fase 1)

| Pieza | Archivo |
|---|---|
| Campos fiscales en Empresa, Cliente, Ítem, Factura de venta y Factura de compra | `bolivia/setup.py` (`get_custom_fields`) |
| Configuración de la empresa: cuentas IVA/IT, plantillas IVA 13 % sobre el total, unidades de negocio, ítems de gasto, formato numérico, formato de factura | `bolivia/setup.py` (`configurar_empresa`) |
| Avisos de IVA mal calculado, bloqueo de compras sin factura con IVA, unidad de negocio obligatoria en cuentas de resultados | `bolivia/utils.py` (hooks `validate`) |
| Libro de Compras IVA y Libro de Ventas IVA (columnas RCV) | `report/libro_de_compras_iva`, `report/libro_de_ventas_iva` |
| Checklist de cierre de mes, asiento de IT en borrador repartido por unidad, bloqueo del mes | `report/cierre_mensual_bolivia`, `bolivia/cierre.py` |
| Formato de impresión «Factura Bolivia» (no fiscal) con monto en letras | `print_format/factura_bolivia` |
| Importador de gastos desde Excel/CSV (con factura → compra; sin factura → asiento), siempre en borrador | `bolivia/importar_gastos.py` |
| UFV diaria del BCB (DocType «UFV Valor», tarea diaria, descarga por rango) | `bolivia/ufv.py`, `doctype/ufv_valor` |
| Hoja anual de actualización de activos con UFV y depreciación | `report/actualizacion_activos_ufv` |
| Retenciones IUE + IT (plantillas desactivadas por defecto) y tipo de contrato en Empleado | `bolivia/setup.py` |
| API para el chatbot: registrar un gasto en borrador y leer el QR de la factura | `bolivia/importar_gastos.py` (`registrar`, `leer_qr_factura`) |
| Escenario de prueba end-to-end (deshace todo al final) | `bolivia/escenario_prueba.py` |

## Puesta en marcha en un sitio

```bash
bench --site <sitio> migrate        # crea los campos (after_migrate) y los reportes/formatos
bench --site <sitio> execute erpnext.regional.bolivia.setup.configurar_empresa --kwargs "{'company': 'Tilinka'}"
bench --site <sitio> execute erpnext.regional.bolivia.ufv.descargar --kwargs "{'desde': '2020-01-01'}"   # una vez
bench --site <sitio> execute erpnext.regional.bolivia.escenario_prueba.run --kwargs "{'company': 'Tilinka'}"
```

`configurar_empresa` es idempotente. Desactiva las plantillas de IVA anteriores que usan las mismas
cuentas y corrige las plantillas de impuesto por ítem al 13 % (las pasa a la tasa incluida 14,9425 %).

## Por qué 14,9425 %

En Bolivia el IVA es el 13 % del precio total. ERPNext calcula un impuesto incluido como
`precio × r / (100 + r)`; con r = 13 da 11,5 %. Con r = 13 / 87 × 100 = 14,9425 % da exactamente
el 13 % del total (Bs 1.000 → IVA 130, neto 870).

## Valores a validar con la contadora

Ver `constants.py` (marcados `VALIDAR`): tipos de documento, tipos de compra, unidades de negocio,
ítems de gasto y sus cuentas, y el formato exacto de exportación del RCV.
