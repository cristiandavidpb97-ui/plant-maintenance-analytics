"""Degrades the true history into raw files that look like real CMMS, ERP and production exports.

Three yearly work-order files with different layouts (the CMMS was upgraded in 2025), a spare-parts
issue list from the warehouse and the stop log kept by production. Every kind of error injected here
is listed in `config/plant.yaml` (section `dirty`) and documented in docs/CALIDAD_DE_DATOS.md.
"""

from __future__ import annotations

import csv
import unicodedata
from datetime import timedelta

import numpy as np
import pandas as pd

from . import catalog as cat

TYPE_LABELS = {
    2024: {"CORRECTIVO_EMERGENCIA": "Correctivo de emergencia", "CORRECTIVO": "Correctivo",
           "CORRECTIVO_PROGRAMADO": "Correctivo programado", "PREVENTIVO": "Preventivo", "PREDICTIVO": "Predictivo",
           "MEJORA": "Mejora"},
    2025: {"CORRECTIVO_EMERGENCIA": "CM-E", "CORRECTIVO": "CM", "CORRECTIVO_PROGRAMADO": "CM-P", "PREVENTIVO": "PM",
           "PREDICTIVO": "PdM", "MEJORA": "MEJ"},
}
TYPE_LABELS[2026] = TYPE_LABELS[2025]
STATUS_LABELS = {
    2024: {"CERRADA": "Cerrada", "ABIERTA": "Abierta", "EN_ESPERA_REPUESTO": "En espera de repuesto", "CANCELADA": "Cancelada"},
    2025: {"CERRADA": "CERRADA", "ABIERTA": "ABIERTA", "EN_ESPERA_REPUESTO": "ESPERA REPUESTO", "CANCELADA": "CANCELADA"},
    2026: {"CERRADA": "Cerrada", "ABIERTA": "Abierta", "EN_ESPERA_REPUESTO": "Espera repuesto", "CANCELADA": "Cancelada"},
}
PLAN_LABELS_2024 = {"INSP": "Inspección quincenal", "MENS": "Preventivo mensual", "TRIM": "Preventivo trimestral",
                    "ANUAL": "Mayor anual", "RUTA": "Ruta predictiva"}
PRIORITY_2024 = {1: "1 - Emergencia", 2: "2 - Alta", 3: "3 - Media", 4: "4 - Baja"}
SHIFT_LABEL = {"T1": "Mañana", "T2": "Tarde", "T3": "Noche"}
STOP_CAUSES_MAINT = ["Falla mecánica", "Falla eléctrica", "Falla de instrumentación"]

HEADERS = {
    2024: ["N° Orden", "Equipo", "Tipo de mantenimiento", "Plan", "Prioridad", "Fecha creación", "Fecha de reporte",
           "Fecha programada", "Fecha inicio", "Fecha fin", "Estado", "Paró máquina", "Componente", "Causa de falla",
           "Descripción del trabajo", "Técnico responsable", "No. técnicos", "Horas hombre", "Costo mano de obra",
           "Costo servicios externos"],
    2025: ["orden", "activo", "tipo", "plan", "prioridad", "creada", "reportada", "programada", "inicio", "fin", "estado",
           "paro_maquina", "componente", "modo_falla", "descripcion", "tecnico", "num_tecnicos", "horas_hombre", "costo_mo",
           "costo_externo"],
}
HEADERS[2026] = HEADERS[2025] + ["turno"]


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize(text: str) -> str:
    """Same normalisation the SQL uses: upper case, no accents, single spaces, no dots."""
    t = strip_accents(str(text)).upper().replace(".", " ").replace(",", " ").replace(":", " ")
    return " ".join(t.split())


def money_co(x: float) -> str:
    return "$ " + f"{int(round(x)):,}".replace(",", ".")


