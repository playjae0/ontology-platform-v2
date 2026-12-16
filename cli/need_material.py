# -*- coding: utf-8 -*-
"""칸 0.3 곁 — **need 재료**(S2 화면화) — 묻는 자리가 need에 싣는 구조 재료를 만든다(값은 그 자리의 화면 줄 · core 값 그대로 · 새 계산 0).

화면(TTY)은 바꾸지 않는다 — 여기서 만든 dict는 `--io json` 통로의 need `material`로만 나간다(`_io.at`).
재료마다 `kind`가 화면 카드의 꼴을 가른다(platform/web): step(단계 막대) · cap(상한) · group(공정 그룹) · progress(판정 중간) ·
verdicts(쓰기 전 판정) · candidates(사람 후보) · nodes(문서 좌표) · roles(시트 역할) · deck(덱 구조) · lines(그 밖 — 화면 줄).
"""
from __future__ import annotations

#: 마지막 단계 머리 재료 — 단계 머리 뒤 묻는 자리가 따로인 곳(`ask_fn` — 좌표 · 사람 후보)이 need에 같은 막대를 싣는다
LAST = {}


def step(name, steps, order, detail="", why="", body=None, saved=False):
    """단계 머리 — 순서표 · 지금 단계 · 머리 줄 · 머리 아래 표."""
    LAST.clear()
    LAST.update({"kind": "step", "step": name, "steps": list(steps), "order": order, "total": len(steps), "detail": detail,
            "why": why, "body": [str(b) for b in body or []], "saved": bool(saved)})
    return dict(LAST)


def lines(title, rows):
    """그 밖 — 제목 한 줄 + 화면 줄(카드 본문)."""
    return {"kind": "lines", "title": title, "lines": [str(r) for r in rows or []]}


def choices(title, labels, rec=None):
    """번호 고르기(Enter = 추천 · 번호 · 직접은 글) — need 키워드(`material` · `options`)."""
    return {"material": {"kind": "choices", "title": title, "items": list(labels), "rec": rec},
            "options": [{"verb": "enter", "say": "", "label": "추천 그대로" if rec else "그대로(Enter)"},
                        {"verb": "num", "say": "{n}", "n": "int", "label": "번호"},
                        {"verb": "text", "say": "{text}", "text": "text", "label": "직접(이름)"}]}


def keys(title, pairs):
    """글쇠 하나 고르기 — `pairs` = ((글쇠, 이름), …) · need 키워드."""
    return {"material": {"kind": "keys", "title": title, "keys": [{"key": k, "label": v} for k, v in pairs]},
            "options": [{"verb": k, "say": k, "label": v} for k, v in pairs]}


def board(rows, recs, rec_line):
    """사람 후보 관문 — 이름 없는 대상 · 지난 기록 · 글쇠(c · q · n · s · d <번호>) · need 키워드."""
    items = [{"i": i, "name": it["name"], "belongs": it["소속"], "lost": it["소실"], "relations": it["관계"],
              "orphans": sum(it["고아"].values()), "chunks": len(it["청크"]), "rec": bool(it["rec"])} for i, it in enumerate(rows, 1)]
    return {"material": {"kind": "candidates", "rows": items, "records": [rec_line(i, r).strip() for i, r in enumerate(recs, 1)]},
            "options": [{"verb": "continue", "say": "c", "label": "계속"}, {"verb": "stop", "say": "q", "label": "멈춤"},
                        {"verb": "add", "say": "n {n}", "n": "int", "label": "노드 추가"},
                        {"verb": "same", "say": "s {n}", "n": "int", "label": "같은 것"},
                        {"verb": "drop", "say": "d {n}", "n": "int", "label": "기록 지우기"}]}


def coord(nodes, sug, part, none):
    """문서 좌표 — 골격 노드 나무(이름 · 위) · 제안 · 글쇠(Enter = 제안 수락 · 이름 · 없음) · need 키워드."""
    tree = [{"name": n["canonical"], "parent": n.get("parent"), "depth": n.get("depth")} for n in nodes]
    opts = [{"verb": "enter", "say": "", "label": f"제안 수락 — {sug}" if sug else "없음(Enter)"},
            {"verb": "node", "say": "{text}", "text": "text", "label": "이 노드"}]
    if sug:
        opts.append({"verb": "none", "say": none[1], "label": "없음"})
    return {"material": {"kind": "nodes", "nodes": tree, "suggest": sug, "part": part}, "options": opts}


def roles(rows, known, pend):
    """시트 역할 — 시트마다 번호 · 이름 · 행 · 열 · 상태 · 머리 · 제안 · 기록 · 미결 · 글쇠(Enter = 제안 · 번호:역할 · q) · need 키워드."""
    from parser.form import SHEET_ROLES
    sheets = [{"no": r["no"], "name": r["name"], "rows": r.get("rows"), "cols": r.get("cols"), "state": r.get("state", "visible"),
               "head": r.get("head"), "suggest": r.get("suggest"), "role": (known or {}).get(r["name"]),
               "pending": r["name"] in (pend or ())} for r in rows]
    return {"material": {"kind": "roles", "sheets": sheets, "roles": list(SHEET_ROLES)},
            "options": [{"verb": "enter", "say": "", "label": "제안대로(미결만)"},
                        {"verb": "set", "say": "{text}", "text": "text", "label": "번호:역할"},
                        {"verb": "stop", "say": "q", "label": "중단"}]}


