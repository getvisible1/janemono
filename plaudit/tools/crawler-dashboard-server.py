"""
Crawler Dashboard API Server
Run: python tools/crawler-dashboard-server.py
Opens at http://localhost:8378
"""

import http.server
import json
import sqlite3
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
from datetime import datetime
from urllib.parse import urlparse

PORT = 8378
DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'rankings.db')
QUEUE_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'crawl-queue.json')
DASHBOARD_PATH = os.path.join(os.path.dirname(__file__), 'crawler-dashboard.html')

class DashboardHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlparse(self.path).path
        
        if path == '/' or path == '/dashboard':
            self.serve_file(DASHBOARD_PATH, 'text/html')
        elif path == '/api/crawl-queue':
            self.serve_queue()
        elif path == '/api/crawl-history':
            self.serve_history()
        elif path == '/api/crawl-users':
            self.serve_users()
        elif path == '/api/crawl-stats':
            self.serve_stats()
        elif path == '/api/skill-registry':
            self.serve_skill_registry()
        elif path == '/api/skill-changelog':
            self.serve_skill_changelog()
        else:
            self.send_error(404)
    
    def serve_file(self, path, content_type):
        try:
            with open(path, 'rb') as f:
                data = f.read()
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(data)
        except FileNotFoundError:
            self.send_error(404)
    
    def serve_json(self, data):
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def serve_queue(self):
        active = []
        if os.path.exists(QUEUE_PATH):
            try:
                import time
                with open(QUEUE_PATH, 'r') as f:
                    queue = json.load(f)
                now = time.time()
                for domain, info in queue.items():
                    elapsed = int(now - info.get('started_at', now))
                    est = info.get('estimated_seconds', 0)
                    remaining = max(0, est - elapsed)
                    rem_str = f"{int(remaining/60)}m" if remaining >= 60 else f"{int(remaining)}s"
                    active.append({
                        'domain': domain,
                        'crawl_type': info.get('crawl_type', '?'),
                        'started_by': info.get('started_by', '?'),
                        'remaining': rem_str
                    })
            except:
                pass
        self.serve_json({'active': active})
    
    def serve_history(self):
        try:
            db = sqlite3.connect(DB_PATH)
            rows = db.execute("""SELECT username, domain, crawl_type, pages_requested, pages_crawled, started_at, status
                FROM crawl_history ORDER BY started_at DESC LIMIT 50""").fetchall()
            history = [{'username': r[0], 'domain': r[1], 'crawl_type': r[2], 
                       'pages_requested': r[3], 'pages_crawled': r[4], 
                       'started_at': r[5], 'status': r[6]} for r in rows]
            self.serve_json(history)
        except Exception as e:
            self.serve_json([])
    
    def serve_users(self):
        try:
            db = sqlite3.connect(DB_PATH)
            rows = db.execute("""SELECT display_name, total_crawls, total_pages, last_active
                FROM crawl_users ORDER BY total_crawls DESC""").fetchall()
            users = [{'display_name': r[0], 'total_crawls': r[1], 
                      'total_pages': r[2], 'last_active': r[3]} for r in rows]
            self.serve_json(users)
        except:
            self.serve_json([])
    
    def serve_stats(self):
        try:
            db = sqlite3.connect(DB_PATH)
            today = datetime.now().strftime('%Y-%m-%d')
            today_crawls = db.execute("SELECT COUNT(*) FROM crawl_history WHERE started_at LIKE ?", (f'{today}%',)).fetchone()[0]
            today_pages = db.execute("SELECT COALESCE(SUM(pages_crawled), 0) FROM crawl_history WHERE started_at LIKE ?", (f'{today}%',)).fetchone()[0]
            total_crawls = db.execute("SELECT COUNT(*) FROM crawl_history").fetchone()[0]
            unique_users = db.execute("SELECT COUNT(*) FROM crawl_users WHERE total_crawls > 0").fetchone()[0]
            self.serve_json({
                'today_crawls': today_crawls,
                'today_pages': today_pages,
                'total_crawls': total_crawls,
                'unique_users': unique_users
            })
        except:
            self.serve_json({'today_crawls': 0, 'today_pages': 0, 'total_crawls': 0, 'unique_users': 0})
    
    def serve_skill_registry(self):
        try:
            db = sqlite3.connect(DB_PATH)
            rows = db.execute("""SELECT skill_name, current_version, last_updated, status, description, audit_phase
                FROM skill_registry ORDER BY last_updated DESC""").fetchall()
            skills = [{'name': r[0], 'version': r[1], 'last_updated': r[2],
                       'status': r[3], 'description': r[4] or '', 'audit_phase': r[5] or ''} for r in rows]
            self.serve_json(skills)
        except:
            self.serve_json([])
    
    def serve_skill_changelog(self):
        try:
            db = sqlite3.connect(DB_PATH)
            rows = db.execute("""SELECT skill_name, version, change_date, change_description, changed_by
                FROM skill_changelog ORDER BY change_date DESC LIMIT 50""").fetchall()
            changes = [{'name': r[0], 'version': r[1], 'date': r[2],
                       'description': r[3] or '', 'changed_by': r[4] or ''} for r in rows]
            self.serve_json(changes)
        except:
            self.serve_json([])
    
    def log_message(self, format, *args):
        pass  # Suppress request logs

if __name__ == '__main__':
    server = http.server.HTTPServer(('127.0.0.1', PORT), DashboardHandler)
    print(f"Crawler Dashboard running at http://localhost:{PORT}")
    server.serve_forever()
