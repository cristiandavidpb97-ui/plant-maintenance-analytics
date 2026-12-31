"""Reference and mapping tables (dbt seeds) written from the same configuration as the simulator.

In a real plant the analyst gets the reference tables from the CMMS administrator and builds the
mapping tables by profiling the values that do not match. Here they come from the configuration.
"""

from __future__ import annotations

import pandas as pd

from . import catalog as cat
from .dirty import PLAN_LABELS_2024, STATUS_LABELS, TYPE_LABELS, normalize

SYSTEMS = {
    "HID": ("Hidráulico", "Hydraulic"), "MEC": ("Mecánico", "Mechanical"), "ELE": ("Eléctrico", "Electrical"),
    "CTL": ("Control e instrumentación", "Control and instrumentation"), "NEU": ("Neumático", "Pneumatic"),
    "TER": ("Térmico y fluidos", "Thermal and fluids"),
}
ORDER_TYPES = [   # code, es, en, group, is_corrective, is_planned, sort
    ("CORRECTIVO_EMERGENCIA", "Correctivo de emergencia", "Emergency corrective", "REACTIVO", True, False, 1),
    ("CORRECTIVO", "Correctivo", "Corrective", "REACTIVO", True, False, 2),
    ("CORRECTIVO_PROGRAMADO", "Correctivo programado", "Planned corrective", "PROACTIVO", True, True, 3),
    ("PREVENTIVO", "Preventivo", "Preventive", "PROACTIVO", False, True, 4),
    ("PREDICTIVO", "Predictivo", "Predictive", "PROACTIVO", False, True, 5),
    ("MEJORA", "Mejora", "Improvement", "MEJORA", False, True, 6),
]
PM_PLANS = [("INSP", "Inspección quincenal", "Fortnightly inspection", 14), ("MENS", "Preventivo mensual", "Monthly PM", 28),
            ("TRIM", "Preventivo trimestral", "Quarterly PM", 91), ("ANUAL", "Mayor anual", "Annual overhaul", 365)]
STOP_CAUSES = [   # cause, group, is_maintenance
    ("Falla mecánica", "MANTENIMIENTO", True), ("Falla eléctrica", "MANTENIMIENTO", True),
    ("Falla de instrumentación", "MANTENIMIENTO", True), ("Mantenimiento programado", "MANTENIMIENTO", True),
    ("Cambio de referencia", "OPERACION", False), ("Falta de material", "OPERACION", False),
    ("Ajuste de calidad", "OPERACION", False), ("Sin programa", "OPERACION", False), ("Otros", "OTROS", False),
]
DQ_RULES = [   # id, table, name, what is done
    ("R01", "Órdenes de trabajo", "Filas que no son órdenes", "Se descarta el pie de página del reporte ('Total registros')."),
    ("R02", "Órdenes de trabajo", "Órdenes duplicadas", "Se conserva una fila por orden: la cerrada y con fecha de fin tiene prioridad."),
    ("R03", "Órdenes de trabajo", "Código de equipo con otro formato", "Se normaliza a XX-00 (mayúsculas, guion y dos dígitos)."),
    ("R04", "Órdenes de trabajo", "Equipo escrito por nombre", "Se resuelve con la tabla de alias de equipos."),
    ("R05", "Órdenes de trabajo", "Equipo no identificable", "La orden se conserva con equipo DESCONOCIDO: suma en costos, no en indicadores por equipo."),
    ("R06", "Órdenes de trabajo", "Fechas de inicio y fin invertidas", "Se intercambian."),
    ("R07", "Órdenes de trabajo", "Fecha de fin con el año equivocado", "Se resta un año cuando la duración supera 300 días y al corregir sigue siendo válida."),
    ("R08", "Órdenes de trabajo", "Orden cerrada sin fecha de fin", "Se imputa con el fin del paro de producción asociado o con inicio + horas hombre / técnicos."),
    ("R09", "Órdenes de trabajo", "Correctivo sin componente", "Se infiere por palabras clave de la descripción; si no hay coincidencia queda SIN_CLASIFICAR."),
    ("R10", "Órdenes de trabajo", "Correctivo sin modo de falla", "Se infiere por palabras clave de la descripción; si no hay coincidencia queda SIN_CLASIFICAR."),
    ("R11", "Órdenes de trabajo", "Emergencia registrada como preventivo", "Se reclasifica: un preventivo sin plan y con fecha de reporte es un correctivo."),
    ("R12", "Órdenes de trabajo", "Nombre de técnico con variantes", "Se resuelve con la tabla de alias de técnicos."),
    ("R13", "Órdenes de trabajo", "Horas hombre en otro formato", "Se convierten a horas decimales ('2h30', '150 min', '2:30')."),
    ("R14", "Consumo de repuestos", "Líneas de repuestos duplicadas", "Se elimina la copia exacta (misma orden, repuesto, fecha y cantidad)."),
    ("R15", "Consumo de repuestos", "Devoluciones al almacén", "Se netean contra la salida de la misma orden y repuesto."),
    ("R16", "Consumo de repuestos", "Número de orden mal escrito", "Se normaliza (mayúsculas, guiones y seis dígitos)."),
    ("R17", "Consumo de repuestos", "Salida sin orden o con orden inexistente", "El costo se conserva como 'sin orden': suma en el total de la planta, no en un equipo."),
    ("R18", "Paros de producción", "Paros duplicados", "Se elimina la copia exacta."),
    ("R19", "Paros de producción", "Paro de mantenimiento sin orden de trabajo", "Se reporta en la conciliación entre producción y mantenimiento."),
    ("R20", "Equipos", "Equipos duplicados o sin criticidad", "Se conserva la primera fila de cada código; la criticidad vacía queda como ND."),
    ("R21", "Órdenes de trabajo", "Orden con paro de máquina sin registro en producción", "Se reporta en la conciliación entre producción y mantenimiento."),
]


