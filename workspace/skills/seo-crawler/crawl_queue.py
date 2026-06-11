"""
Crawl Queue Manager
Prevents simultaneous crawls on the same domain. Provides status messaging.

Usage:
    from crawl_queue import acquire_lock, release_lock, check_queue, estimate_time

    # Before crawling:
    lock = acquire_lock("example.com", crawl_type="audit", max_pages=500)
    if lock['locked']:
        print(lock['message'])  # "Hey, I'm running an audit on example.com right now..."
        return
    
    # After crawling:
    release_lock("example.com")
"""

import json, os, time
from datetime import datetime, timedelta

QUEUE_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'crawl-queue.json')

def _load_queue():
    if os.path.exists(QUEUE_PATH):
        try:
            with open(QUEUE_PATH, 'r') as f:
                return json.load(f)
        except:
            return {}
    return {}

def _save_queue(queue):
    os.makedirs(os.path.dirname(QUEUE_PATH), exist_ok=True)
    with open(QUEUE_PATH, 'w') as f:
        json.dump(queue, f, indent=2)

def estimate_time(max_pages, crawl_type="audit"):
    """Estimate crawl duration based on page count and type"""
    if crawl_type == "strip":
        return 10  # seconds - single page strip
    
    # Audit crawls: ~2-3 seconds per page (with delays)
    seconds = max_pages * 2.5
    
    if seconds < 60:
        return f"{int(seconds)} seconds"
    elif seconds < 3600:
        return f"{int(seconds / 60)} minutes"
    else:
        return f"{seconds / 3600:.1f} hours"

def check_queue(domain=None):
    """Check if any crawls are running. Returns status dict."""
    queue = _load_queue()
    
    # Clean up stale locks (older than 2 hours)
    now = time.time()
    stale = []
    for d, info in queue.items():
        if now - info.get('started_at', 0) > 7200:
            stale.append(d)
    for d in stale:
        del queue[d]
    if stale:
        _save_queue(queue)
    
    if domain:
        if domain in queue:
            info = queue[domain]
            elapsed = int(now - info.get('started_at', now))
            est_total = info.get('estimated_seconds', 0)
            remaining = max(0, est_total - elapsed)
            
            if remaining < 60:
                time_str = f"{int(remaining)} seconds"
            else:
                time_str = f"{int(remaining / 60)} minutes"
            
            return {
                'busy': True,
                'domain': domain,
                'crawl_type': info.get('crawl_type', 'unknown'),
                'started_by': info.get('started_by', 'unknown'),
                'max_pages': info.get('max_pages', 0),
                'elapsed_seconds': elapsed,
                'estimated_remaining': time_str,
                'message': f"Hey, I'm running a {info.get('crawl_type', 'crawl')} on {domain} right now. "
                          f"You're next in the queue. Approximately {time_str} remaining."
            }
        return {'busy': False, 'domain': domain}
    
    # Return all active crawls
    active = []
    for d, info in queue.items():
        elapsed = int(now - info.get('started_at', now))
        est_total = info.get('estimated_seconds', 0)
        remaining = max(0, est_total - elapsed)
        active.append({
            'domain': d,
            'crawl_type': info.get('crawl_type', 'unknown'),
            'started_by': info.get('started_by', 'unknown'),
            'elapsed_seconds': elapsed,
            'estimated_remaining': f"{int(remaining / 60)} min" if remaining >= 60 else f"{int(remaining)}s"
        })
    return {'active_crawls': active, 'count': len(active)}