def dec_co(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def is_blank(v) -> bool:
    return v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT


class Dirtier:
    def __init__(self, cfg: dict, tables: dict[str, pd.DataFrame]):
        self.cfg = cfg
        self.d = cfg["dirty"]
        self.t = tables
        self.rng = np.random.default_rng(cfg["seed"] + 5)
        self.assets = tables["assets"].set_index("asset_id")
        self.tech = tables["technicians"].set_index("technician_id")
        self.comp_name = dict(zip(tables["components"]["component_id"], tables["components"]["component_name_es"], strict=True))
        self.log: list[dict] = []           # what was injected, for the tests
        self.last_day = pd.Timestamp(cfg["period"]["end"])      # nothing in an export can be dated after the export
        self.asset_alias: dict[str, str] = {}
        self.tech_alias: dict[str, str] = {}
        self._build_alias_tables()

    # ------------------------------------------------------------------ alias dictionaries (become dbt seeds)
    def _name_style(self, asset_id: str) -> str:
        a = self.assets.loc[asset_id]
        return f"{strip_accents(a['class_name_es']).upper()} {asset_id.split('-')[1]}"

    def _build_alias_tables(self):
        for asset_id in self.assets.index:
            self.asset_alias[normalize(self._name_style(asset_id))] = asset_id
        surnames = [n.split()[-1] for n in self.tech["name"]]
        for tid, row in self.tech.iterrows():
            first, last = row["name"].split()
            variants = [row["name"], f"{last} {first}"]
            if surnames.count(last) == 1 or sum(1 for n in self.tech["name"] if n.split()[-1] == last and n[0] == first[0]) == 1:
                variants.append(f"{first[0]}. {last}")
            for v in variants:
                self.tech_alias[normalize(v)] = tid

    def _tech_variant(self, tid) -> str:
        if is_blank(tid):
            return ""
        name = self.tech.loc[tid, "name"]
        if self.rng.random() >= self.d["technician_name_variant"]:
            return name
        first, last = name.split()
        options = [f"{strip_accents(last).upper()} {strip_accents(first).upper()}", strip_accents(name)]
        if normalize(f"{first[0]}. {last}") in self.tech_alias:
            options.append(f"{first[0]}. {last}")
        return str(self.rng.choice(options))

    def _asset_variant(self, asset_id: str, what: str) -> str:
        u = self.rng.random()
        if u < self.d["asset_code_unknown"]:
            self.log.append({"what": what, "issue": "asset_unknown"})
            return str(self.rng.choice(["", "N/A", "VARIOS", f"{asset_id[:2]}-99", "XX-00"]))
        if u < self.d["asset_code_unknown"] + self.d["asset_code_variant"]:
            self.log.append({"what": what, "issue": "asset_variant"})
            cls, num = asset_id.split("-")
            return str(self.rng.choice([f"{cls}{num}", asset_id.lower(), f"{cls} {num}", f"{cls}-{int(num)}",
                                        f"  {asset_id} ", self._name_style(asset_id)]))
        return asset_id

    def _other_component_text(self, asset_id: str, component: str) -> str:
        """The technician describes what he saw (another component of the machine), not what was coded."""
        rng = self.rng
        others = [c for c in self.cfg["asset_classes"][asset_id.split("-")[0]]["components"] if c != component]
        other = str(rng.choice(others))
        modes = cat.MODES_BY_CATEGORY[self.cfg["components"][other]["category"]]
        mode = str(rng.choice(list(modes), p=np.array(list(modes.values())) / sum(modes.values())))
        _, _, symptoms, actions = cat.FAILURE_MODES[mode]
        return f"{rng.choice(symptoms)} {rng.choice(cat.COMPONENT_ALIASES[other])}, {rng.choice(actions)}"

    def _typo(self, text: str) -> str:
        words = text.split(" ")
        idx = [i for i, w in enumerate(words) if len(w) >= 6]
        if not idx:
            return text
        i = int(self.rng.choice(idx))
        k = int(self.rng.integers(1, len(words[i]) - 1))
        words[i] = words[i][:k] + words[i][k + 1:]
        return " ".join(words)

    # ------------------------------------------------------------------ work orders
    def _fmt_dt(self, ts, year: int) -> str:
        if is_blank(ts):
            return ""
        ts = pd.Timestamp(ts)
        return ts.strftime("%d/%m/%Y %H:%M") if year == 2024 else ts.strftime("%Y-%m-%d %H:%M:%S")

    def _fmt_date(self, d, year: int) -> str:
        if is_blank(d):
            return ""
        d = pd.Timestamp(d)
        return d.strftime("%d/%m/%Y") if year == 2024 else d.strftime("%Y-%m-%d")

    def _fmt_hours(self, h: float, year: int) -> str:
        if h is None or h == 0:
            return "" if self.rng.random() < 0.5 else "0"
        if self.rng.random() < self.d["labour_hours_odd_format"]:
            self.log.append({"what": "work_orders", "issue": "labour_hours_odd_format"})
            total_min = int(round(h * 60))
            style = int(self.rng.integers(3))
            if style == 0:
                return f"{total_min // 60}h{total_min % 60:02d}"
            if style == 1:
                return f"{total_min} min"
            return f"{total_min // 60}:{total_min % 60:02d}"
        return dec_co(h) if year == 2024 else f"{h:.2f}"

    def work_order_rows(self) -> dict[int, list[list[str]]]:
        rng, d = self.rng, self.d
        out: dict[int, list[list[str]]] = {2024: [], 2025: [], 2026: []}
        for o in self.t["work_orders"].to_dict("records"):
            year = pd.Timestamp(o["created_at"]).year
            otype = o["order_type"]
            corrective = otype.startswith("CORRECTIVO")
            type_label = TYPE_LABELS[year][otype]
            plan = o["plan_code"] if not is_blank(o["plan_code"]) else ""
            if otype == "CORRECTIVO_EMERGENCIA" and rng.random() < d["emergency_logged_as_preventive"]:
                type_label = TYPE_LABELS[year]["PREVENTIVO"]
                self.log.append({"what": "work_orders", "issue": "emergency_logged_as_preventive", "order_number": o["order_number"]})
            if year == 2024 and plan:
                plan = PLAN_LABELS_2024[plan]
            start, finish = o["started_at"], o["finished_at"]
            closed_with_dates = o["status"] == "CERRADA" and not is_blank(start) and not is_blank(finish)
            if closed_with_dates:
                u = rng.random()
                if u < d["swapped_dates"]:
                    start, finish = finish, start
                    self.log.append({"what": "work_orders", "issue": "swapped_dates", "order_number": o["order_number"]})
                elif u < d["swapped_dates"] + d["wrong_year_finish"]:
                    finish = pd.Timestamp(finish) + pd.DateOffset(years=1)
                    self.log.append({"what": "work_orders", "issue": "wrong_year_finish", "order_number": o["order_number"]})
                elif u < d["swapped_dates"] + d["wrong_year_finish"] + d["missing_finish_closed"]:
                    finish = None
                    self.log.append({"what": "work_orders", "issue": "missing_finish_closed", "order_number": o["order_number"]})
            comp, mode = o["component_id"], o["failure_mode_id"]
            comp_txt = mode_txt = ""
            if corrective and not is_blank(comp):
                if rng.random() < d["blank_component"]:
                    self.log.append({"what": "work_orders", "issue": "blank_component", "order_number": o["order_number"]})
                elif year == 2024:
                    comp_txt, mode_txt = self.comp_name[comp], cat.FAILURE_MODES[mode][0]
                else:
                    comp_txt, mode_txt = comp, mode
            desc = o["description"] or ""
            if corrective and not is_blank(comp) and rng.random() < d["description_other_component"]:
                desc = self._other_component_text(o["asset_id"], comp)
                self.log.append({"what": "work_orders", "issue": "description_other_component", "order_number": o["order_number"]})
            if corrective:
                if rng.random() < d["generic_description"]:
                    desc = str(rng.choice(cat.GENERIC_DESCRIPTIONS))
                    self.log.append({"what": "work_orders", "issue": "generic_description", "order_number": o["order_number"]})
                elif rng.random() < d["typo_in_description"]:
                    desc = self._typo(desc)
            style = rng.random()
            if style < 0.40:
                desc = strip_accents(desc)
            if style > 0.85:
                desc = desc.upper()
            stopped = bool(o["machine_stopped"])
            if year == 2024:
                row = [o["order_number"], self._asset_variant(o["asset_id"], "work_orders"), type_label, plan,
                       PRIORITY_2024.get(o["priority"], ""), self._fmt_dt(o["created_at"], year), self._fmt_dt(o["reported_at"], year),
                       self._fmt_date(o["scheduled_date"], year), self._fmt_dt(start, year), self._fmt_dt(finish, year),
                       STATUS_LABELS[year][o["status"]], "SI" if stopped else "NO", comp_txt, mode_txt, desc,
                       self._tech_variant(o["technician_id"]), str(o["n_technicians"] or ""), self._fmt_hours(o["labour_hours"], year),
                       money_co(o["labour_cost"]) if o["labour_cost"] else "", money_co(o["external_cost"]) if o["external_cost"] else ""]
            else:
                flag = ("1" if stopped else "0") if year == 2025 else ("true" if stopped else "false")
                row = [o["order_number"], self._asset_variant(o["asset_id"], "work_orders"), type_label, plan, str(o["priority"]),
                       self._fmt_dt(o["created_at"], year), self._fmt_dt(o["reported_at"], year), self._fmt_date(o["scheduled_date"], year),
                       self._fmt_dt(start, year), self._fmt_dt(finish, year), STATUS_LABELS[year][o["status"]], flag, comp_txt, mode_txt,
                       desc, self._tech_variant(o["technician_id"]), str(o["n_technicians"] or ""), self._fmt_hours(o["labour_hours"], year),
                       f"{o['labour_cost']:.0f}" if o["labour_cost"] else "", f"{o['external_cost']:.0f}" if o["external_cost"] else ""]
                if year == 2026:
                    row.append(SHIFT_LABEL.get(o["shift"], "") if not is_blank(o["shift"]) else "")
            out[year].append(row)
            u = rng.random()
            if u < d["duplicate_rows"]:
                dup = list(row)
                if u < d["duplicate_rows"] / 3 and o["status"] == "CERRADA":      # an older snapshot of the same order
                    dup[9] = ""
                    dup[10] = STATUS_LABELS[year]["ABIERTA"]
                    self.log.append({"what": "work_orders", "issue": "duplicate_stale", "order_number": o["order_number"]})
                else:
                    self.log.append({"what": "work_orders", "issue": "duplicate_exact", "order_number": o["order_number"]})
                out[year].append(dup)
        return out

    # ------------------------------------------------------------------ spare parts
    def parts_rows(self) -> list[list[str]]:
        rng, d = self.rng, self.d
        rows = []
        for u_ in self.t["parts_usage"].sort_values("issued_at").to_dict("records"):
            number = u_["order_number"]
            r = rng.random()
            if r < d["parts_without_order"]:
                number = ""
                self.log.append({"what": "parts", "issue": "without_order"})
            elif r < d["parts_without_order"] + d["parts_order_typo"]:
                y, seq = number.split("-")[1], number.split("-")[2]
                style = int(rng.integers(4))
                if style == 0:
                    number = number.lower()
                elif style == 1:
                    number = f"OT-{y}-{int(seq)}"
                elif style == 2:
                    number = f"OT {y} {seq}"
                else:
                    number = f"OT-{y}-9{seq[1:]}"                      # wrong digit: cannot be repaired
                self.log.append({"what": "parts", "issue": "order_typo_unfixable" if style == 3 else "order_typo_fixable"})
            code = u_["part_code"] if rng.random() > 0.03 else u_["part_code"].lower().replace("-", " ")
            qty = int(u_["quantity"])
            cost = money_co(u_["unit_cost"]) if rng.random() < 0.30 else f"{u_['unit_cost']:.0f}"
            day = pd.Timestamp(u_["issued_at"]).strftime("%Y-%m-%d")
            base = [day, number, code, cat.PARTS[u_["part_code"]][0], dec_co(qty, 1) if rng.random() < 0.2 else str(qty), cost, "BOD-MTTO"]
            r2 = rng.random()
            if r2 < d["parts_return_line"]:                              # one unit too many is issued and returned next day
                over = list(base)
                over[4] = str(qty + 1)
                back = list(base)
                back[0] = min(pd.Timestamp(u_["issued_at"]) + timedelta(days=1), self.last_day).strftime("%Y-%m-%d")
                back[4] = "-1"
                rows.extend([over, back])
                self.log.append({"what": "parts", "issue": "return_line"})
            elif r2 < d["parts_return_line"] + d["parts_duplicate_line"]:
                rows.extend([base, list(base)])
                self.log.append({"what": "parts", "issue": "duplicate_line"})
            else:
                rows.append(base)
        return rows

    # ------------------------------------------------------------------ production stops
    def stop_rows(self) -> list[list[str]]:
        rng, d = self.rng, self.d

        def r5(ts):
            ts = pd.Timestamp(ts)
            return ts.round("5min").strftime("%d/%m/%Y %H:%M")

        rows = []
        n = 0
        for s in self.t["production_stops"].to_dict("records"):
            cause = s["cause"]
            start, end = pd.Timestamp(s["start"]), pd.Timestamp(s["end"])
            if s["cause_group"] == "MANTENIMIENTO":
                if rng.random() < d["stops_missing"]:
                    self.log.append({"what": "stops", "issue": "missing", "order_number": s["order_number"]})
                    continue
                if cause in STOP_CAUSES_MAINT:
                    start = start - timedelta(minutes=float(rng.uniform(0, 8)))
                    u = rng.random()
                    if u < d["stops_miscoded"]:
                        cause = "Otros"
                        self.log.append({"what": "stops", "issue": "miscoded"})
                    elif u < d["stops_miscoded"] + 0.10:
                        cause = str(rng.choice([c for c in STOP_CAUSES_MAINT if c != cause]))
            if end.round("5min") <= start.round("5min"):
                end = start + timedelta(minutes=5)
            n += 1
            asset = s["asset_id"] if rng.random() > 0.02 else s["asset_id"].replace("-", "")
            row = [f"{n:07d}", asset, r5(start), r5(end), cause, SHIFT_LABEL[s["shift"]]]
            rows.append(row)
            if rng.random() < d["stops_duplicate"]:
                rows.append(list(row))
                self.log.append({"what": "stops", "issue": "duplicate"})
        return rows

    # ------------------------------------------------------------------ master data
    def assets_frame(self) -> pd.DataFrame:
        rng = self.rng
        a = self.t["assets"].copy()
        df = pd.DataFrame({
            "Código": a["asset_id"], "Nombre del equipo": a["asset_name"], "Clase": a["class_name_es"],
            "Área": a["area_id"].map({k: v["name_es"] for k, v in self.cfg["areas"].items()}), "Línea": a["line"],
            "Fabricante": a["manufacturer"], "Modelo": a["model"],
            "Fecha de instalación": [pd.Timestamp(x).strftime("%d/%m/%Y") for x in a["install_date"]],
            "Fecha de baja": ["" if is_blank(x) else pd.Timestamp(x).strftime("%d/%m/%Y") for x in a["retire_date"]],
            "Criticidad": a["criticality"], "Estado": ["Baja" if not is_blank(x) else "Activo" for x in a["retire_date"]],
            "Costo hora de paro": [money_co(x) for x in a["downtime_cost_per_hour"]],
        })
        blank = rng.choice(len(df), size=3, replace=False)
        df.loc[blank, "Criticidad"] = ""
        for i in blank:
            self.log.append({"what": "assets", "issue": "blank_criticality", "asset_id": df.loc[i, "Código"]})
        dups = df.iloc[rng.choice(len(df), size=3, replace=False)].copy()
        dups["Código"] = [f" {c.lower()} " for c in dups["Código"]]
        dups["Nombre del equipo"] = [strip_accents(n).upper() for n in dups["Nombre del equipo"]]
        for c in dups["Código"]:
            self.log.append({"what": "assets", "issue": "duplicate_row", "asset_id": c.strip().upper()})
        return pd.concat([df, dups], ignore_index=True)


def write_xlsx(df: pd.DataFrame, path, sheet_name: str) -> None:
    """Writes an Excel file that is identical on every run.

    An .xlsx is a zip of XML files that records when it was made. The dates are fixed and the parts are stored
    without compression, so regenerating the plant does not show the file as changed.
    """
    import io
    import re
    import zipfile

    buffer = io.BytesIO()
    df.to_excel(buffer, sheet_name=sheet_name, index=False, engine="openpyxl")
    stamp = b"2026-11-01T00:00:00Z"
    with zipfile.ZipFile(buffer) as source, zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "docProps/core.xml":
                data = re.sub(rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(</dcterms:)", rb"\g<1>" + stamp + rb"\g<2>", data)
            target.writestr(zipfile.ZipInfo(item.filename, date_time=(2026, 11, 1, 0, 0, 0)), data)


def write(cfg: dict, tables: dict[str, pd.DataFrame], raw_dir, seeds_dir) -> pd.DataFrame:
    """Writes the raw exports and the mapping tables maintained by the analyst. Returns the injection log."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    seeds_dir.mkdir(parents=True, exist_ok=True)
    dz = Dirtier(cfg, tables)

    wo = dz.work_order_rows()
    with open(raw_dir / "ordenes_trabajo_2024.csv", "w", newline="", encoding="latin-1") as f:      # old CMMS: ; and Latin-1
        w = csv.writer(f, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        w.writerow(HEADERS[2024])
        w.writerows(wo[2024])
        w.writerow([f"Total registros: {len(wo[2024])}"] + [""] * (len(HEADERS[2024]) - 1))          # export footer
    for year in (2025, 2026):
        with open(raw_dir / f"ordenes_trabajo_{year}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, quoting=csv.QUOTE_MINIMAL)
            w.writerow(HEADERS[year])
            w.writerows(wo[year])

    with open(raw_dir / "consumo_repuestos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["fecha", "orden", "codigo", "descripcion", "cantidad", "costo_unitario", "bodega"])
        w.writerows(dz.parts_rows())
    with open(raw_dir / "paros_produccion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id_paro", "equipo", "inicio", "fin", "causa", "turno"])
        w.writerows(dz.stop_rows())

    write_xlsx(dz.assets_frame(), raw_dir / "equipos.xlsx", sheet_name="Equipos")
    t = tables["technicians"].rename(columns={"technician_id": "codigo", "name": "nombre", "specialty": "especialidad", "crew": "cuadrilla"})
    t.to_csv(raw_dir / "tecnicos.csv", index=False, lineterminator="\n")
    p = tables["parts"].rename(columns={"part_code": "codigo", "description": "descripcion", "unit_cost_2024": "costo_unitario_2024",
                                        "lead_time_days": "dias_entrega", "imported": "importado"})
    p.to_csv(raw_dir / "repuestos.csv", index=False, lineterminator="\n")
    c = tables["calendar"][["area_id", "date", "shift", "shift_start", "shift_end", "scheduled"]].rename(
        columns={"area_id": "area", "date": "fecha", "shift": "turno", "shift_start": "inicio", "shift_end": "fin", "scheduled": "programado"})
    c.to_csv(raw_dir / "calendario_turnos.csv", index=False, lineterminator="\n", date_format="%Y-%m-%d %H:%M:%S")
    tables["holidays"].rename(columns={"date": "fecha", "name": "nombre"}).to_csv(raw_dir / "festivos.csv", index=False, lineterminator="\n")

    # ---- mapping tables (dbt seeds)
    pd.DataFrame([{"alias": k, "asset_id": v} for k, v in sorted(dz.asset_alias.items())]).to_csv(seeds_dir / "map_asset_alias.csv", index=False, lineterminator="\n")
    pd.DataFrame([{"alias": k, "technician_id": v} for k, v in sorted(dz.tech_alias.items())]).to_csv(seeds_dir / "map_technician_alias.csv", index=False, lineterminator="\n")
    kw = []
    for comp, aliases in cat.COMPONENT_ALIASES.items():
        for a in aliases:
            kw.append({"keyword": normalize(a), "component_id": comp, "priority": len(normalize(a))})
    pd.DataFrame(kw).sort_values(["priority", "keyword"], ascending=[False, True]).to_csv(seeds_dir / "map_component_keyword.csv", index=False, lineterminator="\n")
    fk = []
    for mode, (_, _, symptoms, _) in cat.FAILURE_MODES.items():
        for s in symptoms:
            words = normalize(s.replace(":", " "))
            for drop in (" EN", " DE", " POR"):
                if words.endswith(drop):
                    words = words[: -len(drop)]
            fk.append({"keyword": words, "failure_mode_id": mode, "priority": len(words)})
    pd.DataFrame(fk).sort_values(["priority", "keyword"], ascending=[False, True]).to_csv(seeds_dir / "map_failure_keyword.csv", index=False, lineterminator="\n")
    return pd.DataFrame(dz.log)
