from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from core.db import init_db, list_projects, list_tasks, add_task, list_approvals

HOST, PORT = "127.0.0.1", 8765

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload, content_type="application/json; charset=utf-8"):
        body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"status": "ok", "service": "TAYR DIGITAL CORE"})
        if self.path == "/api/projects":
            return self._send(200, list_projects())
        if self.path == "/api/tasks":
            return self._send(200, list_tasks())
        if self.path == "/api/approvals":
            return self._send(200, list_approvals())
        if self.path == "/":
            html = """<!doctype html><html lang='ar' dir='rtl'><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>TAYR DIGITAL</title><style>body{font-family:Arial;max-width:850px;margin:35px auto;padding:0 16px;background:#101827;color:#f3f4f6}section{background:#1e293b;padding:18px;border-radius:12px;margin:12px 0}a{color:#93c5fd}code{color:#a7f3d0}</style><h1>TAYR DIGITAL</h1><p>مركز إدارة المشاريع — نسخة أولية محلية</p><section><h3>حالة النظام</h3><p>الخدمة تعمل. <a href='/health'>فحص الصحة</a></p></section><section><h3>المشاريع</h3><p><a href='/api/projects'>عرض المشاريع المسجلة</a></p></section><section><h3>المهام</h3><p><a href='/api/tasks'>عرض المهام</a></p></section><section><h3>الموافقات</h3><p><a href='/api/approvals'>عرض الموافقات</a></p></section><small>لا تستخدم هذه النسخة على الإنترنت العام.</small></html>"""
            return self._send(200, html, "text/html; charset=utf-8")
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/api/tasks":
            return self._send(404, {"error": "not_found"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > 4096:
                return self._send(413, {"error": "payload_too_large"})
            data = json.loads(self.rfile.read(size) or b"{}")
            task_id = add_task(str(data.get("title", "")), data.get("project_code"))
            return self._send(201, {"id": task_id, "status": "created"})
        except (ValueError, json.JSONDecodeError) as exc:
            return self._send(400, {"error": str(exc)})

if __name__ == "__main__":
    init_db()
    print(f"TAYR DIGITAL CORE running at http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