def acquire_lock(domain, crawl_type="audit", max_pages=100, started_by="[REDACTED_NAME]"):
    """
    Try to acquire a crawl lock for a domain.
    Returns: {'locked': True, 'message': '...'} if domain is busy
             {'locked': False, 'acquired': True} if lock acquired successfully
    """
    queue = _load_queue()
    
    # Clean stale locks
    now = time.time()
    stale = [d for d, info in queue.items() if now - info.get('started_at', 0) > 7200]
    for d in stale:
        del queue[d]
    
    # Check if domain is already being crawled
    if domain in queue:
        status = check_queue(domain)
        return {
            'locked': True,
            'message': status.get('message', f'{domain} is currently being crawled.'),
            'estimated_remaining': status.get('estimated_remaining', 'unknown')
        }
    
    # Acquire lock
    estimated_seconds = max_pages * 2.5 if crawl_type == "audit" else 10
    queue[domain] = {
        'crawl_type': crawl_type,
        'max_pages': max_pages,
        'started_by': started_by,
        'started_at': now,
        'estimated_seconds': estimated_seconds
    }
    _save_queue(queue)
    
    return {
        'locked': False,
        'acquired': True,
        'estimated_time': estimate_time(max_pages, crawl_type)
    }

def release_lock(domain):
    """Release crawl lock for a domain"""
    queue = _load_queue()
    if domain in queue:
        del queue[domain]
        _save_queue(queue)
        return True
    return False

def update_progress(domain, pages_crawled, total_pages=None):
    """Update crawl progress for better time estimates"""
    queue = _load_queue()
    if domain in queue:
        queue[domain]['pages_crawled'] = pages_crawled
        if total_pages:
            queue[domain]['total_pages'] = total_pages
            # Recalculate estimate based on actual speed
            elapsed = time.time() - queue[domain].get('started_at', time.time())
            if pages_crawled > 0:
                per_page = elapsed / pages_crawled
                remaining_pages = total_pages - pages_crawled
                queue[domain]['estimated_seconds'] = elapsed + (remaining_pages * per_page)
        _save_queue(queue)


LOG_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'crawl-log.json')
DB_LOG_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'rankings.db')

def _ensure_user(username, display_name=None, source='unknown'):
    """Ensure user exists in crawl_users table, create if not"""
    import sqlite3
    try:
        db = sqlite3.connect(DB_LOG_PATH)
        existing = db.execute("SELECT id FROM crawl_users WHERE username=?", (username,)).fetchone()
        if not existing:
            db.execute("INSERT INTO crawl_users (username, display_name, source) VALUES (?, ?, ?)",
                (username, display_name or username, source))
            db.commit()
            print(f"New crawler user registered: {username}")
        return db.execute("SELECT id FROM crawl_users WHERE username=?", (username,)).fetchone()[0]
    except Exception as e:
        print(f"User tracking error: {e}")
        return None

def _ensure_client(domain):
    """Auto-create client if domain doesn't exist in clients table"""
    import sqlite3
    try:
        db = sqlite3.connect(DB_LOG_PATH)
        # Normalize domain - strip www
        clean_domain = domain.lower().replace('www.', '')
        
        # Check if client exists (match with or without www)
        existing = db.execute(
            "SELECT campaign_id, name FROM clients WHERE REPLACE(LOWER(domain), 'www.', '') = ? OR REPLACE(LOWER(domain), 'www.', '') = ?",
            (clean_domain, 'www.' + clean_domain)
        ).fetchone()
        
        if existing:
            return existing[0], existing[1], False  # campaign_id, name, is_new
        
        # Auto-generate a client name from domain
        name_parts = clean_domain.replace('.com', '').replace('.net', '').replace('.org', '').replace('.io', '')
        name_parts = name_parts.replace('-', ' ').replace('.', ' ').title()
        
        # Use a high campaign_id range for auto-created clients (9000000+)
        max_id = db.execute("SELECT COALESCE(MAX(campaign_id), 9000000) FROM clients WHERE campaign_id >= 9000000").fetchone()[0]
        new_id = max(max_id + 1, 9000001)
        
        db.execute(
            "INSERT INTO clients (campaign_id, name, domain, notes) VALUES (?, ?, ?, ?)",
            (new_id, f"{name_parts} (auto-created)", clean_domain, f"Auto-created from crawl request on {datetime.now().strftime('%Y-%m-%d')}. Needs manual review - update name, AA campaign ID, and other fields.")
        )
        db.commit()
        print(f"New client auto-created: {name_parts} (domain: {clean_domain}, id: {new_id})")
        return new_id, f"{name_parts} (auto-created)", True
    except Exception as e:
        print(f"Client auto-create error: {e}")
        return None, None, False

