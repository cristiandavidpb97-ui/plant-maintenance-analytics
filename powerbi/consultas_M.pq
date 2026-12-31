// Power Query (M) de cada tabla del modelo. Generado por `python -m pma powerbi`.
//
// 1. En Power BI Desktop: Inicio > Transformar datos > Administrar parámetros > Nuevo parámetro.
//    Nombre: CarpetaDatos   Tipo: Texto   Valor actual: la ruta de la carpeta exports\powerbi de tu copia del repositorio,
//    por ejemplo  C:\Users\cristian\plant-maintenance-analytics\exports\powerbi
// 2. Para cada tabla: Nuevo origen > Consulta en blanco > Editor avanzado, pega el bloque y cambia el nombre
//    de la consulta por el que aparece en el comentario (dim_date, fct_work_orders...).
//
// Los archivos usan coma como separador, punto decimal, fechas AAAA-MM-DD y codificación UTF-8 (65001).
// Por eso los tipos se asignan con la referencia cultural "en-US", sin importar el idioma de tu Windows.

// ===== dim_date  (1.035 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_date.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"date_day", type date},
            {"year_number", Int64.Type},
            {"quarter_number", Int64.Type},
            {"month_number", Int64.Type},
            {"month_name_es", type text},
            {"year_month", Int64.Type},
            {"month_start", type date},
            {"iso_week", Int64.Type},
            {"week_start", type date},
            {"day_of_week", Int64.Type},
            {"day_name_es", type text},
            {"is_sunday", type logical},
            {"is_holiday", type logical},
            {"holiday_name", type text},
            {"is_production_day", type logical}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_asset  (74 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_asset.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"asset_id", type text},
            {"asset_name", type text},
            {"class_id", type text},
            {"class_name_es", type text},
            {"class_name_en", type text},
            {"area_id", type text},
            {"area_name_es", type text},
            {"area_name_en", type text},
            {"line", type text},
            {"manufacturer", type text},
            {"model", type text},
            {"install_date", type date},
            {"retire_date", type date},
            {"is_active", type logical},
            {"criticality", type text},
            {"downtime_cost_per_hour", Currency.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_shift  (3 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_shift.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"shift_id", type text},
            {"shift_name_es", type text},
            {"shift_name_en", type text},
            {"start_time", type text},
            {"end_time", type text},
            {"sort_order", Int64.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_component  (31 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_component.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"component_id", type text},
            {"component_name_es", type text},
            {"component_name_en", type text},
            {"system_id", type text},
            {"system_name_es", type text},
            {"system_name_en", type text},
            {"specialty", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_failure_mode  (12 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_failure_mode.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"failure_mode_id", type text},
            {"failure_mode_name_es", type text},
            {"failure_mode_name_en", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_order_type  (6 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_order_type.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"order_type", type text},
            {"order_type_name_es", type text},
            {"order_type_name_en", type text},
            {"work_group", type text},
            {"is_corrective", type logical},
            {"is_planned", type logical},
            {"sort_order", Int64.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_technician  (19 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_technician.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"technician_id", type text},
            {"technician_name", type text},
            {"specialty", type text},
            {"crew", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_part  (91 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_part.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"part_code", type text},
            {"part_description", type text},
            {"part_family", type text},
            {"unit_cost_2024", Currency.Type},
            {"lead_time_days", Int64.Type},
            {"is_imported", type logical}
        },
        "en-US"
    )
in
    Tipos

// ===== dim_pm_plan  (4 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dim_pm_plan.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"plan_code", type text},
            {"plan_name_es", type text},
            {"plan_name_en", type text},
            {"interval_days", Int64.Type},
            {"tolerance_days", Int64.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== fct_work_orders  (17.750 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\fct_work_orders.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"order_number", type text},
            {"asset_id", type text},
            {"date_day", type date},
            {"shift_id", type text},
            {"order_type", type text},
            {"component_id", type text},
            {"failure_mode_id", type text},
            {"technician_id", type text},
            {"plan_code", type text},
            {"priority", Int64.Type},
            {"status", type text},
            {"machine_stopped", type logical},
            {"is_corrective", type logical},
            {"is_failure", type logical},
            {"created_at", type datetime},
            {"reported_at", type datetime},
            {"scheduled_date", type date},
            {"started_at", type datetime},
            {"finished_at", type datetime},
            {"response_hours", type number},
            {"repair_hours", type number},
            {"handson_hours", type number},
            {"wait_hours", type number},
            {"downtime_clock_hours", type number},
            {"unplanned_downtime_hours", type number},
            {"planned_downtime_hours", type number},
            {"n_technicians", Int64.Type},
            {"labour_hours", type number},
            {"labour_cost", Currency.Type},
            {"parts_cost", Currency.Type},
            {"external_cost", Currency.Type},
            {"maintenance_cost", Currency.Type},
            {"downtime_cost", Currency.Type},
            {"days_since_same_failure", type number},
            {"is_repeat_failure", type logical},
            {"component_source", type text},
            {"failure_mode_source", type text},
            {"finish_source", type text},
            {"asset_match", type text},
            {"is_type_reclassified", type logical},
            {"is_dates_swapped", type logical},
            {"is_finish_year_fixed", type logical},
            {"is_finish_imputed", type logical},
            {"description", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== fct_asset_shift  (147.913 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\fct_asset_shift.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"asset_id", type text},
            {"date_day", type date},
            {"shift_id", type text},
            {"scheduled_hours", type number},
            {"unplanned_down_hours", type number},
            {"planned_down_hours", type number},
            {"operating_hours", type number}
        },
        "en-US"
    )
in
    Tipos

// ===== fct_parts_usage  (11.235 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\fct_parts_usage.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"usage_id", type text},
            {"order_number", type text},
            {"order_match", type text},
            {"asset_id", type text},
            {"part_code", type text},
            {"date_day", type date},
            {"quantity", type number},
            {"unit_cost", Currency.Type},
            {"line_cost", Currency.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== fct_production_stops  (41.771 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\fct_production_stops.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"stop_id", type text},
            {"asset_id", type text},
            {"date_day", type date},
            {"shift_id", type text},
            {"started_at", type datetime},
            {"ended_at", type datetime},
            {"stop_hours", type number},
            {"cause_name", type text},
            {"cause_group", type text},
            {"is_maintenance_cause", type logical},
            {"matched_order_number", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== fct_pm_compliance  (8.722 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\fct_pm_compliance.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"order_number", type text},
            {"asset_id", type text},
            {"plan_code", type text},
            {"date_day", type date},
            {"executed_date", type date},
            {"days_late", Int64.Type},
            {"outcome", type text}
        },
        "en-US"
    )
in
    Tipos

// ===== kpi_backlog_week  (441 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\kpi_backlog_week.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"week_start", type date},
            {"work_group", type text},
            {"open_orders", Int64.Type},
            {"average_age_days", type number},
            {"open_orders_over_30_days", Int64.Type}
        },
        "en-US"
    )
in
    Tipos

// ===== dq_rule_results  (21 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dq_rule_results.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"rule_id", type text},
            {"source_name", type text},
            {"rule_name", type text},
            {"action_taken", type text},
            {"rows_checked", Int64.Type},
            {"rows_affected", Int64.Type},
            {"rows_fixed", Int64.Type},
            {"rows_unresolved", Int64.Type},
            {"share_affected", type number}
        },
        "en-US"
    )
in
    Tipos

// ===== dq_validation  (8 filas)
let
    Origen = Csv.Document(File.Contents(CarpetaDatos & "\dq_validation.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Encabezados = Table.PromoteHeaders(Origen, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(
        Encabezados,
        {
            {"metric_id", type text},
            {"sort_order", Int64.Type},
            {"metric_name", type text},
            {"unit", type text},
            {"naive_value", type number},
            {"clean_value", type number},
            {"true_value", type number},
            {"naive_error_pct", type number},
            {"clean_error_pct", type number}
        },
        "en-US"
    )
in
    Tipos
