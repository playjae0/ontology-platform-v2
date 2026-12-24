# python make_newcp.py > 원본사본/tests/fixtures/fixtures/table_map/newcp.json
import json
c = lambda col, field, quote: {"col": col, "field": field, "quote": quote}
f = lambda name, role, **k: {"name": name, "role": role, "category": "", "attach_to_field": "", "attr_name": "",
                             "target_category": "", "target_layer": "", "optional": False, "contextual": False, **k}
b = lambda field, meaning, quote, ok="": {"field": field, "meaning": meaning, "quote": quote, "approve": ok}
SAME = "빈 칸은 윗행과 같다"
print(json.dumps({
    "columns": [c("A", "process_group", "공정구분"), c("B", "process_no", "공정번호"), c("C", "process_ref", "공정명"),
                c("D", "electrode_type", "극성"), c("E", "설비", "설비"), c("F", "관리항목", "관리항목"), c("G", "규격", "규격"),
                c("H", "측정방법", "측정방법"), c("I", "대응계획", "대응계획"), c("J", "context", "적용모델")],
    "unread": [{"col": "K", "state": "읽지 않음", "why": "개정일은 문서 이력"}],
    "blank": [b("process_group", "윗행과 같음", "조립", SAME), b("process_ref", "윗행과 같음", "노칭", SAME),
              b("설비", "있어야 하는데 없음", "노칭 프레스"), b("관리항목", "있어야 하는데 없음", "노칭 정밀도")],
    "multi": ["설비", "관리항목"], "context_key": "model",
    "fields": [f("설비", "entity", category="Unit"), f("관리항목", "entity", category="Property"),
               f("규격", "attribute", attach_to_field="관리항목", attr_name="spec", contextual=True, optional=True),
               f("측정방법", "attribute", attach_to_field="관리항목", optional=True),
               f("대응계획", "content", attach_to_field="관리항목", optional=True)],
    "edges": [{"from": "설비", "relation": "part_of", "to": "@process_ref", "optional": False},
              {"from": "설비", "relation": "has_property", "to": "관리항목", "optional": False}],
    "said": [], "fix": []}, ensure_ascii=False, indent=1))
