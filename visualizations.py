"""Persistence for AI visualization requests and generated images."""
from __future__ import annotations

import json
from typing import Any

from core.database import execute, query_all, query_one


def create_request(user_id: int, product_id: int, options: dict[str, Any]) -> int:
    return execute("INSERT INTO ai_requests (user_id, product_id, status, options_json) VALUES (?,?,?,?)",
                   (user_id, product_id, "processing", json.dumps(options)))


def complete_request(request_id: int, analysis_json: str, duration_ms: int) -> None:
    execute("UPDATE ai_requests SET status='completed', analysis_json=?, duration_ms=?,"
            " completed_at=datetime('now') WHERE id=?", (analysis_json, duration_ms, request_id))


def fail_request(request_id: int, error: str, duration_ms: int) -> None:
    execute("UPDATE ai_requests SET status='failed', error=?, duration_ms=?, completed_at=datetime('now')"
            " WHERE id=?", (error[:500], duration_ms, request_id))


def set_selected(request_id: int, design_key: str) -> None:
    execute("UPDATE ai_requests SET selected_design=? WHERE id=?", (design_key, request_id))


def get_request(request_id: int) -> dict[str, Any] | None:
    return query_one("SELECT * FROM ai_requests WHERE id = ?", (request_id,))


def add_image(request_id: int, design_key: str, kind: str, path: str, match_score: float | None) -> int:
    return execute("INSERT INTO generated_images (request_id, design_key, kind, path, match_score) VALUES (?,?,?,?,?)",
                   (request_id, design_key, kind, path, match_score))


def get_images(request_id: int, kind: str | None = None, design_key: str | None = None) -> list[dict[str, Any]]:
    sql, params = "SELECT * FROM generated_images WHERE request_id = ?", [request_id]
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    if design_key:
        sql += " AND design_key = ?"
        params.append(design_key)
    return query_all(sql + " ORDER BY id", params)


def count_requests_today(user_id: int) -> int:
    row = query_one("SELECT COUNT(*) AS n FROM ai_requests WHERE user_id=? AND date(created_at)=date('now')", (user_id,))
    return int(row["n"]) if row else 0


def count_ai_renders_today(user_id: int) -> int:
    row = query_one("SELECT COUNT(*) AS n FROM generated_images g JOIN ai_requests r ON r.id = g.request_id"
                    " WHERE r.user_id=? AND g.kind='ai_render' AND date(g.created_at)=date('now')", (user_id,))
    return int(row["n"]) if row else 0


def user_history(user_id: int, limit: int = 30) -> list[dict[str, Any]]:
    return query_all(
        "SELECT r.*, p.name AS product_name, t.name AS design_name FROM ai_requests r"
        " JOIN products p ON p.id = r.product_id LEFT JOIN design_templates t ON t.key = r.selected_design"
        " WHERE r.user_id = ? AND r.status='completed' ORDER BY r.id DESC LIMIT ?", (user_id, limit))


def admin_requests(limit: int = 200) -> list[dict[str, Any]]:
    return query_all(
        "SELECT r.id, u.name AS customer, p.name AS product, r.status, r.selected_design, r.duration_ms,"
        " r.error, r.created_at FROM ai_requests r JOIN users u ON u.id = r.user_id"
        " JOIN products p ON p.id = r.product_id ORDER BY r.id DESC LIMIT ?", (limit,))


def analytics() -> dict[str, Any]:
    row = query_one(
        "SELECT COUNT(*) AS total, SUM(status='completed') AS ok, SUM(status='failed') AS failed,"
        " SUM(selected_design IS NOT NULL) AS selected, AVG(CASE WHEN status='completed' THEN duration_ms END) AS avg_ms"
        " FROM ai_requests") or {}
    cart = query_one("SELECT COUNT(*) AS n FROM order_items WHERE request_id IS NOT NULL") or {"n": 0}
    total, ok = int(row.get("total") or 0), int(row.get("ok") or 0)
    return {
        "total": total,
        "success_rate": (ok / total * 100) if total else 0.0,
        "selection_rate": (int(row.get("selected") or 0) / ok * 100) if ok else 0.0,
        "avg_seconds": (row.get("avg_ms") or 0) / 1000,
        "ordered_with_visualization": int(cart["n"]),
    }