def deck(table):
    """덱 구조 — 슬라이드 표(화면 표 그대로) · 글쇠(c · q · 고침 글) · need 키워드."""
    return {"material": {"kind": "deck", "rows": [{k: v for k, v in r.items() if isinstance(v, (str, int, float, bool, list, type(None)))}
                                                  for r in table or []]},
            "options": [{"verb": "continue", "say": "c", "label": "계속"}, {"verb": "stop", "say": "q", "label": "멈춤"},
                        {"verb": "fix", "say": "{text}", "text": "text", "label": "고침(<슬라이드> 제목|이어짐|공정 …)"}]}


def yn(title, facts, yes, no):
    """예/아니오 한 자리(등록 · 준비) — 제목 + 화면 줄 + 두 답에 그 자리의 뜻(라벨) · need 키워드."""
    return {"material": lines(title, facts), "options": [{"verb": "yes", "say": "y", "label": yes}, {"verb": "no", "say": "n", "label": no}]}


def question(i, q, imp, opts, understanding=None):
    """문답 질문 하나 — 질문 · 중요도 · 번호 선택지 · 이해 요약 · 글쇠(번호 · 빈 줄=건너뜀 · 진행 · 문장) · need 키워드."""
    return {"material": {"kind": "question", "no": i, "q": q, "importance": imp, "choices": list(opts or []),
                         "understanding": understanding},
            "options": [*({"verb": f"o{k}", "say": str(k), "label": f"{k}) {o}"} for k, o in enumerate(opts or [], 1)),
                        {"verb": "skip", "say": "", "label": "건너뜀"}, {"verb": "go", "say": "진행", "label": "진행(문답 끝)"},
                        {"verb": "text", "say": "{text}", "text": "text", "label": "문장으로 답"}]}


def extra():
    """문답 라운드 끝 — 교정/추가 한 줄(빈 줄 · 진행 · 문장) · need 키워드."""
    return {"material": lines("라운드 끝 — 교정 · 추가 한 줄", ["매칭은 표를 보고 문장으로 — 예: 공정구분은 F열 · 측정방법은 이 양식에 없음",
                                                       "빈 줄 = 없음(다음 라운드) · 진행 = 문답 끝"]),
            "options": [{"verb": "none", "say": "", "label": "없음"}, {"verb": "go", "say": "진행", "label": "진행(문답 끝)"},
                        {"verb": "text", "say": "{text}", "text": "text", "label": "교정·추가 문장"}]}


def decisions(ds, retry=False):
    """확정 요약 — 항목(주제 · 결정 · 까닭 · 라운드) · 글쇠(Y · 수정 <번호> · 추가 <문장> · 문답 길이면 n=다시 1회) · need 키워드."""
    return {"material": {"kind": "decisions", "items": [{"topic": d.get("topic", ""), "decision": d.get("decision", ""),
                                                         "reason": d.get("reason", ""), "round": d.get("round")} for d in ds]},
            "options": [{"verb": "yes", "say": "", "label": "맞다 — 생성으로"},
                        {"verb": "fix", "say": "수정 {n}", "n": "int", "label": "수정(번호)"},
                        {"verb": "add", "say": "추가 {text}", "text": "text", "label": "추가(문장)"},
                        *([{"verb": "retry", "say": "n", "label": "요약 다시(1회)"}] if retry else [])]}


def colmap(m, tag, says):
    """변형 등록 컬럼 대응표(B250 · B251) — 이번 문서(시트 · 헤더 · 데이터 행 · 컬럼과 표본) · 헤더 후보 · 대응 줄(기존 컬럼 · 역할 · 이번 컬럼 ·
    근거 · 확신 · 꼬리표 · 표본 · 까닭 · 주의) · 안 읽음 · 문서 정보 칸 · 글쇠(Enter = 확정 · 고칠 줄 · n) · need 키워드. 값은 화면 줄과 같은 대응표 그대로."""
    rows = [{"i": i, "field": r.get("field"), "old": r["기존 헤더"], "role": says(r), "new": r["이번 헤더"], "by": r["근거"], "conf": r["확신"],
             "tag": tag(r).strip(), "old_vals": list(r.get("기존 값") or [])[:3], "why": r.get("까닭"), "warn": r.get("주의"), "drop": r.get("버림"),
             "definition": r.get("정의")} for i, r in enumerate(m["rows"], 1)]
    return {"material": {"kind": "colmap", "work": m["work"], "old_type": m["기존"], "sheet": m["시트"], "header_row": m["header_row"],
                         "data_start_row": m["data_start_row"], "header_check": bool(m["헤더 확인"]), "header_human": bool(m.get("헤더 사람")),
                         "heads": [{"name": h, "vals": list(v or [])[:3]} for h, v in m["이번 헤더"].items()],
                         "candidates": [list(c) if isinstance(c, (list, tuple)) else c for c in (m.get("후보") or [])],
                         "candidate_rows": {str(k): v for k, v in (m.get("줄") or {}).items()},
                         "rows": rows, "extra": [e["헤더"] for e in m["extra"]],
                         "cells": [{"key": k, "old": c["기존"], "new": c["이번"]} for k, c in m["cells"].items()]},
            "options": [{"verb": "enter", "say": "", "label": "이대로 확정"},
                        {"verb": "fix", "say": "{text}", "text": "text", "label": "고칠 줄(3=공정명 · 5=없음 · 가=4 · 헤더=4 · 데이터=5)"},
                        {"verb": "no", "say": "n", "label": "다른 종류의 문서"}]}
