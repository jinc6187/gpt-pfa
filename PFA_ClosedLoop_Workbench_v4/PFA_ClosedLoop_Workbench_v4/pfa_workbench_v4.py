# -*- coding: utf-8 -*-
"""
PFA Closed-Loop Workbench v4
Guided PySide6 desktop application.
Rule-based hypothesis generation is primary; no external LLM/API calls.
"""
import argparse
import json
import os
import sqlite3
import sys
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPushButton, QStackedWidget, QLineEdit, QTextEdit, QPlainTextEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QGroupBox, QFrame, QMessageBox,
    QFileDialog, QSpinBox, QDoubleSpinBox, QCheckBox, QHeaderView, QProgressBar,
    QSplitter, QAbstractItemView
)

APP_TITLE = "PFA Closed-Loop Workbench"
STEPS = [
    ("시작", "분석 흐름과 데이터 관리"),
    ("1. 케이스", "제품·소자·불량 정보"),
    ("2. 앞단 증거", "관측·해석·측정값 분리"),
    ("3. 가설·예측", "규칙 기반 가설과 사전 예측 고정"),
    ("4. TEM 계획", "분석 필요성과 수행 가능성"),
    ("5. TEM 실측·검증", "실측 조건과 예측별 판정"),
    ("6. 역추적·인과", "Mismatch 원인과 전기적 연결"),
    ("완료·내보내기", "케이스 이력과 보고서")
]
ASPECTS = ["Location", "Morphology", "Composition", "Crystallinity", "Distribution", "Interface"]
ARCHS = ["GAA", "FINFET", "SRAM", "LOGIC", "DCIM", "OTHER"]
CIRCUITS = ["LOGIC", "SRAM", "DCIM", "MIXED", "OTHER"]
DOMAINS = ["FEOL", "MOL", "BEOL", "GENERAL"]
SAMPLE_CLASSES = ["FAIL", "PASS", "REFERENCE", "UNKNOWN"]
VERDICTS = ["MATCH", "PARTIAL_MATCH", "MISMATCH", "UNVERIFIABLE"]
MISMATCH_TYPES = [
    "TEM_OBSERVATION", "SPECIMEN_PREPARATION", "TEM_ACQUISITION",
    "FRONTEND_MEASUREMENT", "FRONTEND_INTERPRETATION",
    "MECHANISM_MODEL", "REFERENCE_CRITERIA", "UNKNOWN"
]
CAUSAL_GRADES = ["OBSERVED", "CORRELATED", "MECHANISTICALLY_PLAUSIBLE", "CAUSALLY_SUPPORTED"]

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS cases(
 case_id TEXT PRIMARY KEY, title TEXT NOT NULL, product_family TEXT NOT NULL,
 product_name TEXT, technology_node TEXT, circuit_block TEXT, domain_module TEXT,
 structure_name TEXT, target_region TEXT, defect_family TEXT, defect_mode TEXT,
 lot_id TEXT, wafer_id TEXT, die_xy TEXT, failure_summary TEXT, electrical_summary TEXT,
 process_context TEXT, status TEXT NOT NULL DEFAULT 'OPEN', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evidence(
 evidence_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 source_type TEXT NOT NULL, tag TEXT NOT NULL, observation TEXT NOT NULL,
 interpretation TEXT, sample_class TEXT, reliability_grade TEXT,
 independence_group TEXT, parent_evidence_id INTEGER, location TEXT,
 instrument TEXT, method TEXT, conditions_json TEXT NOT NULL DEFAULT '{}',
 source_file TEXT, observed_at TEXT, created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(parent_evidence_id) REFERENCES evidence(evidence_id)
);
CREATE TABLE IF NOT EXISTS measurements(
 measurement_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 evidence_id INTEGER, source_type TEXT NOT NULL, parameter_name TEXT NOT NULL,
 value_numeric REAL, value_text TEXT, unit TEXT, sample_class TEXT,
 location TEXT, uncertainty REAL, detection_limit REAL, instrument TEXT,
 method TEXT, conditions_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(evidence_id) REFERENCES evidence(evidence_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS hypothesis_rules(
 rule_id TEXT PRIMARY KEY, arch_scope TEXT NOT NULL, circuit_scope TEXT NOT NULL,
 domain_scope TEXT NOT NULL, required_tags_json TEXT NOT NULL, any_tags_json TEXT NOT NULL,
 param_conditions_json TEXT NOT NULL, parent_rule_id TEXT, hypothesis_code TEXT NOT NULL,
 hypothesis_title TEXT NOT NULL, mechanism_summary TEXT NOT NULL, base_confidence REAL NOT NULL,
 predictions_json TEXT NOT NULL, discriminators_json TEXT NOT NULL, source_note TEXT
);
CREATE TABLE IF NOT EXISTS hypotheses(
 hypothesis_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 parent_hypothesis_id INTEGER, rule_id TEXT, code TEXT NOT NULL, title TEXT NOT NULL,
 mechanism_summary TEXT NOT NULL, initial_fit REAL, fit_note TEXT,
 origin_type TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'ACTIVE',
 matched_params_json TEXT NOT NULL DEFAULT '[]', discriminators_json TEXT NOT NULL DEFAULT '[]',
 created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(parent_hypothesis_id) REFERENCES hypotheses(hypothesis_id)
);
CREATE TABLE IF NOT EXISTS predictions(
 prediction_id INTEGER PRIMARY KEY AUTOINCREMENT, hypothesis_id INTEGER NOT NULL,
 aspect TEXT NOT NULL, positive_prediction TEXT NOT NULL, negative_prediction TEXT,
 weight REAL NOT NULL DEFAULT 1.0, is_critical_gate INTEGER NOT NULL DEFAULT 0,
 quantitative_parameter TEXT, expected_fail TEXT, expected_pass TEXT, unit TEXT,
 comparator TEXT, tolerance TEXT, reference_definition TEXT, reference_dataset_id INTEGER,
 detection_requirement TEXT, falsification_condition TEXT, frozen_at TEXT,
 freeze_version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS reference_datasets(
 reference_dataset_id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
 product_family TEXT, structure_scope TEXT, process_scope TEXT, parameter_name TEXT NOT NULL,
 unit TEXT NOT NULL, sample_count INTEGER, statistic_type TEXT, statistics_json TEXT,
 inclusion_criteria TEXT, source_description TEXT, status TEXT NOT NULL DEFAULT 'DRAFT',
 version INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tem_plans(
 tem_plan_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 hypothesis_id INTEGER, analysis_item TEXT NOT NULL, analysis_family TEXT NOT NULL,
 purpose TEXT NOT NULL, required_level TEXT NOT NULL DEFAULT 'REQUIRED',
 necessity_status TEXT NOT NULL DEFAULT 'NEEDED',
 feasibility_status TEXT NOT NULL DEFAULT 'NOT_ASSESSED', feasibility_reason TEXT,
 planned_parameters_json TEXT NOT NULL DEFAULT '{}', decision_rule TEXT,
 priority INTEGER, created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS tem_runs(
 tem_run_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 sample_id TEXT, sample_class TEXT, sample_region TEXT, preparation_method TEXT,
 ion_species TEXT, milling_voltage_kv REAL, lamella_thickness_nm REAL,
 instrument TEXT, accelerating_voltage_kv REAL, detector TEXT, mode TEXT,
 camera_length_mm REAL, beam_conditions_json TEXT, acquisition_conditions_json TEXT,
 operator TEXT, run_date TEXT, limitations TEXT, created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tem_observations(
 observation_id INTEGER PRIMARY KEY AUTOINCREMENT, tem_run_id INTEGER NOT NULL,
 hypothesis_id INTEGER, prediction_id INTEGER, analysis_method TEXT NOT NULL,
 aspect TEXT NOT NULL, parameter_name TEXT, observed_value REAL, observed_text TEXT,
 unit TEXT, sample_class TEXT, location TEXT, uncertainty REAL, detection_limit REAL,
 image_or_data_uri TEXT, analyst_interpretation TEXT, created_at TEXT NOT NULL,
 FOREIGN KEY(tem_run_id) REFERENCES tem_runs(tem_run_id) ON DELETE CASCADE,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE SET NULL,
 FOREIGN KEY(prediction_id) REFERENCES predictions(prediction_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS validations(
 validation_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 hypothesis_id INTEGER NOT NULL, prediction_id INTEGER, observation_id INTEGER,
 result TEXT NOT NULL, is_critical_gate INTEGER NOT NULL DEFAULT 0,
 rationale TEXT NOT NULL, limitation_reason TEXT, judged_by TEXT, judged_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE CASCADE,
 FOREIGN KEY(prediction_id) REFERENCES predictions(prediction_id) ON DELETE SET NULL,
 FOREIGN KEY(observation_id) REFERENCES tem_observations(observation_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS mismatch_reviews(
 mismatch_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 hypothesis_id INTEGER, mismatch_type TEXT NOT NULL, cause_tag TEXT NOT NULL,
 review_stage TEXT NOT NULL, finding TEXT NOT NULL, corrective_action TEXT,
 model_update_required INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS causal_links(
 causal_link_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 hypothesis_id INTEGER, physical_defect TEXT, material_structure_change TEXT,
 device_physics_effect TEXT, electrical_impact TEXT, causality_grade TEXT NOT NULL,
 conversion_equation TEXT, conversion_inputs_json TEXT, assumptions TEXT, limitations TEXT,
 created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE,
 FOREIGN KEY(hypothesis_id) REFERENCES hypotheses(hypothesis_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS knowledge_models(
 model_id INTEGER PRIMARY KEY AUTOINCREMENT, model_code TEXT NOT NULL,
 model_name TEXT NOT NULL, product_scope TEXT, structure_scope TEXT, defect_scope TEXT,
 mechanism TEXT NOT NULL, model_type TEXT NOT NULL, evidence_level TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'ACTIVE',
 parent_model_id INTEGER, source_citations TEXT, applicability_conditions TEXT,
 limitations TEXT, created_at TEXT NOT NULL, UNIQUE(model_code,version)
);
CREATE TABLE IF NOT EXISTS model_case_links(
 model_id INTEGER NOT NULL, case_id TEXT NOT NULL, relation TEXT NOT NULL, notes TEXT,
 PRIMARY KEY(model_id,case_id),
 FOREIGN KEY(model_id) REFERENCES knowledge_models(model_id),
 FOREIGN KEY(case_id) REFERENCES cases(case_id)
);
CREATE TABLE IF NOT EXISTS files(
 file_id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT NOT NULL,
 linked_entity_type TEXT, linked_entity_id TEXT, file_role TEXT, file_uri TEXT NOT NULL,
 file_name TEXT, file_hash TEXT, metadata_json TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL,
 FOREIGN KEY(case_id) REFERENCES cases(case_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_evidence_case ON evidence(case_id);
CREATE INDEX IF NOT EXISTS ix_measurements_case ON measurements(case_id);
CREATE INDEX IF NOT EXISTS ix_hyp_case ON hypotheses(case_id);
CREATE INDEX IF NOT EXISTS ix_pred_hyp ON predictions(hypothesis_id);
CREATE INDEX IF NOT EXISTS ix_temobs_run ON tem_observations(tem_run_id);
CREATE INDEX IF NOT EXISTS ix_val_hyp ON validations(hypothesis_id);
"""

def now():
    return datetime.now().isoformat(timespec="seconds")

def safe_json(value, default=None):
    try:
        return json.loads(value) if value else (default if default is not None else {})
    except Exception:
        return default if default is not None else {}

def eval_condition(actual, op, expected):
    try:
        a, b = float(actual), float(expected)
    except (TypeError, ValueError):
        a, b = str(actual), str(expected)
    return {
        "gte": lambda: a >= b, "gt": lambda: a > b, "lte": lambda: a <= b,
        "lt": lambda: a < b, "eq": lambda: a == b, "ne": lambda: a != b
    }.get(str(op).lower(), lambda: False)()

class PFADatabase:
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    def import_kb(self, kb_path):
        data = json.loads(Path(kb_path).read_text(encoding="utf-8"))
        imported = 0
        for rule in data.get("rules", []):
            self.conn.execute("""
            INSERT INTO hypothesis_rules VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(rule_id) DO UPDATE SET
              arch_scope=excluded.arch_scope,circuit_scope=excluded.circuit_scope,
              domain_scope=excluded.domain_scope,required_tags_json=excluded.required_tags_json,
              any_tags_json=excluded.any_tags_json,param_conditions_json=excluded.param_conditions_json,
              parent_rule_id=excluded.parent_rule_id,hypothesis_code=excluded.hypothesis_code,
              hypothesis_title=excluded.hypothesis_title,mechanism_summary=excluded.mechanism_summary,
              base_confidence=excluded.base_confidence,predictions_json=excluded.predictions_json,
              discriminators_json=excluded.discriminators_json,source_note=excluded.source_note
            """, (
                rule["rule_id"], rule.get("arch_scope","*").upper(), rule.get("circuit_scope","*").upper(),
                rule.get("domain_scope","*").upper(), json.dumps(rule.get("required_tags",[]),ensure_ascii=False),
                json.dumps(rule.get("any_tags",[]),ensure_ascii=False), json.dumps(rule.get("param_conditions",[]),ensure_ascii=False),
                rule.get("parent_rule_id"), rule["hypothesis_code"], rule["hypothesis_title"],
                rule["mechanism_summary"], float(rule.get("base_confidence",0.5)),
                json.dumps(rule.get("predictions",[]),ensure_ascii=False),
                json.dumps(rule.get("discriminators",[]),ensure_ascii=False), "Gemini 제공 KB v3 원본"
            ))
            self.conn.execute("""
            INSERT OR IGNORE INTO knowledge_models
            (model_code,model_name,product_scope,structure_scope,defect_scope,mechanism,
             model_type,evidence_level,version,status,source_citations,applicability_conditions,
             limitations,created_at)
            VALUES(?,?,?,?,?,?,?,?,1,'ACTIVE',?,?,?,?)
            """, (
                rule["rule_id"], rule["hypothesis_title"], rule.get("arch_scope","*"),
                rule.get("circuit_scope","*"), rule.get("domain_scope","*"),
                rule["mechanism_summary"], "PHYSICS_RULE", "REFERENCE_ONLY",
                "사용자 제공 Gemini KB v3", json.dumps(rule.get("param_conditions",[]),ensure_ascii=False),
                "초기 후보 규칙. 제품/공정별 적용성과 검출 조건 검증 전 확정 모델로 취급하지 않음.", now()
            ))
            imported += 1
        self.conn.commit()
        return imported

    def create_case(self, data):
        cid = data.get("case_id") or "PFA-" + datetime.now().strftime("%Y%m%d-%H%M%S")
        self.conn.execute("""
        INSERT INTO cases(case_id,title,product_family,product_name,technology_node,circuit_block,
        domain_module,structure_name,target_region,defect_family,defect_mode,lot_id,wafer_id,die_xy,
        failure_summary,electrical_summary,process_context,status,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'OPEN',?,?)
        """, (cid,data["title"],data["product_family"],data.get("product_name"),data.get("technology_node"),
              data.get("circuit_block"),data.get("domain_module"),data.get("structure_name"),
              data.get("target_region"),data.get("defect_family"),data.get("defect_mode"),
              data.get("lot_id"),data.get("wafer_id"),data.get("die_xy"),data.get("failure_summary"),
              data.get("electrical_summary"),data.get("process_context"),now(),now()))
        self.conn.commit()
        return cid

    def list_cases(self):
        return self.conn.execute("SELECT case_id,title,product_family FROM cases ORDER BY created_at DESC").fetchall()

    def add_evidence(self, case_id, data):
        cur = self.conn.execute("""
        INSERT INTO evidence(case_id,source_type,tag,observation,interpretation,sample_class,
        reliability_grade,independence_group,location,instrument,method,conditions_json,source_file,observed_at,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (case_id,data["source_type"],data["tag"],data["observation"],data.get("interpretation"),
              data["sample_class"],data["reliability_grade"],data.get("independence_group"),
              data.get("location"),data.get("instrument"),data.get("method"),
              json.dumps(data.get("conditions",{}),ensure_ascii=False),data.get("source_file"),
              data.get("observed_at") or now(),now()))
        eid = cur.lastrowid
        if data.get("parameter_name"):
            val = data.get("value_numeric")
            self.conn.execute("""
            INSERT INTO measurements(case_id,evidence_id,source_type,parameter_name,value_numeric,value_text,
            unit,sample_class,location,uncertainty,detection_limit,instrument,method,conditions_json,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (case_id,eid,data["source_type"],data["parameter_name"],val,data.get("value_text"),
                  data.get("unit"),data["sample_class"],data.get("location"),data.get("uncertainty"),
                  data.get("detection_limit"),data.get("instrument"),data.get("method"),
                  json.dumps(data.get("conditions",{}),ensure_ascii=False),now()))
        self.conn.commit()
        return eid

    def evidence_rows(self, case_id):
        return self.conn.execute("SELECT * FROM evidence WHERE case_id=? ORDER BY evidence_id DESC",(case_id,)).fetchall()

    def generate_hypotheses(self, case_id):
        case = self.conn.execute("SELECT * FROM cases WHERE case_id=?",(case_id,)).fetchone()
        evs = self.evidence_rows(case_id)
        tags = {r["tag"].upper() for r in evs}
        # Evidence independence is recorded for audit; it is deliberately NOT added as a confidence multiplier.
        param_rows = self.conn.execute("SELECT * FROM measurements WHERE case_id=?",(case_id,)).fetchall()
        param_pool = [{"source_type":r["source_type"],"key":r["parameter_name"],"value":r["value_numeric"]} for r in param_rows]
        rules = self.conn.execute("SELECT * FROM hypothesis_rules").fetchall()
        made = []
        for rule in rules:
            if rule["arch_scope"] not in ("*",case["product_family"].upper()): continue
            if rule["circuit_scope"] not in ("*",case["circuit_block"].upper()): continue
            if rule["domain_scope"] not in ("*",case["domain_module"].upper()): continue
            required = set(safe_json(rule["required_tags_json"],[]))
            any_tags = set(safe_json(rule["any_tags_json"],[]))
            if not required.issubset(tags): continue
            if any_tags and not (any_tags & tags): continue
            conds = safe_json(rule["param_conditions_json"],[])
            hits=[]; passed=True
            for cond in conds:
                found = False
                for p in param_pool:
                    if cond.get("source_type","*").upper() not in ("*",p["source_type"].upper()): continue
                    if cond.get("key") == p["key"] and p["value"] is not None and eval_condition(p["value"],cond.get("op"),cond.get("value")):
                        hits.append(f'{p["key"]} {cond.get("op")} {cond.get("value")} (실측 {p["value"]})')
                        found=True; break
                if not found: passed=False; break
            if not passed: continue
            exists=self.conn.execute("SELECT hypothesis_id FROM hypotheses WHERE case_id=? AND rule_id=?",(case_id,rule["rule_id"])).fetchone()
            if exists: continue
            cur=self.conn.execute("""
            INSERT INTO hypotheses(case_id,rule_id,code,title,mechanism_summary,initial_fit,fit_note,
            origin_type,status,matched_params_json,discriminators_json,created_at)
            VALUES(?,?,?,?,?,?,?,'RULE','ACTIVE',?,?,?)
            """,(case_id,rule["rule_id"],rule["hypothesis_code"],rule["hypothesis_title"],
                 rule["mechanism_summary"],float(rule["base_confidence"]),
                 "규칙 초기 적합도이며 통계적 확률 또는 posterior가 아님",
                 json.dumps(hits,ensure_ascii=False),rule["discriminators_json"],now()))
            hid=cur.lastrowid
            raw_preds=safe_json(rule["predictions_json"],[])
            for p in raw_preds:
                aspect=p.get("aspect","Morphology")
                self.conn.execute("""
                INSERT INTO predictions(hypothesis_id,aspect,positive_prediction,negative_prediction,weight,
                is_critical_gate,created_at) VALUES(?,?,?,?,?,?,?)
                """,(hid,aspect,p.get("positive_prediction",""),p.get("negative_prediction",""),
                     float(p.get("weight",1.0)),1 if p.get("critical_gate",False) else 0,now()))
            made.append(hid)
        self.conn.commit()
        return made

    def hypotheses(self, case_id):
        return self.conn.execute("SELECT * FROM hypotheses WHERE case_id=? ORDER BY hypothesis_id",(case_id,)).fetchall()

    def predictions(self, hypothesis_id):
        return self.conn.execute("SELECT * FROM predictions WHERE hypothesis_id=? ORDER BY prediction_id",(hypothesis_id,)).fetchall()

    def freeze_predictions(self, case_id):
        rows=self.conn.execute("SELECT h.hypothesis_id,p.prediction_id,p.frozen_at FROM hypotheses h JOIN predictions p ON p.hypothesis_id=h.hypothesis_id WHERE h.case_id=?",(case_id,)).fetchall()
        if not rows: return 0
        for r in rows:
            if not r["frozen_at"]:
                self.conn.execute("UPDATE predictions SET frozen_at=? WHERE prediction_id=?",(now(),r["prediction_id"]))
        self.conn.commit()
        return sum(1 for r in rows if not r["frozen_at"])

    def save_reference(self, case_id, data):
        cur=self.conn.execute("""
        INSERT INTO reference_datasets(name,product_family,structure_scope,process_scope,parameter_name,unit,
        sample_count,statistic_type,statistics_json,inclusion_criteria,source_description,status,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,'DRAFT',?)
        """,(data["name"],data["product_family"],data["structure_scope"],data["process_scope"],
             data["parameter_name"],data["unit"],data["sample_count"],data["statistic_type"],
             data["statistics_json"],data["inclusion_criteria"],data["source_description"],now()))
        self.conn.commit()
        return cur.lastrowid

    def add_tem_plan(self, case_id, data):
        cur=self.conn.execute("""
        INSERT INTO tem_plans(case_id,hypothesis_id,analysis_item,analysis_family,purpose,required_level,
        necessity_status,feasibility_status,feasibility_reason,planned_parameters_json,decision_rule,priority,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,(case_id,data.get("hypothesis_id"),data["analysis_item"],data["analysis_family"],data["purpose"],
             data["required_level"],data["necessity_status"],data["feasibility_status"],data.get("feasibility_reason"),
             data.get("planned_parameters_json","{}"),data.get("decision_rule"),data.get("priority"),now()))
        self.conn.commit()
        return cur.lastrowid

    def add_tem_run(self, case_id, data):
        cur=self.conn.execute("""
        INSERT INTO tem_runs(case_id,sample_id,sample_class,sample_region,preparation_method,ion_species,
        milling_voltage_kv,lamella_thickness_nm,instrument,accelerating_voltage_kv,detector,mode,
        camera_length_mm,beam_conditions_json,acquisition_conditions_json,operator,run_date,limitations,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,(case_id,data.get("sample_id"),data.get("sample_class"),data.get("sample_region"),
             data.get("preparation_method"),data.get("ion_species"),data.get("milling_voltage_kv"),
             data.get("lamella_thickness_nm"),data.get("instrument"),data.get("accelerating_voltage_kv"),
             data.get("detector"),data.get("mode"),data.get("camera_length_mm"),
             data.get("beam_conditions_json","{}"),data.get("acquisition_conditions_json","{}"),
             data.get("operator"),data.get("run_date") or now(),data.get("limitations"),now()))
        self.conn.commit()
        return cur.lastrowid

    def add_tem_observation(self, run_id, data):
        cur=self.conn.execute("""
        INSERT INTO tem_observations(tem_run_id,hypothesis_id,prediction_id,analysis_method,aspect,
        parameter_name,observed_value,observed_text,unit,sample_class,location,uncertainty,detection_limit,
        image_or_data_uri,analyst_interpretation,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,(run_id,data.get("hypothesis_id"),data.get("prediction_id"),data["analysis_method"],data["aspect"],
             data.get("parameter_name"),data.get("observed_value"),data.get("observed_text"),data.get("unit"),
             data["sample_class"],data.get("location"),data.get("uncertainty"),data.get("detection_limit"),
             data.get("image_or_data_uri"),data.get("analyst_interpretation"),now()))
        self.conn.commit()
        return cur.lastrowid

    def add_validation(self, case_id, data):
        pred=self.conn.execute("SELECT * FROM predictions WHERE prediction_id=?",(data["prediction_id"],)).fetchone()
        if not pred: raise ValueError("선택한 예측 항목을 찾을 수 없습니다.")
        if not pred["frozen_at"]:
            raise ValueError("예측서를 먼저 TEM 분석 전에 고정해야 합니다.")
        cur=self.conn.execute("""
        INSERT INTO validations(case_id,hypothesis_id,prediction_id,observation_id,result,is_critical_gate,
        rationale,limitation_reason,judged_by,judged_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        """,(case_id,pred["hypothesis_id"],pred["prediction_id"],data.get("observation_id"),data["result"],
             pred["is_critical_gate"],data["rationale"],data.get("limitation_reason"),data.get("judged_by"),now()))
        self.conn.commit()
        if data["result"] == "MISMATCH" and pred["is_critical_gate"]:
            self.conn.execute("UPDATE hypotheses SET status='REVIEW_REQUIRED' WHERE hypothesis_id=?", (pred["hypothesis_id"],))
            self.conn.commit()
        return cur.lastrowid

    def add_mismatch_review(self, case_id, data):
        self.conn.execute("""
        INSERT INTO mismatch_reviews(case_id,hypothesis_id,mismatch_type,cause_tag,review_stage,finding,
        corrective_action,model_update_required,created_at) VALUES(?,?,?,?,?,?,?,?,?)
        """,(case_id,data.get("hypothesis_id"),data["mismatch_type"],data["cause_tag"],data["review_stage"],
             data["finding"],data.get("corrective_action"),1 if data.get("model_update_required") else 0,now()))
        self.conn.commit()

    def add_causal_link(self, case_id, data):
        self.conn.execute("""
        INSERT INTO causal_links(case_id,hypothesis_id,physical_defect,material_structure_change,
        device_physics_effect,electrical_impact,causality_grade,conversion_equation,conversion_inputs_json,
        assumptions,limitations,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """,(case_id,data.get("hypothesis_id"),data["physical_defect"],data["material_structure_change"],
             data["device_physics_effect"],data["electrical_impact"],data["causality_grade"],
             data.get("conversion_equation"),data.get("conversion_inputs_json","{}"),
             data.get("assumptions"),data.get("limitations"),now()))
        self.conn.commit()

    def status_summary(self, case_id):
        return {
            "evidence":self.conn.execute("SELECT COUNT(*) FROM evidence WHERE case_id=?",(case_id,)).fetchone()[0],
            "hypotheses":self.conn.execute("SELECT COUNT(*) FROM hypotheses WHERE case_id=?",(case_id,)).fetchone()[0],
            "frozen":self.conn.execute("SELECT COUNT(*) FROM predictions p JOIN hypotheses h ON h.hypothesis_id=p.hypothesis_id WHERE h.case_id=? AND p.frozen_at IS NOT NULL",(case_id,)).fetchone()[0],
            "plans":self.conn.execute("SELECT COUNT(*) FROM tem_plans WHERE case_id=?",(case_id,)).fetchone()[0],
            "runs":self.conn.execute("SELECT COUNT(*) FROM tem_runs WHERE case_id=?",(case_id,)).fetchone()[0],
            "validations":self.conn.execute("SELECT COUNT(*) FROM validations WHERE case_id=?",(case_id,)).fetchone()[0],
            "backtracks":self.conn.execute("SELECT COUNT(*) FROM mismatch_reviews WHERE case_id=?",(case_id,)).fetchone()[0],
            "causal":self.conn.execute("SELECT COUNT(*) FROM causal_links WHERE case_id=?",(case_id,)).fetchone()[0]
        }

    def export_case(self, case_id, out_dir):
        Path(out_dir).mkdir(parents=True,exist_ok=True)
        case=self.conn.execute("SELECT * FROM cases WHERE case_id=?",(case_id,)).fetchone()
        if not case: raise ValueError("케이스를 찾을 수 없습니다.")
        def rows(sql,args=(case_id,)): return [dict(r) for r in self.conn.execute(sql,args).fetchall()]
        payload={
            "exported_at":now(),"case":dict(case),
            "evidence":rows("SELECT * FROM evidence WHERE case_id=?"),
            "measurements":rows("SELECT * FROM measurements WHERE case_id=?"),
            "hypotheses":rows("SELECT * FROM hypotheses WHERE case_id=?"),
            "predictions":rows("SELECT p.* FROM predictions p JOIN hypotheses h ON h.hypothesis_id=p.hypothesis_id WHERE h.case_id=?"),
            "references":rows("SELECT * FROM reference_datasets WHERE product_family=?",(case["product_family"],)),
            "tem_plans":rows("SELECT * FROM tem_plans WHERE case_id=?"),
            "tem_runs":rows("SELECT * FROM tem_runs WHERE case_id=?"),
            "tem_observations":rows("SELECT o.* FROM tem_observations o JOIN tem_runs r ON r.tem_run_id=o.tem_run_id WHERE r.case_id=?"),
            "validations":rows("SELECT * FROM validations WHERE case_id=?"),
            "mismatch_reviews":rows("SELECT * FROM mismatch_reviews WHERE case_id=?"),
            "causal_links":rows("SELECT * FROM causal_links WHERE case_id=?")
        }
        stem=f"{case_id}_PFA_report"
        jp=Path(out_dir)/(stem+".json")
        mp=Path(out_dir)/(stem+".md")
        jp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
        lines=[f"# PFA 분석 리포트: {case['title']}",
               f"- Case: `{case_id}` | Product: `{case['product_family']}` | Circuit: `{case['circuit_block']}` | Domain: `{case['domain_module']}`",
               f"- Structure: `{case['structure_name']}` | Defect: `{case['defect_family']}/{case['defect_mode']}`",
               "", "## 1. 앞단 증거"]
        for e in payload["evidence"]:
            lines.append(f"- [{e['source_type']}/{e['tag']}] 관측: {e['observation']} / 해석: {e['interpretation'] or '미기재'} / 독립성 그룹: {e['independence_group'] or '미분류'}")
        lines += ["","## 2. 가설 및 사전 예측"]
        for h in payload["hypotheses"]:
            lines.append(f"- **{h['code']} {h['title']}** ({h['status']}; origin={h['origin_type']}) — {h['mechanism_summary']}")
            for p in [x for x in payload["predictions"] if x["hypothesis_id"]==h["hypothesis_id"]]:
                lines.append(f"  - {p['aspect']} | 핵심게이트={bool(p['is_critical_gate'])} | 고정={p['frozen_at'] or '미고정'} | 긍정: {p['positive_prediction']} | 부재: {p['negative_prediction']}")
        lines += ["","## 3. TEM 계획"]
        for p in payload["tem_plans"]:
            lines.append(f"- {p['analysis_item']} [{p['analysis_family']}] 필요={p['necessity_status']} / 가능={p['feasibility_status']} — {p['purpose']}")
        lines += ["","## 4. TEM 실측"]
        for o in payload["tem_observations"]:
            lines.append(f"- {o['analysis_method']} / {o['aspect']} / {o['sample_class']}: {o['observed_value'] if o['observed_value'] is not None else o['observed_text']} {o['unit'] or ''}")
        lines += ["","## 5. 예측 판정"]
        for v in payload["validations"]:
            lines.append(f"- {v['result']} | 핵심게이트={bool(v['is_critical_gate'])} | {v['rationale']}")
        lines += ["","## 6. Mismatch 역추적"]
        for b in payload["mismatch_reviews"]:
            lines.append(f"- {b['mismatch_type']} / {b['cause_tag']} / {b['review_stage']}: {b['finding']} → {b['corrective_action'] or '후속 조치 미기재'}")
        lines += ["","## 7. 인과 사슬 및 전기 환산"]
        for c in payload["causal_links"]:
            lines.append(f"- [{c['causality_grade']}] {c['physical_defect']} → {c['material_structure_change']} → {c['device_physics_effect']} → {c['electrical_impact']}")
            if c["conversion_equation"]: lines.append(f"  - 환산식: {c['conversion_equation']} / 입력: {c['conversion_inputs_json']}")
        mp.write_text("\\n".join(lines)+"\\n",encoding="utf-8")
        return str(mp),str(jp)

STYLE = """
QMainWindow { background:#F4F7FB; }
QWidget { color:#243247; font-family:'Malgun Gothic','맑은 고딕',Arial; font-size:10pt; }
QFrame#TopBar { background:#FFFFFF; border-bottom:1px solid #DCE4EF; }
QFrame#Hero { background:#FFFFFF; border:1px solid #DCE4EF; border-radius:18px; }
QFrame#Panel, QGroupBox { background:#FFFFFF; border:1px solid #DCE4EF; border-radius:12px; }
QGroupBox { margin-top:12px; padding:12px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 5px; }
QLabel#Title { font-size:20pt; font-weight:700; color:#153B66; }
QLabel#SubTitle { color:#66778D; font-size:10pt; }
QLabel#Hint { color:#64748B; }
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
 background:#FFFFFF; border:1px solid #C9D5E4; border-radius:7px; padding:7px; min-height:22px;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border:1px solid #3478C8; }
QPushButton { background:#EAF1F9; border:1px solid #D0DCEB; border-radius:8px; padding:9px 15px; font-weight:600; }
QPushButton:hover { background:#DCEAF8; }
QPushButton#Primary { background:#2167B2; color:white; border:0; }
QPushButton#Primary:hover { background:#185A9F; }
QPushButton#Secondary { background:#FFFFFF; color:#24517D; }
QPushButton#StepButton { padding:8px 10px; border-radius:9px; }
QPushButton#StepButton:checked { background:#DCEBFA; border:1px solid #78A9DC; color:#164D83; }
QTableWidget { background:white; border:1px solid #DCE4EF; border-radius:8px; gridline-color:#E8EDF4; }
QHeaderView::section { background:#EDF2F8; padding:7px; border:0; font-weight:600; }
QProgressBar { background:#E4EAF2; border:0; border-radius:5px; height:9px; text-align:center; }
QProgressBar::chunk { background:#3478C8; border-radius:5px; }
"""

class PFAWindow(QMainWindow):
    def __init__(self, db_path, kb_path, out_dir):
        super().__init__()
        self.setWindowTitle(APP_TITLE + " v4.0")
        self.resize(1180, 820)
        self.setMinimumSize(980, 700)
        self.db = PFADatabase(db_path)
        self.kb_path = kb_path
        self.out_dir = out_dir
        self.case_id = None
        self.current_step = 0
        self.last_tem_run_id = None
        self.setStyleSheet(STYLE)
        self._build()
        if Path(kb_path).exists():
            n=self.db.import_kb(kb_path)
            self.kb_status.setText(f"지식 규칙 {n}개 로드됨 · 초기 후보 라이브러리")
        self._refresh_case_list()
        self._show_step(0)

    def closeEvent(self, event):
        self.db.close()
        event.accept()

    def _build(self):
        central=QWidget(); root=QVBoxLayout(central); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        top=QFrame(); top.setObjectName("TopBar"); tl=QVBoxLayout(top); tl.setContentsMargins(18,12,18,10)
        row=QHBoxLayout()
        brand=QLabel("PFA  /  REVERSE FEEDBACK WORKBENCH"); brand.setStyleSheet("font-weight:700;color:#1E568C;")
        self.case_badge=QLabel("활성 케이스 없음"); self.case_badge.setStyleSheet("color:#64748B;")
        row.addWidget(brand); row.addStretch(); row.addWidget(self.case_badge)
        tl.addLayout(row)
        self.step_buttons=[]; step_row=QHBoxLayout()
        for i,(name,desc) in enumerate(STEPS):
            b=QPushButton(name); b.setObjectName("StepButton"); b.setCheckable(True); b.clicked.connect(lambda checked=False,j=i:self._show_step(j))
            self.step_buttons.append(b); step_row.addWidget(b)
        tl.addLayout(step_row)
        self.progress=QProgressBar(); self.progress.setTextVisible(False); self.progress.setMaximum(len(STEPS)-1); tl.addWidget(self.progress)
        root.addWidget(top)
        self.stack=QStackedWidget()
        self.pages=[
            self._page_welcome(),self._page_case(),self._page_evidence(),self._page_hypotheses(),
            self._page_tem_plan(),self._page_tem_validation(),self._page_backtrack_causal(),self._page_finish()
        ]
        for p in self.pages:self.stack.addWidget(p)
        root.addWidget(self.stack,1)
        bottom=QFrame(); bottom.setObjectName("TopBar"); bl=QHBoxLayout(bottom); bl.setContentsMargins(18,10,18,10)
        self.status=QLabel("준비"); self.status.setObjectName("Hint")
        self.btn_prev=QPushButton("← 이전 단계"); self.btn_prev.clicked.connect(lambda:self._show_step(max(0,self.current_step-1)))
        self.btn_next=QPushButton("다음 단계 →"); self.btn_next.setObjectName("Primary"); self.btn_next.clicked.connect(self._next_step)
        bl.addWidget(self.status); bl.addStretch(); bl.addWidget(self.btn_prev); bl.addWidget(self.btn_next)
        root.addWidget(bottom)
        self.setCentralWidget(central)

    def _page_shell(self, title, subtitle):
        w=QWidget(); lay=QVBoxLayout(w); lay.setContentsMargins(28,22,28,18); lay.setSpacing(12)
        h=QLabel(title); h.setObjectName("Title"); lay.addWidget(h)
        s=QLabel(subtitle); s.setObjectName("SubTitle"); s.setWordWrap(True); lay.addWidget(s)
        return w,lay

    def _page_welcome(self):
        w,l=self._page_shell("분석 결과를 다음 분석의 기준으로 바꾸는 PFA 폐루프", 
          "앞단 단서에서 TEM 예측을 만들고, 실측 결과와 비교해 가설·분석 조건·지식 모델을 개선합니다.")
        hero=QFrame(); hero.setObjectName("Hero"); hl=QVBoxLayout(hero); hl.setContentsMargins(28,26,28,26)
        title=QLabel("한 단계씩 진행하는 분석 워크플로우"); title.setStyleSheet("font-size:17pt;font-weight:700;color:#153B66;")
        hl.addWidget(title)
        desc=QLabel("① 케이스 등록  →  ② 앞단 증거 입력  →  ③ 가설과 예측 고정  →  ④ TEM 분석 계획  →  ⑤ 실측·검증  →  ⑥ 역추적·인과 검토")
        desc.setWordWrap(True); hl.addWidget(desc)
        self.kb_status=QLabel("지식 규칙 확인 중"); self.kb_status.setObjectName("Hint"); hl.addWidget(self.kb_status)
        safety=QLabel("보안 안내: 실제 불량 데이터·이미지·공정 조건을 외부 LLM에 입력하지 않습니다. 본 프로그램은 외부 AI API를 호출하지 않으며, 규칙 기반 후보 생성이 기본입니다.")
        safety.setWordWrap(True); safety.setStyleSheet("background:#FFF8E8;color:#79551A;padding:12px;border-radius:8px;")
        hl.addWidget(safety)
        l.addStretch(); l.addWidget(hero); l.addStretch()
        return w

    def _page_case(self):
        w,l=self._page_shell("Step 1 · 분석 케이스 등록", "제품과 구조 정보를 먼저 정의합니다. 제품군은 공통 스키마로 관리하고, 상세 구조는 별도 텍스트/파라미터로 확장할 수 있습니다.")
        box=QGroupBox("케이스 기본 정보"); form=QFormLayout(box)
        self.c_title=QLineEdit(); self.c_title.setPlaceholderText("예: SRAM bitcell 특정 위치에서 Ion 감소")
        self.c_arch=QComboBox(); self.c_arch.addItems(ARCHS)
        self.c_product=QLineEdit(); self.c_node=QLineEdit()
        self.c_circuit=QComboBox(); self.c_circuit.addItems(CIRCUITS)
        self.c_domain=QComboBox(); self.c_domain.addItems(DOMAINS)
        self.c_structure=QLineEdit(); self.c_structure.setPlaceholderText("예: GAA nanosheet / Fin / Contact / Via / SRAM bitcell")
        self.c_region=QLineEdit(); self.c_defect=QLineEdit(); self.c_mode=QLineEdit()
        self.c_lot=QLineEdit(); self.c_wafer=QLineEdit(); self.c_xy=QLineEdit()
        self.c_failure=QTextEdit(); self.c_failure.setMaximumHeight(65)
        self.c_electrical=QTextEdit(); self.c_electrical.setMaximumHeight(65)
        self.c_process=QTextEdit(); self.c_process.setMaximumHeight(65)
        form.addRow("케이스 제목 *",self.c_title); form.addRow("제품 구조군 *",self.c_arch); form.addRow("제품명",self.c_product)
        form.addRow("공정 노드",self.c_node); form.addRow("회로/매크로",self.c_circuit); form.addRow("공정 영역",self.c_domain)
        form.addRow("세부 구조",self.c_structure); form.addRow("타겟 영역/좌표",self.c_region)
        form.addRow("불량 계열 / 모드",self._pair(self.c_defect,self.c_mode))
        form.addRow("Lot / Wafer / Die",self._triple(self.c_lot,self.c_wafer,self.c_xy))
        form.addRow("불량 현상",self.c_failure); form.addRow("전기적 요약",self.c_electrical); form.addRow("공정 이력 요약",self.c_process)
        l.addWidget(box)
        row=QHBoxLayout(); self.case_select=QComboBox(); self.case_select.currentIndexChanged.connect(self._on_case_select)
        btn_load=QPushButton("기존 케이스 불러오기"); btn_load.clicked.connect(self._load_selected_case)
        btn_save=QPushButton("케이스 생성 및 저장"); btn_save.setObjectName("Primary"); btn_save.clicked.connect(self._save_case)
        row.addWidget(self.case_select,1); row.addWidget(btn_load); row.addWidget(btn_save); l.addLayout(row)
        return w

    def _page_evidence(self):
        w,l=self._page_shell("Step 2 · 앞단 분석 증거 입력", "관측 사실과 해석을 분리합니다. 독립성 그룹은 증거 간 중복 원인을 추적하기 위한 메타데이터이며, 개수만으로 신뢰도를 올리지 않습니다.")
        split=QSplitter(Qt.Vertical)
        box=QGroupBox("앞단 증거 입력"); f=QFormLayout(box)
        self.e_source=QComboBox(); self.e_source.addItems(["EFA","OFI","OFA","NANO_PROBING","ELECTRICAL","PROCESS","LAYOUT","OTHER"])
        self.e_tag=QLineEdit(); self.e_tag.setPlaceholderText("예: ANOMALY_SIG, ION_DROP, VTH_SHIFT, R_UP, LEAKAGE_UP")
        self.e_obs=QTextEdit(); self.e_obs.setMaximumHeight(58); self.e_obs.setPlaceholderText("측정/관찰한 사실만 입력")
        self.e_interp=QTextEdit(); self.e_interp.setMaximumHeight(58); self.e_interp.setPlaceholderText("분석자의 해석 또는 가능한 설명")
        self.e_sample=QComboBox(); self.e_sample.addItems(SAMPLE_CLASSES)
        self.e_reliability=QComboBox(); self.e_reliability.addItems(["HIGH","MEDIUM","LOW","UNKNOWN"])
        self.e_group=QLineEdit(); self.e_group.setPlaceholderText("예: SAME_HOTSPOT_SIGNATURE (같은 원인 증거끼리 같은 그룹)")
        self.e_location=QLineEdit(); self.e_instrument=QLineEdit(); self.e_method=QLineEdit()
        f.addRow("분석 출처",self.e_source); f.addRow("규칙 태그 *",self.e_tag); f.addRow("관측 사실 *",self.e_obs)
        f.addRow("분석자 해석",self.e_interp); f.addRow("Fail/Pass/Reference",self.e_sample)
        f.addRow("데이터 신뢰도",self.e_reliability); f.addRow("증거 독립성 그룹",self.e_group)
        f.addRow("위치",self.e_location); f.addRow("장비 / 방법",self._pair(self.e_instrument,self.e_method))
        param=QGroupBox("선택 입력 · 정량 측정값"); pf=QFormLayout(param)
        self.e_param=QLineEdit(); self.e_param.setPlaceholderText("예: ion_drop_pct, r_ratio, Vth")
        self.e_value=QLineEdit(); self.e_unit=QLineEdit()
        self.e_unc=QLineEdit(); self.e_dl=QLineEdit()
        self.e_condition=QLineEdit(); self.e_condition.setPlaceholderText('조건 JSON 예: {"bias":"0.7V","temperature_C":25}')
        pf.addRow("파라미터명",self.e_param); pf.addRow("측정값 / 단위",self._pair(self.e_value,self.e_unit))
        pf.addRow("불확도 / 검출한계",self._pair(self.e_unc,self.e_dl)); pf.addRow("측정 조건(JSON)",self.e_condition)
        add=QPushButton("증거 저장"); add.setObjectName("Primary"); add.clicked.connect(self._add_evidence)
        top=QWidget(); tl=QVBoxLayout(top); tl.setContentsMargins(0,0,0,0); tl.addWidget(box); tl.addWidget(param); tl.addWidget(add)
        split.addWidget(top)
        self.e_table=self._table(["ID","출처","태그","표본","관측 사실","독립성 그룹"])
        split.addWidget(self.e_table); split.setSizes([470,220]); l.addWidget(split,1)
        return w

    def _page_hypotheses(self):
        w,l=self._page_shell("Step 3 · 가설 생성 및 TEM 예측서 고정", "규칙 기반 가설을 먼저 생성합니다. 규칙 초기 적합도는 확률이 아닙니다. LLM 제안은 추후 별도 출처로 추가하며 엔지니어 검토 전 검증 규칙으로 승격하지 않습니다.")
        row=QHBoxLayout()
        gen=QPushButton("규칙 기반 가설 생성"); gen.setObjectName("Primary"); gen.clicked.connect(self._generate_hypotheses)
        freeze=QPushButton("예측서 고정 (TEM 전)"); freeze.clicked.connect(self._freeze_predictions)
        row.addWidget(gen); row.addWidget(freeze); row.addStretch()
        self.hyp_note=QLabel("케이스를 선택하고 앞단 증거를 입력한 후 가설을 생성하세요."); self.hyp_note.setObjectName("Hint")
        l.addLayout(row); l.addWidget(self.hyp_note)
        split=QSplitter(Qt.Horizontal)
        self.h_table=self._table(["ID","코드","가설","초기 적합도*","상태"])
        self.h_table.itemSelectionChanged.connect(self._on_hyp_selected)
        split.addWidget(self.h_table)
        right=QWidget(); rl=QVBoxLayout(right); rl.setContentsMargins(0,0,0,0)
        self.h_detail=QPlainTextEdit(); self.h_detail.setReadOnly(True); self.h_detail.setPlaceholderText("가설을 선택하면 메커니즘과 판별 조건이 표시됩니다.")
        self.p_table=self._table(["ID","관점","핵심 게이트","긍정 예측","부재 예측","고정"])
        rl.addWidget(QLabel("가설 설명 및 판별 조건")); rl.addWidget(self.h_detail,1); rl.addWidget(QLabel("6개 관점 예측")); rl.addWidget(self.p_table,2)
        self.p_table.itemSelectionChanged.connect(self._load_prediction_editor)
        edit_box=QGroupBox("예측 상세 편집 · TEM 전 예측서 고정 전까지 수정 가능")
        ef=QFormLayout(edit_box)
        self.pe_positive=QPlainTextEdit(); self.pe_positive.setMaximumHeight(58)
        self.pe_negative=QPlainTextEdit(); self.pe_negative.setMaximumHeight(58)
        self.pe_critical=QCheckBox("핵심 게이트로 지정 (Mismatch 시 가설 검토 필수)")
        self.pe_parameter=QLineEdit(); self.pe_fail=QLineEdit(); self.pe_pass=QLineEdit(); self.pe_unit=QLineEdit()
        self.pe_comparator=QComboBox(); self.pe_comparator.addItems(["미지정","FAIL > PASS","FAIL < PASS","FAIL != PASS","범위 이탈","엔지니어 정의"])
        self.pe_tolerance=QLineEdit(); self.pe_reference=QLineEdit()
        self.pe_detection=QLineEdit(); self.pe_falsification=QLineEdit()
        ef.addRow("긍정 예측",self.pe_positive); ef.addRow("부재/음성 예측",self.pe_negative); ef.addRow("핵심 게이트",self.pe_critical)
        ef.addRow("정량 파라미터 / 단위",self._pair(self.pe_parameter,self.pe_unit))
        ef.addRow("Fail 예상 / Normal 예상",self._pair(self.pe_fail,self.pe_pass))
        ef.addRow("비교 기준 / 허용오차",self._pair(self.pe_comparator,self.pe_tolerance))
        ef.addRow("정상 Reference 정의",self.pe_reference); ef.addRow("검출 요구조건",self.pe_detection); ef.addRow("반증 조건",self.pe_falsification)
        self.pe_save=QPushButton("선택한 예측 저장"); self.pe_save.clicked.connect(self._save_prediction_edit); ef.addRow("",self.pe_save)
        rl.addWidget(edit_box)
        split.addWidget(right); split.setSizes([430,650]); l.addWidget(split,1)
        note=QLabel("* 규칙 초기 적합도는 규칙 작성 시 설정된 우선도이며 통계적 확률이 아닙니다. 정상 Reference가 없으면 임의의 수치 기준을 생성하지 않습니다.")
        note.setWordWrap(True); note.setObjectName("Hint"); l.addWidget(note)
        ref=QGroupBox("정상 Reference 분포 등록 (선택)"); rf=QFormLayout(ref)
        self.r_name=QLineEdit(); self.r_param=QLineEdit(); self.r_unit=QLineEdit()
        self.r_n=QSpinBox(); self.r_n.setRange(0,1000000); self.r_stat=QComboBox(); self.r_stat.addItems(["RAW_DISTRIBUTION","MEAN_STD","MEDIAN_IQR","MIN_MAX","ENGINEER_DEFINED"])
        self.r_stats=QLineEdit(); self.r_stats.setPlaceholderText('예: {"median":12.1,"q1":11.8,"q3":12.4}')
        self.r_criteria=QLineEdit(); self.r_source=QLineEdit()
        rf.addRow("Reference 이름",self.r_name); rf.addRow("파라미터 / 단위",self._pair(self.r_param,self.r_unit))
        rf.addRow("표본 수 / 통계 방식",self._pair(self.r_n,self.r_stat)); rf.addRow("통계값(JSON)",self.r_stats)
        rf.addRow("포함 기준",self.r_criteria); rf.addRow("출처/비고",self.r_source)
        rb=QPushButton("Reference 초안 저장"); rb.clicked.connect(self._save_reference); rf.addRow("",rb)
        l.addWidget(ref)
        return w

    def _page_tem_plan(self):
        w,l=self._page_shell("Step 4 · 후속 TEM 분석 계획", "각 분석 항목에 대해 필요성(검증에 필요한가?)과 수행 가능성(현재 장비·시편으로 가능한가?)을 별도로 지정합니다.")
        box=QGroupBox("TEM 분석 항목 추가"); f=QFormLayout(box)
        self.t_hyp=QComboBox(); self.t_item=QLineEdit(); self.t_item.setPlaceholderText("예: Fail/Pass contact 단면 형상 비교")
        self.t_family=QComboBox(); self.t_family.addItems(["IMAGING","EDS","EELS","DIFFRACTION","STRAIN","METROLOGY","OTHER"])
        self.t_purpose=QLineEdit(); self.t_purpose.setPlaceholderText("어떤 가설을 어떤 방식으로 판별하는가?")
        self.t_necessity=QComboBox(); self.t_necessity.addItems(["NEEDED","CONDITIONAL","NOT_NEEDED"])
        self.t_feasibility=QComboBox(); self.t_feasibility.addItems(["NOT_ASSESSED","FEASIBLE","CONDITIONAL","NOT_FEASIBLE"])
        self.t_reason=QLineEdit(); self.t_params=QLineEdit(); self.t_params.setPlaceholderText('예: {"mode":"STEM-HAADF","compare":["FAIL","PASS"],"measure":["CD_nm","void_fraction"]}')
        self.t_rule=QLineEdit(); self.t_priority=QSpinBox(); self.t_priority.setRange(1,10); self.t_priority.setValue(5)
        f.addRow("대상 가설",self.t_hyp); f.addRow("분석 항목 *",self.t_item); f.addRow("분석군",self.t_family)
        f.addRow("분석 목적 *",self.t_purpose); f.addRow("필요성 / 수행 가능성",self._pair(self.t_necessity,self.t_feasibility))
        f.addRow("수행 불가/조건 사유",self.t_reason); f.addRow("계획 파라미터(JSON)",self.t_params)
        f.addRow("판별 기준",self.t_rule); f.addRow("우선순위",self.t_priority)
        add=QPushButton("TEM 계획 저장"); add.setObjectName("Primary"); add.clicked.connect(self._add_tem_plan)
        f.addRow("",add); l.addWidget(box)
        draft=QPushButton("선택 가설의 판별 조건을 TEM 계획 초안으로 가져오기"); draft.clicked.connect(self._draft_plans_from_discriminators)
        l.addWidget(draft)
        self.plan_table=self._table(["ID","가설","분석 항목","분석군","필요성","수행 가능성","목적"])
        l.addWidget(self.plan_table,1)
        return w

    def _page_tem_validation(self):
        w,l=self._page_shell("Step 5 · TEM 실측 및 예측별 검증", "먼저 실제 시편·FIB·TEM 취득 조건을 저장하고, 실측 관찰을 입력한 뒤 사전에 고정된 예측과 연결해 판정합니다.")
        split=QSplitter(Qt.Vertical)
        runbox=QGroupBox("A. 실제 시편 및 TEM 취득 조건"); rf=QFormLayout(runbox)
        self.run_sample=QLineEdit(); self.run_class=QComboBox(); self.run_class.addItems(SAMPLE_CLASSES)
        self.run_region=QLineEdit(); self.run_prep=QComboBox(); self.run_prep.addItems(["Ga FIB","Xe PFIB","Other","Unknown"])
        self.run_ion=QComboBox(); self.run_ion.addItems(["Ga","Xe","Other","Unknown"])
        self.run_mill=QLineEdit(); self.run_thick=QLineEdit()
        self.run_instr=QLineEdit(); self.run_accel=QLineEdit(); self.run_detector=QLineEdit()
        self.run_mode=QLineEdit(); self.run_camera=QLineEdit()
        self.run_beam=QLineEdit(); self.run_acq=QLineEdit(); self.run_limit=QLineEdit()
        rf.addRow("시편 ID / 표본",self._pair(self.run_sample,self.run_class))
        rf.addRow("시편 위치 / 준비법",self._pair(self.run_region,self.run_prep))
        rf.addRow("Ion species / milling kV",self._pair(self.run_ion,self.run_mill))
        rf.addRow("Lamella 두께(nm) / TEM 장비",self._pair(self.run_thick,self.run_instr))
        rf.addRow("가속전압(kV) / Detector",self._pair(self.run_accel,self.run_detector))
        rf.addRow("Mode / Camera length(mm)",self._pair(self.run_mode,self.run_camera))
        rf.addRow("Beam 조건(JSON) / 취득 조건(JSON)",self._pair(self.run_beam,self.run_acq))
        rf.addRow("시편/분석 한계",self.run_limit)
        save_run=QPushButton("TEM Run 저장 / 현재 Run 선택"); save_run.setObjectName("Primary"); save_run.clicked.connect(self._save_tem_run)
        rf.addRow("",save_run)
        split.addWidget(runbox)
        obsbox=QGroupBox("B. 관찰 결과와 예측 판정"); of=QFormLayout(obsbox)
        self.v_hyp=QComboBox(); self.v_pred=QComboBox()
        self.v_method=QComboBox(); self.v_method.addItems(["TEM-BF","TEM-DF","STEM-HAADF","STEM-BF","STEM-ABF","EDS point","EDS map","EDS line scan","EELS","HRTEM/FFT","SAED","GPA","Other"])
        self.v_aspect=QComboBox(); self.v_aspect.addItems(ASPECTS)
        self.v_param=QLineEdit(); self.v_value=QLineEdit(); self.v_unit=QLineEdit()
        self.v_text=QLineEdit(); self.v_class=QComboBox(); self.v_class.addItems(SAMPLE_CLASSES)
        self.v_loc=QLineEdit(); self.v_unc=QLineEdit(); self.v_dl=QLineEdit()
        self.v_file=QLineEdit(); browse=QPushButton("파일"); browse.clicked.connect(self._browse_obs_file)
        file_row=self._pair(self.v_file,browse)
        self.v_interp=QLineEdit()
        self.v_verdict=QComboBox(); self.v_verdict.addItems(VERDICTS)
        self.v_rationale=QLineEdit(); self.v_limit_reason=QLineEdit()
        of.addRow("대상 가설 / 예측",self._pair(self.v_hyp,self.v_pred))
        of.addRow("분석법 / 예측 관점",self._pair(self.v_method,self.v_aspect))
        of.addRow("측정 파라미터 / 값 / 단위",self._triple(self.v_param,self.v_value,self.v_unit))
        of.addRow("정성 관찰 / 표본",self._pair(self.v_text,self.v_class))
        of.addRow("위치 / 불확도 / 검출한계",self._triple(self.v_loc,self.v_unc,self.v_dl))
        of.addRow("원본 이미지/데이터",file_row); of.addRow("분석자 해석",self.v_interp)
        of.addRow("판정 / 판정 근거",self._pair(self.v_verdict,self.v_rationale))
        of.addRow("Unverifiable 사유",self.v_limit_reason)
        save_obs=QPushButton("실측 저장 및 판정 등록"); save_obs.setObjectName("Primary"); save_obs.clicked.connect(self._save_observation_validation)
        of.addRow("",save_obs)
        split.addWidget(obsbox); split.setSizes([310,410]); l.addWidget(split,1)
        self.v_hyp.currentIndexChanged.connect(self._refresh_prediction_combo)
        return w

    def _page_backtrack_causal(self):
        w,l=self._page_shell("Step 6 · Mismatch 역추적 및 인과 모델", "Mismatch는 원인을 분류해 누적합니다. 인과 등급은 관측·상관·물리적 개연성·인과적 지지를 구분하며, 전기 환산에는 식과 가정을 함께 저장합니다.")
        split=QSplitter(Qt.Vertical)
        bt=QGroupBox("A. Mismatch Backtracking"); bf=QFormLayout(bt)
        self.b_hyp=QComboBox(); self.b_type=QComboBox(); self.b_type.addItems(MISMATCH_TYPES)
        self.b_tag=QLineEdit(); self.b_tag.setPlaceholderText("예: ROI_OFFSET, LAMELLA_TOO_THICK, PEAK_OVERLAP, WRONG_MECHANISM")
        self.b_stage=QComboBox(); self.b_stage.addItems(["TEM_OBSERVATION","SPECIMEN_PREPARATION","TEM_ACQUISITION","FRONTEND_MEASUREMENT","FRONTEND_INTERPRETATION","MECHANISM_REVIEW"])
        self.b_finding=QTextEdit(); self.b_finding.setMaximumHeight(55)
        self.b_action=QLineEdit(); self.b_model=QCheckBox("지식 모델 수정/신규 등록 검토 필요")
        bf.addRow("대상 가설",self.b_hyp); bf.addRow("Mismatch 유형 / 원인 태그",self._pair(self.b_type,self.b_tag))
        bf.addRow("역추적 단계",self.b_stage); bf.addRow("확인된 사실/원인",self.b_finding)
        bf.addRow("시정/후속 조치",self.b_action); bf.addRow("",self.b_model)
        bsave=QPushButton("역추적 결과 저장"); bsave.clicked.connect(self._save_backtrack); bf.addRow("",bsave)
        split.addWidget(bt)
        cm=QGroupBox("B. 물리 결함 → 재료/구조 → Device Physics → Electrical"); cf=QFormLayout(cm)
        self.cm_hyp=QComboBox(); self.cm_phys=QLineEdit(); self.cm_mat=QLineEdit()
        self.cm_dev=QLineEdit(); self.cm_elec=QLineEdit()
        self.cm_grade=QComboBox(); self.cm_grade.addItems(CAUSAL_GRADES)
        self.cm_eq=QLineEdit(); self.cm_inputs=QLineEdit(); self.cm_inputs.setPlaceholderText('예: {"delta_CD_nm":-1.2,"baseline_R_ohm":100}')
        self.cm_assume=QLineEdit(); self.cm_limit=QLineEdit()
        cf.addRow("대상 가설",self.cm_hyp); cf.addRow("L1 물리 결함",self.cm_phys)
        cf.addRow("L2 재료/구조 변화",self.cm_mat); cf.addRow("L3 Device Physics",self.cm_dev)
        cf.addRow("L4 전기적 결과",self.cm_elec); cf.addRow("인과 등급",self.cm_grade)
        cf.addRow("전기 환산식",self.cm_eq); cf.addRow("환산 입력(JSON)",self.cm_inputs)
        cf.addRow("가정 / 한계",self._pair(self.cm_assume,self.cm_limit))
        csave=QPushButton("인과 모델 저장"); csave.setObjectName("Primary"); csave.clicked.connect(self._save_causal); cf.addRow("",csave)
        split.addWidget(cm); split.setSizes([300,350]); l.addWidget(split,1)
        return w

    def _page_finish(self):
        w,l=self._page_shell("분석 케이스 요약 및 내보내기", "현재 케이스의 입력·예측·실측·검증·역추적·인과 모델을 JSON과 Markdown으로 내보냅니다.")
        self.finish_summary=QPlainTextEdit(); self.finish_summary.setReadOnly(True); l.addWidget(self.finish_summary,1)
        row=QHBoxLayout()
        exp=QPushButton("보고서 내보내기 (MD + JSON)"); exp.setObjectName("Primary"); exp.clicked.connect(self._export)
        refresh=QPushButton("요약 새로고침"); refresh.clicked.connect(self._refresh_finish)
        row.addWidget(refresh); row.addStretch(); row.addWidget(exp); l.addLayout(row)
        return w

    def _pair(self,a,b):
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0); h.addWidget(a); h.addWidget(b); return w

    def _triple(self,a,b,c):
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0); h.addWidget(a); h.addWidget(b); h.addWidget(c); return w

    def _table(self, headers):
        t=QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        return t

    def _show_step(self,i):
        self.current_step=max(0,min(i,len(STEPS)-1)); self.stack.setCurrentIndex(self.current_step)
        for j,b in enumerate(self.step_buttons): b.setChecked(j==self.current_step)
        self.progress.setValue(self.current_step)
        self.btn_prev.setEnabled(self.current_step>0)
        self.btn_next.setEnabled(self.current_step<len(STEPS)-1)
        self.btn_next.setText("분석 요약 보기" if self.current_step==len(STEPS)-2 else "다음 단계 →")
        self.status.setText(f"{self.current_step+1}/{len(STEPS)} · {STEPS[self.current_step][1]}")
        if self.current_step==2: self._refresh_evidence()
        if self.current_step==3: self._refresh_hypotheses()
        if self.current_step==4: self._refresh_hyp_combo(self.t_hyp)
        if self.current_step==5: self._refresh_hyp_combo(self.v_hyp); self._refresh_prediction_combo()
        if self.current_step==6: self._refresh_hyp_combo(self.b_hyp); self._refresh_hyp_combo(self.cm_hyp)
        if self.current_step==7: self._refresh_finish()

    def _next_step(self):
        if self.current_step==1 and not self.case_id:
            QMessageBox.information(self,"케이스 필요","케이스를 생성하거나 기존 케이스를 불러오세요."); return
        if self.current_step>1 and self.current_step<7 and not self.case_id:
            QMessageBox.information(self,"케이스 필요","먼저 케이스를 선택하세요."); self._show_step(1); return
        self._show_step(self.current_step+1)

    def _refresh_case_list(self):
        self.case_select.blockSignals(True); self.case_select.clear()
        for r in self.db.list_cases(): self.case_select.addItem(f"{r['case_id']} · {r['title']}",r["case_id"])
        self.case_select.blockSignals(False)

    def _on_case_select(self,idx):
        if idx>=0: self.case_id=self.case_select.itemData(idx)
        else: self.case_id=None
        self._update_case_badge()

    def _update_case_badge(self):
        self.case_badge.setText(f"활성 케이스: {self.case_id or '없음'}")

    def _save_case(self):
        if not self.c_title.text().strip():
            QMessageBox.warning(self,"필수 입력","케이스 제목을 입력하세요."); return
        try:
            data={"title":self.c_title.text().strip(),"product_family":self.c_arch.currentText(),
              "product_name":self.c_product.text().strip(),"technology_node":self.c_node.text().strip(),
              "circuit_block":self.c_circuit.currentText(),"domain_module":self.c_domain.currentText(),
              "structure_name":self.c_structure.text().strip(),"target_region":self.c_region.text().strip(),
              "defect_family":self.c_defect.text().strip(),"defect_mode":self.c_mode.text().strip(),
              "lot_id":self.c_lot.text().strip(),"wafer_id":self.c_wafer.text().strip(),"die_xy":self.c_xy.text().strip(),
              "failure_summary":self.c_failure.toPlainText().strip(),"electrical_summary":self.c_electrical.toPlainText().strip(),
              "process_context":self.c_process.toPlainText().strip()}
            self.case_id=self.db.create_case(data); self._refresh_case_list()
            idx=self.case_select.findData(self.case_id); self.case_select.setCurrentIndex(idx); self._update_case_badge()
            QMessageBox.information(self,"저장 완료",f"케이스가 저장되었습니다.\\n{self.case_id}")
        except Exception as e: QMessageBox.critical(self,"저장 오류",str(e))

    def _load_selected_case(self):
        if self.case_select.currentIndex()<0: return
        self.case_id=self.case_select.currentData(); self._update_case_badge()
        QMessageBox.information(self,"불러오기",f"활성 케이스: {self.case_id}")

    def _add_evidence(self):
        if not self._need_case(): return
        if not self.e_tag.text().strip() or not self.e_obs.toPlainText().strip():
            QMessageBox.warning(self,"필수 입력","규칙 태그와 관측 사실은 필수입니다."); return
        try:
            value=self.e_value.text().strip()
            numeric=float(value) if value else None
            cond=safe_json(self.e_condition.text().strip(),{})
            data={"source_type":self.e_source.currentText(),"tag":self.e_tag.text().strip().upper(),
              "observation":self.e_obs.toPlainText().strip(),"interpretation":self.e_interp.toPlainText().strip(),
              "sample_class":self.e_sample.currentText(),"reliability_grade":self.e_reliability.currentText(),
              "independence_group":self.e_group.text().strip(),"location":self.e_location.text().strip(),
              "instrument":self.e_instrument.text().strip(),"method":self.e_method.text().strip(),
              "parameter_name":self.e_param.text().strip(),"value_numeric":numeric,"unit":self.e_unit.text().strip(),
              "uncertainty":float(self.e_unc.text()) if self.e_unc.text().strip() else None,
              "detection_limit":float(self.e_dl.text()) if self.e_dl.text().strip() else None,"conditions":cond}
            self.db.add_evidence(self.case_id,data); self._refresh_evidence()
            self.status.setText("앞단 증거 저장 완료")
        except Exception as e: QMessageBox.critical(self,"입력 오류",str(e))

    def _refresh_evidence(self):
        if not self.case_id:return
        rows=self.db.evidence_rows(self.case_id); self.e_table.setRowCount(0)
        for r in rows:
            vals=[r["evidence_id"],r["source_type"],r["tag"],r["sample_class"],r["observation"],r["independence_group"]]
            self._add_table_row(self.e_table,vals)

    def _generate_hypotheses(self):
        if not self._need_case():return
        try:
            made=self.db.generate_hypotheses(self.case_id); self._refresh_hypotheses()
            self.hyp_note.setText(f"새로 생성된 규칙 가설: {len(made)}개 · 일치 규칙이 없으면 0개일 수 있습니다. 미지원 구조는 자동으로 정상 판정하지 않습니다.")
            self.status.setText("가설 생성 완료")
        except Exception as e: QMessageBox.critical(self,"가설 생성 오류",str(e))

    def _refresh_hypotheses(self):
        if not self.case_id:return
        self.h_table.setRowCount(0)
        for h in self.db.hypotheses(self.case_id):
            self._add_table_row(self.h_table,[h["hypothesis_id"],h["code"],h["title"],h["initial_fit"],h["status"]])
        self._refresh_hyp_combo(self.t_hyp); self._refresh_hyp_combo(self.v_hyp)
        self._refresh_hyp_combo(self.b_hyp); self._refresh_hyp_combo(self.cm_hyp)

    def _on_hyp_selected(self):
        row=self.h_table.currentRow()
        if row<0 or not self.case_id:return
        hid=int(self.h_table.item(row,0).text())
        h=self.db.conn.execute("SELECT * FROM hypotheses WHERE hypothesis_id=?",(hid,)).fetchone()
        self.h_detail.setPlainText(f"{h['title']}\\n\\n메커니즘:\\n{h['mechanism_summary']}\\n\\n판별 조건:\\n" + "\\n".join(safe_json(h["discriminators_json"],[])) + f"\\n\\n초기 적합도: {h['initial_fit']} (확률 아님)")
        self.p_table.setRowCount(0)
        for p in self.db.predictions(hid):
            self._add_table_row(self.p_table,[p["prediction_id"],p["aspect"],"YES" if p["is_critical_gate"] else "NO",
              p["positive_prediction"],p["negative_prediction"],"고정" if p["frozen_at"] else "미고정"])

    def _load_prediction_editor(self):
        row=self.p_table.currentRow()
        if row < 0 or not self.case_id:return
        try:
            pid=int(self.p_table.item(row,0).text())
            p=self.db.conn.execute("SELECT * FROM predictions WHERE prediction_id=?",(pid,)).fetchone()
            if not p:return
            self.pe_positive.setPlainText(p["positive_prediction"] or "")
            self.pe_negative.setPlainText(p["negative_prediction"] or "")
            self.pe_critical.setChecked(bool(p["is_critical_gate"]))
            self.pe_parameter.setText(p["quantitative_parameter"] or "")
            self.pe_fail.setText(p["expected_fail"] or ""); self.pe_pass.setText(p["expected_pass"] or "")
            self.pe_unit.setText(p["unit"] or ""); self.pe_comparator.setCurrentText(p["comparator"] or "미지정")
            self.pe_tolerance.setText(p["tolerance"] or ""); self.pe_reference.setText(p["reference_definition"] or "")
            self.pe_detection.setText(p["detection_requirement"] or ""); self.pe_falsification.setText(p["falsification_condition"] or "")
            frozen=bool(p["frozen_at"])
            for w in (self.pe_positive,self.pe_negative,self.pe_critical,self.pe_parameter,self.pe_fail,self.pe_pass,self.pe_unit,self.pe_comparator,self.pe_tolerance,self.pe_reference,self.pe_detection,self.pe_falsification,self.pe_save):
                w.setEnabled(not frozen)
        except Exception as e:
            QMessageBox.warning(self,"예측 불러오기 오류",str(e))

    def _save_prediction_edit(self):
        row=self.p_table.currentRow()
        if row < 0:
            QMessageBox.information(self,"예측 선택","먼저 편집할 예측 항목을 선택하세요."); return
        pid=int(self.p_table.item(row,0).text())
        p=self.db.conn.execute("SELECT frozen_at FROM predictions WHERE prediction_id=?",(pid,)).fetchone()
        if not p or p["frozen_at"]:
            QMessageBox.warning(self,"수정 불가","예측서가 고정되어 수정할 수 없습니다. 변경이 필요하면 새 가설/예측 버전을 만드세요."); return
        self.db.conn.execute("""UPDATE predictions SET positive_prediction=?,negative_prediction=?,is_critical_gate=?,
          quantitative_parameter=?,expected_fail=?,expected_pass=?,unit=?,comparator=?,tolerance=?,reference_definition=?,
          detection_requirement=?,falsification_condition=? WHERE prediction_id=? AND frozen_at IS NULL""",
          (self.pe_positive.toPlainText().strip(),self.pe_negative.toPlainText().strip(),int(self.pe_critical.isChecked()),
           self.pe_parameter.text().strip(),self.pe_fail.text().strip(),self.pe_pass.text().strip(),self.pe_unit.text().strip(),
           self.pe_comparator.currentText(),self.pe_tolerance.text().strip(),self.pe_reference.text().strip(),
           self.pe_detection.text().strip(),self.pe_falsification.text().strip(),pid))
        self.db.conn.commit(); self._on_hyp_selected()
        self.status.setText("예측 상세 저장 완료")

    def _freeze_predictions(self):
        if not self._need_case():return
        n=self.db.freeze_predictions(self.case_id)
        QMessageBox.information(self,"예측서 고정",f"{n}개 예측 항목을 고정했습니다. 이후 원본 예측을 수정하지 않고 변경이 필요하면 새 버전으로 추가해야 합니다.")
        self._refresh_hypotheses()

    def _save_reference(self):
        if not self._need_case():return
        if not self.r_name.text().strip() or not self.r_param.text().strip() or not self.r_unit.text().strip():
            QMessageBox.warning(self,"필수 입력","Reference 이름, 파라미터, 단위를 입력하세요.");return
        try:
            stats=self.r_stats.text().strip() or "{}"; json.loads(stats)
            self.db.save_reference(self.case_id,{"name":self.r_name.text().strip(),"product_family":self.c_arch.currentText(),
              "structure_scope":self.c_structure.text().strip(),"process_scope":self.c_domain.currentText(),
              "parameter_name":self.r_param.text().strip(),"unit":self.r_unit.text().strip(),"sample_count":self.r_n.value(),
              "statistic_type":self.r_stat.currentText(),"statistics_json":stats,
              "inclusion_criteria":self.r_criteria.text().strip(),"source_description":self.r_source.text().strip()})
            QMessageBox.information(self,"저장","Reference 분포를 DRAFT 상태로 저장했습니다. 승인 전에는 판정 기준으로 자동 적용하지 않습니다.")
        except Exception as e: QMessageBox.warning(self,"Reference 오류",str(e))

    def _refresh_hyp_combo(self, combo):
        if not self.case_id:return
        current=combo.currentData(); combo.blockSignals(True); combo.clear()
        for h in self.db.hypotheses(self.case_id): combo.addItem(f"{h['code']} · {h['title']}",h["hypothesis_id"])
        idx=combo.findData(current) if current else -1
        if idx>=0:combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def _draft_plans_from_discriminators(self):
        hid=self.t_hyp.currentData()
        if not hid:
            QMessageBox.information(self,"가설 선택","먼저 가설을 선택하세요."); return
        h=self.db.conn.execute("SELECT * FROM hypotheses WHERE hypothesis_id=?",(hid,)).fetchone()
        items=safe_json(h["discriminators_json"],[]) if h else []
        if not items:
            QMessageBox.information(self,"판별 조건 없음","선택한 가설에 등록된 판별 조건이 없습니다."); return
        for item in items:
            purpose=str(item) if isinstance(item,str) else json.dumps(item,ensure_ascii=False)
            self.db.add_tem_plan(self.case_id,{"hypothesis_id":hid,"analysis_item":"판별 조건 기반 TEM 확인",
              "analysis_family":"OTHER","purpose":purpose,"necessity_status":"CONDITIONAL",
              "feasibility_status":"NOT_ASSESSED","feasibility_reason":"초안 — 실제 분석법/조건은 담당 엔지니어가 검토",
              "planned_parameters_json":"{}","decision_rule":"예측서의 정량 기준 및 반증 조건과 연결 후 확정","priority":3,"required_level":"REQUIRED"})
        self._refresh_plans(); self.status.setText(f"판별 조건 {len(items)}건을 TEM 계획 초안으로 추가했습니다.")

    def _add_tem_plan(self):
        if not self._need_case():return
        if not self.t_item.text().strip() or not self.t_purpose.text().strip():
            QMessageBox.warning(self,"필수 입력","분석 항목과 목적을 입력하세요.");return
        try:
            params=self.t_params.text().strip() or "{}"; json.loads(params)
            self.db.add_tem_plan(self.case_id,{"hypothesis_id":self.t_hyp.currentData(),
              "analysis_item":self.t_item.text().strip(),"analysis_family":self.t_family.currentText(),
              "purpose":self.t_purpose.text().strip(),"necessity_status":self.t_necessity.currentText(),
              "feasibility_status":self.t_feasibility.currentText(),"feasibility_reason":self.t_reason.text().strip(),
              "planned_parameters_json":params,"decision_rule":self.t_rule.text().strip(),"priority":self.t_priority.value(),
              "required_level":"REQUIRED"})
            self._refresh_plans(); self.status.setText("TEM 분석 계획 저장 완료")
        except Exception as e: QMessageBox.warning(self,"계획 입력 오류",str(e))

    def _refresh_plans(self):
        if not self.case_id:return
        self.plan_table.setRowCount(0)
        rows=self.db.conn.execute("SELECT p.*,h.code FROM tem_plans p LEFT JOIN hypotheses h ON h.hypothesis_id=p.hypothesis_id WHERE p.case_id=? ORDER BY p.priority DESC,p.tem_plan_id",(self.case_id,)).fetchall()
        for r in rows:self._add_table_row(self.plan_table,[r["tem_plan_id"],r["code"],r["analysis_item"],r["analysis_family"],r["necessity_status"],r["feasibility_status"],r["purpose"]])

    def _save_tem_run(self):
        if not self._need_case():return
        try:
            def num(w): return float(w.text()) if w.text().strip() else None
            beam=self.run_beam.text().strip() or "{}"; acq=self.run_acq.text().strip() or "{}"
            json.loads(beam); json.loads(acq)
            data={"sample_id":self.run_sample.text().strip(),"sample_class":self.run_class.currentText(),
              "sample_region":self.run_region.text().strip(),"preparation_method":self.run_prep.currentText(),
              "ion_species":self.run_ion.currentText(),"milling_voltage_kv":num(self.run_mill),
              "lamella_thickness_nm":num(self.run_thick),"instrument":self.run_instr.text().strip(),
              "accelerating_voltage_kv":num(self.run_accel),"detector":self.run_detector.text().strip(),
              "mode":self.run_mode.text().strip(),"camera_length_mm":num(self.run_camera),
              "beam_conditions_json":beam,"acquisition_conditions_json":acq,"limitations":self.run_limit.text().strip()}
            self.last_tem_run_id=self.db.add_tem_run(self.case_id,data)
            QMessageBox.information(self,"TEM Run 저장",f"TEM Run #{self.last_tem_run_id} 저장 완료")
        except Exception as e:QMessageBox.warning(self,"TEM 조건 오류",str(e))

    def _refresh_prediction_combo(self):
        if not hasattr(self,"v_pred"):return
        hid=self.v_hyp.currentData()
        self.v_pred.clear()
        if hid is None:return
        for p in self.db.predictions(hid):
            state="고정" if p["frozen_at"] else "미고정"
            self.v_pred.addItem(f"{p['aspect']} · {p['positive_prediction'][:48]} [{state}]",p["prediction_id"])

    def _browse_obs_file(self):
        path,_=QFileDialog.getOpenFileName(self,"원본 이미지/데이터 선택","","Images/Data (*.png *.jpg *.tif *.tiff *.dm3 *.dm4 *.emd *.ser *.msa *.txt);;All files (*)")
        if path:self.v_file.setText(path)

    def _save_observation_validation(self):
        if not self._need_case():return
        if not self.last_tem_run_id:
            QMessageBox.warning(self,"TEM Run 필요","먼저 A 영역에서 TEM Run 조건을 저장하세요.");return
        pred_id=self.v_pred.currentData(); hid=self.v_hyp.currentData()
        if pred_id is None or hid is None:
            QMessageBox.warning(self,"가설/예측 필요","가설을 생성하고 예측 항목을 선택하세요.");return
        try:
            p=self.db.conn.execute("SELECT * FROM predictions WHERE prediction_id=?",(pred_id,)).fetchone()
            if not p["frozen_at"]:
                QMessageBox.warning(self,"예측서 미고정","TEM 전에 예측서를 고정해야 검증을 등록할 수 있습니다.");return
            rationale=self.v_rationale.text().strip()
            if not rationale:
                QMessageBox.warning(self,"판정 근거 필요","판정 근거를 입력하세요.");return
            val=self.v_value.text().strip()
            obsid=self.db.add_tem_observation(self.last_tem_run_id,{"hypothesis_id":hid,"prediction_id":pred_id,
              "analysis_method":self.v_method.currentText(),"aspect":self.v_aspect.currentText(),
              "parameter_name":self.v_param.text().strip(),"observed_value":float(val) if val else None,
              "observed_text":self.v_text.text().strip(),"unit":self.v_unit.text().strip(),
              "sample_class":self.v_class.currentText(),"location":self.v_loc.text().strip(),
              "uncertainty":float(self.v_unc.text()) if self.v_unc.text().strip() else None,
              "detection_limit":float(self.v_dl.text()) if self.v_dl.text().strip() else None,
              "image_or_data_uri":self.v_file.text().strip(),"analyst_interpretation":self.v_interp.text().strip()})
            verdict=self.v_verdict.currentText()
            self.db.add_validation(self.case_id,{"prediction_id":pred_id,"observation_id":obsid,"result":verdict,
              "rationale":rationale,"limitation_reason":self.v_limit_reason.text().strip()})
            if verdict=="MISMATCH":
                self.status.setText("Mismatch 저장됨 · 역추적 단계에서 원인 태그를 등록하세요.")
            elif verdict=="UNVERIFIABLE":
                self.status.setText("Unverifiable 저장됨 · 가설 기각이 아닌 관측 한계로 관리됩니다.")
            else:self.status.setText(f"{verdict} 저장 완료")
            QMessageBox.information(self,"저장 완료",f"실측 Observation #{obsid} 및 {verdict} 판정을 저장했습니다.")
        except Exception as e:QMessageBox.critical(self,"저장 오류",str(e))

    def _save_backtrack(self):
        if not self._need_case():return
        if not self.b_tag.text().strip() or not self.b_finding.toPlainText().strip():
            QMessageBox.warning(self,"필수 입력","원인 태그와 확인된 사실을 입력하세요.");return
        try:
            self.db.add_mismatch_review(self.case_id,{"hypothesis_id":self.b_hyp.currentData(),
              "mismatch_type":self.b_type.currentText(),"cause_tag":self.b_tag.text().strip().upper(),
              "review_stage":self.b_stage.currentText(),"finding":self.b_finding.toPlainText().strip(),
              "corrective_action":self.b_action.text().strip(),"model_update_required":self.b_model.isChecked()})
            QMessageBox.information(self,"저장","Mismatch 역추적 기록을 저장했습니다.")
        except Exception as e:QMessageBox.critical(self,"저장 오류",str(e))

    def _save_causal(self):
        if not self._need_case():return
        try:
            inputs=self.cm_inputs.text().strip() or "{}";json.loads(inputs)
            self.db.add_causal_link(self.case_id,{"hypothesis_id":self.cm_hyp.currentData(),
              "physical_defect":self.cm_phys.text().strip(),"material_structure_change":self.cm_mat.text().strip(),
              "device_physics_effect":self.cm_dev.text().strip(),"electrical_impact":self.cm_elec.text().strip(),
              "causality_grade":self.cm_grade.currentText(),"conversion_equation":self.cm_eq.text().strip(),
              "conversion_inputs_json":inputs,"assumptions":self.cm_assume.text().strip(),"limitations":self.cm_limit.text().strip()})
            QMessageBox.information(self,"저장","4계층 인과 연결을 저장했습니다.")
        except Exception as e:QMessageBox.critical(self,"저장 오류",str(e))

    def _refresh_finish(self):
        if not self.case_id:
            self.finish_summary.setPlainText("활성 케이스가 없습니다. Step 1에서 케이스를 생성하거나 불러오세요.");return
        c=self.db.conn.execute("SELECT * FROM cases WHERE case_id=?",(self.case_id,)).fetchone()
        s=self.db.status_summary(self.case_id)
        lines=[f"케이스: {c['case_id']} — {c['title']}",f"제품/회로/영역: {c['product_family']} / {c['circuit_block']} / {c['domain_module']}",
          f"구조: {c['structure_name']} | 불량: {c['defect_family']} / {c['defect_mode']}","",
          "[진행 현황]",f"앞단 증거: {s['evidence']}건",f"가설: {s['hypotheses']}건",f"사전 고정 예측: {s['frozen']}건",
          f"TEM 분석 계획: {s['plans']}건",f"TEM Run: {s['runs']}건",f"검증 판정: {s['validations']}건",
          f"Mismatch 역추적: {s['backtracks']}건",f"인과 연결: {s['causal']}건","",
          "[검증 원칙]","- 핵심 예측 Mismatch는 보조 점수로 상쇄하지 않습니다.",
          "- Unverifiable은 Mismatch와 별도이며 자동 기각하지 않습니다.",
          "- 독립성 그룹은 증거 중복 확인용이며 단순 개수로 신뢰도를 올리지 않습니다.",
          "- 정상 Reference가 DRAFT이면 자동 정량 판정 기준으로 사용하지 않습니다.",
          "- 인과 등급은 엔지니어가 근거를 확인한 후 부여합니다."]
        self.finish_summary.setPlainText("\\n".join(lines))

    def _export(self):
        if not self._need_case():return
        try:
            md,js=self.db.export_case(self.case_id,self.out_dir)
            QMessageBox.information(self,"내보내기 완료",f"보고서를 저장했습니다.\\n\\nMarkdown:\\n{md}\\n\\nJSON:\\n{js}")
        except Exception as e:QMessageBox.critical(self,"내보내기 오류",str(e))

    def _add_table_row(self,t,values):
        r=t.rowCount();t.insertRow(r)
        for c,v in enumerate(values):
            item=QTableWidgetItem("" if v is None else str(v))
            item.setToolTip(item.text());t.setItem(r,c,item)

    def _need_case(self):
        if not self.case_id:
            QMessageBox.warning(self,"케이스 필요","먼저 Step 1에서 케이스를 생성하거나 선택하세요.");return False
        return True

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default="pfa_workbench_v4.db")
    ap.add_argument("--kb",default="pfa_kb_expanded.json")
    ap.add_argument("--out-dir",default="reports")
    args=ap.parse_args()
    app=QApplication(sys.argv); app.setFont(QFont("Malgun Gothic",10))
    win=PFAWindow(args.db,args.kb,args.out_dir);win.show()
    sys.exit(app.exec())

if __name__=="__main__": main()