def log_crawl_to_db(domain, crawl_type, username, pages_requested=1, pages_crawled=0, source='unknown', duration_seconds=0):
    """Log crawl to DB history and update user stats"""
    import sqlite3
    try:
        db = sqlite3.connect(DB_LOG_PATH)
        user_id = _ensure_user(username, source=source)
        
        # Ensure client exists for this domain
        _ensure_client(domain)
        
        db.execute("""INSERT INTO crawl_history 
            (user_id, username, domain, crawl_type, pages_requested, pages_crawled, source, status, duration_seconds, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'completed', ?, CURRENT_TIMESTAMP)""",
            (user_id, username, domain, crawl_type, pages_requested, pages_crawled, source, duration_seconds))
        
        # Update user stats
        db.execute("""UPDATE crawl_users SET 
            total_crawls = total_crawls + 1,
            total_pages = total_pages + ?,
            last_active = CURRENT_TIMESTAMP
            WHERE username = ?""", (pages_crawled or pages_requested, username))
        
        db.commit()
    except Exception as e:
        print(f"DB logging error: {e}")

def log_crawl(domain, crawl_type, requested_by, pages=1, source="unknown"):
    """Log every crawl request for daily reporting"""
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    log = []
    if os.path.exists(LOG_PATH):
        try:
            with open(LOG_PATH, 'r') as f:
                log = json.load(f)
        except:
            log = []
    
    log.append({
        'domain': domain,
        'crawl_type': crawl_type,
        'requested_by': requested_by,
        'pages': pages,
        'source': source,
        'timestamp': datetime.now().isoformat()
    })
    
    with open(LOG_PATH, 'w') as f:
        json.dump(log, f, indent=2)

def daily_summary():
    """Generate daily crawl usage summary"""
    if not os.path.exists(LOG_PATH):
        return "No crawls logged today."
    
    with open(LOG_PATH, 'r') as f:
        log = json.load(f)
    
    today = datetime.now().strftime('%Y-%m-%d')
    today_entries = [e for e in log if e.get('timestamp', '').startswith(today)]
    
    if not today_entries:
        return "No crawls today."
    
    # Group by user
    by_user = {}
    for e in today_entries:
        user = e.get('requested_by', 'unknown')
        if user not in by_user:
            by_user[user] = []
        by_user[user].append(e)
    
    lines = [f"Crawl Activity Today ({today}): {len(today_entries)} total requests"]
    for user, entries in by_user.items():
        domains = set(e['domain'] for e in entries)
        total_pages = sum(e.get('pages', 1) for e in entries)
        types = set(e.get('crawl_type', '?') for e in entries)
        lines.append(f"  {user}: {len(entries)} crawls ({', '.join(types)}) across {len(domains)} domains, ~{total_pages} pages")
        for e in entries:
            lines.append(f"    - {e['domain']} ({e['crawl_type']}, {e.get('pages', '?')} pages, {e.get('source', '?')})")
    
    return '\n'.join(lines)


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == 'status':
            status = check_queue()
            if status['count'] == 0:
                print("No active crawls.")
            else:
                for c in status['active_crawls']:
                    print(f"  {c['domain']}: {c['crawl_type']} by {c['started_by']} ({c['estimated_remaining']} remaining)")
        elif cmd == 'check' and len(sys.argv) > 2:
            status = check_queue(sys.argv[2])
            if status.get('busy'):
                print(status['message'])
            else:
                print(f"{sys.argv[2]} is free.")
        elif cmd == 'release' and len(sys.argv) > 2:
            release_lock(sys.argv[2])
            print(f"Released lock for {sys.argv[2]}")
        elif cmd == 'summary':
            print(daily_summary())
        else:
            print("Usage: python crawl_queue.py status|check <domain>|release <domain>|summary")
