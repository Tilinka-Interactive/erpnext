// Cierre Mensual Bolivia: checklist + acciones (asiento de IT en borrador, bloquear mes)
const hoy = frappe.datetime.str_to_obj(frappe.datetime.get_today());
const mes_anterior = new Date(hoy.getFullYear(), hoy.getMonth() - 1, 1);

frappe.query_reports["Cierre Mensual Bolivia"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
		},
		{ fieldname: "year", label: __("Año"), fieldtype: "Int", reqd: 1, default: mes_anterior.getFullYear() },
		{
			fieldname: "month",
			label: __("Mes"),
			fieldtype: "Select",
			reqd: 1,
			options: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"].join("\n"),
			default: String(mes_anterior.getMonth() + 1),
		},
	],
	onload(report) {
		const args = () => ({
			company: report.get_filter_value("company"),
			year: report.get_filter_value("year"),
			month: report.get_filter_value("month"),
		});
		report.page.add_inner_button(__("Crear asiento de IT (borrador)"), () => {
			frappe.call({
				method: "erpnext.regional.bolivia.cierre.crear_asiento_it",
				args: args(),
				callback: (r) => {
					if (r.message) {
						frappe.show_alert({ message: __("Asiento {0} creado en borrador", [r.message]), indicator: "green" });
						report.refresh();
					}
				},
			});
		});
		report.page.add_inner_button(__("Bloquear mes"), () => {
			frappe.confirm(__("Nadie podrá registrar documentos con fecha de este mes. ¿Continuar?"), () => {
				frappe.call({
					method: "erpnext.regional.bolivia.cierre.cerrar_mes",
					args: args(),
					callback: (r) => {
						frappe.show_alert({ message: __("Mes bloqueado: {0}", [r.message]), indicator: "green" });
						report.refresh();
					},
				});
			});
		});
	},
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "estado" && data) {
			const color = { OK: "green", Pendiente: "red", Revisar: "orange" }[data.estado] || "gray";
			value = `<span class="indicator-pill ${color}">${data.estado}</span>`;
		}
		return value;
	},
};