def write_reference(cfg: dict, seeds_dir) -> None:
    seeds_dir.mkdir(parents=True, exist_ok=True)

    def save(name: str, rows: list[dict]):
        pd.DataFrame(rows).to_csv(seeds_dir / f"{name}.csv", index=False, lineterminator="\n")

    save("ref_areas", [{"area_id": k, "area_name_es": v["name_es"], "area_name_en": v["name_en"]} for k, v in cfg["areas"].items()])
    save("ref_asset_classes", [{"class_id": k, "class_name_es": v["name_es"], "class_name_en": v["name_en"], "area_id": v["area"]}
                               for k, v in cfg["asset_classes"].items()])
    save("ref_components", [{"component_id": k, "component_name_es": v["name_es"], "component_name_en": v["name_en"],
                             "system_id": v["category"], "system_name_es": SYSTEMS[v["category"]][0],
                             "system_name_en": SYSTEMS[v["category"]][1], "specialty": v["specialty"]}
                            for k, v in cfg["components"].items()])
    save("ref_failure_modes", [{"failure_mode_id": k, "failure_mode_name_es": v[0], "failure_mode_name_en": v[1]}
                               for k, v in cat.FAILURE_MODES.items()])
    save("ref_order_types", [{"order_type": a, "order_type_name_es": b, "order_type_name_en": c, "work_group": d,
                              "is_corrective": e, "is_planned": f, "sort_order": g} for a, b, c, d, e, f, g in ORDER_TYPES])
    tol = cfg["pm_compliance"]["tolerance_days"]
    save("ref_pm_plans", [{"plan_code": a, "plan_name_es": b, "plan_name_en": c, "interval_days": d, "tolerance_days": tol[a]}
                          for a, b, c, d in PM_PLANS])
    save("ref_shifts", [{"shift_id": k, "shift_name_es": v["label_es"], "shift_name_en": v["label_en"],
                         "start_time": v["start"], "end_time": v["end"], "sort_order": i + 1}
                        for i, (k, v) in enumerate(cfg["shifts"].items())])
    save("ref_dq_rules", [{"rule_id": a, "source_name": b, "rule_name": c, "action_taken": d} for a, b, c, d in DQ_RULES])

    labels = {}
    for year_labels in TYPE_LABELS.values():
        for code, label in year_labels.items():
            labels[normalize(label)] = code
    save("map_order_type_label", [{"label": k, "order_type": v} for k, v in sorted(labels.items())])
    labels = {}
    for year_labels in STATUS_LABELS.values():
        for code, label in year_labels.items():
            labels[normalize(label)] = code
    save("map_status_label", [{"label": k, "status": v} for k, v in sorted(labels.items())])
    labels = {normalize(v): k for k, v in PLAN_LABELS_2024.items()}
    labels.update({k: k for k in PLAN_LABELS_2024})
    save("map_plan_label", [{"label": k, "plan_code": v} for k, v in sorted(labels.items())])
    labels = {normalize(v["name_es"]): k for k, v in cfg["components"].items()}
    labels.update({k: k for k in cfg["components"]})
    save("map_component_label", [{"label": k, "component_id": v} for k, v in sorted(labels.items())])
    labels = {normalize(v[0]): k for k, v in cat.FAILURE_MODES.items()}
    labels.update({k: k for k in cat.FAILURE_MODES})
    save("map_failure_mode_label", [{"label": k, "failure_mode_id": v} for k, v in sorted(labels.items())])
    save("map_stop_cause", [{"label": normalize(a), "cause_name": a, "cause_group": b, "is_maintenance": c} for a, b, c in STOP_CAUSES])
