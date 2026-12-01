// Actualización de activos fijos con UFV y depreciación anual (cierre de gestión, Bolivia)
frappe.query_reports["Actualizacion de Activos UFV"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			reqd: 1,
			default: frappe.defaults.get_user_default("Company"),
		},
		{
			fieldname: "fecha_cierre",
			label: __("Fecha de cierre de gestión"),
			fieldtype: "Date",
			reqd: 1,
			default: frappe.datetime.year_end(),
		},
		{ fieldname: "asset_category", label: __("Asset Category"), fieldtype: "Link", options: "Asset Category" },
		{ fieldname: "incluir_borradores", label: __("Incluir activos en borrador"), fieldtype: "Check", default: 1 },
	],
	onload(report) {
		report.page.add_inner_button(__("Actualizar UFV desde el BCB"), () => {
			frappe.prompt(
				{ fieldname: "desde", label: __("Desde"), fieldtype: "Date", reqd: 1, default: frappe.datetime.year_start() },
				(v) =>
					frappe.call({
						method: "erpnext.regional.bolivia.ufv.descargar",
						args: { desde: v.desde },
						freeze: true,
						callback: (r) => {
							frappe.show_alert({ message: __("UFV: {0} valores leídos", [r.message.leidos]), indicator: "green" });
							report.refresh();
						},
					}),
				__("Descargar UFV")
			);
		});
	},
};
