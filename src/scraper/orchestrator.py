"""One continuous collection loop: batch -> save -> report -> refresh feeds when low -> repeat."""
import socket
import subprocess
import sys
import time

import psycopg

from src.common.config import ROOT, get_db_settings
from src.common.helpers import collection_settings
from src.reporting.batch_report import write_batch_report, write_final_report
from src.scraper.progress import snapshot
from src.scraper.queue import create_batch, finalize_batch, log_event, prepare_queue, recover

LOCK_KEY = 727001


def _hms(sec):
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def internet_ok(host):
    try:
        socket.create_connection((host, 443), timeout=8).close()
        return True
    except OSError:
        return False


def wait_for_internet(host):
    while not internet_ok(host):
        print("\nNo internet connection. Waiting 30 s (progress is saved)...", flush=True)
        time.sleep(30)


def sleep_countdown(seconds, label):
    end = time.monotonic() + seconds
    while True:
        left = end - time.monotonic()
        if left <= 0:
            break
        print(f"\r{label} {_hms(left)}   ", end="", flush=True)
        time.sleep(min(10, left))
    print()


def refresh_feeds(cfg):
    from src.cli import _fetch_all
    from src.database.db import connect
    from src.reporting.feed_report import write_report
    with connect() as conn:
        results = _fetch_all(cfg, include_disabled=False, conn=conn)
    write_report(results, "discover")
    try:
        from src.rss.sitemaps import discover_all
        discover_all(cfg)
    except Exception as exc:
        print("sitemap discovery failed:", exc)
    return sum(r.get("new_entries") or 0 for r in results)


def _progress_line(conn, cfg, target, batch_id, claimed, t_start):
    s = snapshot(conn, cfg)
    done = conn.execute("SELECT count(*) FROM rss_entries WHERE batch_id=%s AND queue_status<>'processing'",
                        (batch_id,)).fetchone()[0]
    print(f"\rTarget {target:,} | Success {s['counted']:,} | Pending {s['pending']:,} | "
          f"Processing {s['processing']:,} | Failed {s['failed']:,} | "
          f"Dups {s['exact_dups'] + s['near_dups']:,} | Batch #{batch_id} {done}/{claimed} | "
          f"Elapsed {_hms(time.monotonic() - t_start)}   ", end="", flush=True)


def run_collection(cfg, target, max_batches, batch_size, refresh, wait):
    coll = collection_settings(cfg)
    lock = psycopg.connect(**get_db_settings(), autocommit=True, connect_timeout=10)
    if not lock.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,)).fetchone()[0]:
        print("Another scraper instance is already running. Stop it first.")
        return 1
    conn = psycopg.connect(**get_db_settings(), autocommit=True, connect_timeout=10)
    t_start = time.monotonic()
    batches_done, idle_refreshes, zero_progress, last_refresh = 0, 0, 0, None
    try:
        n, m = recover(conn)
        print(f"Resume check: {n} unfinished URLs returned to pending, {m} interrupted batches marked.")
        print("Queue preparation:", prepare_queue(cfg))
        while True:
            s = snapshot(conn, cfg)
            if s["counted"] >= target:
                print(f"\nTARGET REACHED: {s['counted']:,} counted successful articles in the database.")
                break
            if max_batches is not None and batches_done >= max_batches:
                print(f"\nStopped after {batches_done} batch(es) as requested.")
                break
            pending = s["pending"]
            due = last_refresh is None or time.monotonic() - last_refresh >= coll["refresh_interval_minutes"] * 60
            if refresh and pending < coll["refresh_when_pending_below"] and due:
                wait_for_internet(coll["connectivity_check_host"])
                print(f"\nRefreshing RSS feeds (pending was {pending})...")
                refresh_feeds(cfg)
                last_refresh = time.monotonic()
                prepare_queue(cfg)
                after = snapshot(conn, cfg)["pending"]
                idle_refreshes = idle_refreshes + 1 if after <= pending else 0
                log_event(conn, "INFO", "feed_refresh", f"pending {pending} -> {after}")
                pending = after
            if pending == 0:
                if not wait or not refresh:
                    print("\nQueue is empty. Stopping.")
                    break
                if idle_refreshes >= coll["max_idle_refreshes"]:
                    print(f"\nSHORTAGE: {idle_refreshes} feed refreshes in a row added no new URLs. "
                          f"Counted articles: {s['counted']:,} of {target:,}. Add more permitted feeds "
                          f"in config/feeds.yaml, then run the same command again.")
                    log_event(conn, "WARNING", "shortage", f"counted={s['counted']}")
                    break
                wait_left = max(10, coll["refresh_interval_minutes"] * 60 - (time.monotonic() - (last_refresh or 0)))
                sleep_countdown(wait_left, "Queue empty. Next feed refresh in")
                continue

            wait_for_internet(coll["connectivity_check_host"])
            batch_id, claimed = create_batch(conn, cfg, batch_size)
            if not batch_id:
                print("\nNothing could be claimed. Stopping.")
                break
            log_event(conn, "INFO", "batch_started", f"batch {batch_id}, {claimed} URLs")
            proc = subprocess.Popen([sys.executable, "-m", "src.scraper.run_batch", "--batch-id", str(batch_id)],
                                    cwd=str(ROOT))
            t0 = time.monotonic()
            status, note = "completed", "ok"
            try:
                while proc.poll() is None:
                    _progress_line(conn, cfg, target, batch_id, claimed, t_start)
                    if time.monotonic() - t0 > coll["batch_timeout_minutes"] * 60:
                        proc.terminate()
                        status, note = "failed", "batch timeout"
                        break
                    time.sleep(5)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                if proc.returncode not in (0, None) and status == "completed":
                    status, note = "failed", f"batch process exit code {proc.returncode}"
            except KeyboardInterrupt:
                proc.terminate()
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                finalize_batch(conn, cfg, batch_id, "interrupted", "stopped by user", burn_attempt=False)
                write_batch_report(cfg, batch_id, target)
                print("\nStopped by user. Progress is saved; run the same command to resume.")
                return 0
            stuck = finalize_batch(conn, cfg, batch_id, status, note, burn_attempt=True)
            _progress_line(conn, cfg, target, batch_id, claimed, t_start)
            print()
            files = write_batch_report(cfg, batch_id, target)
            print(f"Batch {batch_id} {status} ({note}); unfinished URLs: {stuck}. Report: {files[0]}")
            log_event(conn, "INFO", "batch_finished", f"batch {batch_id} {status}, stuck={stuck}")
            batches_done += 1
            zero_progress = zero_progress + 1 if claimed - stuck <= 0 else 0
            if zero_progress >= 3:
                print("Three batches in a row made no progress. Stopping; check data\\logs\\scrapy_batch_*.log")
                break
            time.sleep(coll["pause_between_batches_seconds"])
        files = write_final_report(cfg, target)
        print("Final report:", files[0])
        return 0
    finally:
        conn.close()
        lock.close()