#!/usr/bin/env python3
"""
ssl_monitor.py — SSL/TLS Certificate Expiry Monitor
----------------------------------------------------
Checks a list of domains for certificate expiry and outputs a
colour-coded report to the terminal. Optionally exports to JSON or CSV.

Usage:
    python ssl_monitor.py                        # checks domains.txt
    python ssl_monitor.py -d example.com         # single domain
    python ssl_monitor.py -f my_domains.txt      # custom file
    python ssl_monitor.py --json report.json     # export JSON
    python ssl_monitor.py --csv  report.csv      # export CSV
    python ssl_monitor.py --warn-days 60         # custom warning threshold

Author: Vansh Shah
"""

import ssl
import socket
import json
import csv
import argparse
import sys
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


# ── Thresholds ────────────────────────────────────────────────────────────
DEFAULT_WARN_DAYS  = 30   # amber warning
DEFAULT_CRIT_DAYS  = 7    # red critical
DEFAULT_TIMEOUT    = 10   # seconds per connection
DEFAULT_PORT       = 443
MAX_WORKERS        = 20   # parallel checks


# ── Terminal colours (disabled automatically on Windows if not supported) ──
class Colour:
    try:
        import os
        _tty = os.isatty(sys.stdout.fileno())
    except Exception:
        _tty = False

    RED    = '\033[91m' if _tty else ''
    YELLOW = '\033[93m' if _tty else ''
    GREEN  = '\033[92m' if _tty else ''
    GREY   = '\033[90m' if _tty else ''
    BOLD   = '\033[1m'  if _tty else ''
    RESET  = '\033[0m'  if _tty else ''


# ── Core cert check ───────────────────────────────────────────────────────

def check_cert(domain: str, port: int = DEFAULT_PORT, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """
    Connect to domain:port, retrieve the TLS certificate, and return a
    result dict with expiry info and status.
    """
    result = {
        'domain':      domain,
        'port':        port,
        'status':      'unknown',
        'days_left':   None,
        'expiry_date': None,
        'issuer':      None,
        'subject':     None,
        'error':       None,
        'checked_at':  datetime.now(timezone.utc).isoformat(),
    }

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()

        # Parse expiry
        expiry_str  = cert.get('notAfter', '')
        expiry_date = datetime.strptime(expiry_str, '%b %d %H:%M:%S %Y %Z').replace(tzinfo=timezone.utc)
        days_left   = (expiry_date - datetime.now(timezone.utc)).days

        # Parse issuer / subject
        def dn_to_str(dn_tuples):
            return ', '.join(f'{k}={v}' for rdn in dn_tuples for k, v in rdn)

        result.update({
            'expiry_date': expiry_date.strftime('%Y-%m-%d'),
            'days_left':   days_left,
            'issuer':      dn_to_str(cert.get('issuer', [])),
            'subject':     dn_to_str(cert.get('subject', [])),
        })

    except ssl.SSLCertVerificationError as e:
        result['error']  = f'Certificate verification failed: {e.reason}'
        result['status'] = 'error'
        return result
    except ssl.SSLError as e:
        result['error']  = f'SSL error: {e}'
        result['status'] = 'error'
        return result
    except (socket.timeout, TimeoutError):
        result['error']  = f'Connection timed out after {timeout}s'
        result['status'] = 'error'
        return result
    except socket.gaierror:
        result['error']  = 'DNS resolution failed'
        result['status'] = 'error'
        return result
    except ConnectionRefusedError:
        result['error']  = f'Connection refused on port {port}'
        result['status'] = 'error'
        return result
    except Exception as e:
        result['error']  = str(e)
        result['status'] = 'error'
        return result

    # Assign status based on days remaining
    if days_left <= 0:
        result['status'] = 'expired'
    elif days_left <= DEFAULT_CRIT_DAYS:
        result['status'] = 'critical'
    elif days_left <= result.get('_warn_days', DEFAULT_WARN_DAYS):
        result['status'] = 'warning'
    else:
        result['status'] = 'ok'

    return result


# ── Batch runner ──────────────────────────────────────────────────────────

def run_checks(domains: list[str], warn_days: int = DEFAULT_WARN_DAYS,
               port: int = DEFAULT_PORT, timeout: int = DEFAULT_TIMEOUT) -> list[dict]:
    """Run cert checks in parallel and return sorted results."""
    results = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(check_cert, d.strip(), port, timeout): d
            for d in domains if d.strip() and not d.startswith('#')
        }
        for future in as_completed(futures):
            result = future.result()
            # Apply custom warn_days threshold
            if result['days_left'] is not None:
                if result['days_left'] <= 0:
                    result['status'] = 'expired'
                elif result['days_left'] <= DEFAULT_CRIT_DAYS:
                    result['status'] = 'critical'
                elif result['days_left'] <= warn_days:
                    result['status'] = 'warning'
                else:
                    result['status'] = 'ok'
            results.append(result)

    # Sort: errors first, then by days_left ascending
    def sort_key(r):
        if r['status'] == 'error':    return (-1, 0)
        if r['status'] == 'expired':  return (0,  0)
        if r['status'] == 'critical': return (1,  r['days_left'])
        if r['status'] == 'warning':  return (2,  r['days_left'])
        return (3, r['days_left'])

    return sorted(results, key=sort_key)


# ── Terminal output ───────────────────────────────────────────────────────

def status_colour(status: str) -> str:
    return {
        'expired':  Colour.RED,
        'critical': Colour.RED,
        'warning':  Colour.YELLOW,
        'ok':       Colour.GREEN,
        'error':    Colour.GREY,
        'unknown':  Colour.GREY,
    }.get(status, Colour.RESET)

def status_label(result: dict) -> str:
    s = result['status']
    if s == 'ok':       return f"OK          ({result['days_left']} days)"
    if s == 'warning':  return f"WARNING     ({result['days_left']} days)"
    if s == 'critical': return f"CRITICAL    ({result['days_left']} days)"
    if s == 'expired':  return  "EXPIRED"
    if s == 'error':    return f"ERROR       {result['error']}"
    return 'UNKNOWN'

def print_report(results: list[dict], warn_days: int) -> None:
    now   = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    total = len(results)
    ok       = sum(1 for r in results if r['status'] == 'ok')
    warnings = sum(1 for r in results if r['status'] == 'warning')
    critical = sum(1 for r in results if r['status'] in ('critical', 'expired'))
    errors   = sum(1 for r in results if r['status'] == 'error')

    print()
    print(f"{Colour.BOLD}SSL/TLS Certificate Monitor{Colour.RESET}  —  {now}")
    print(f"Warn threshold: {warn_days} days   Critical threshold: {DEFAULT_CRIT_DAYS} days")
    print('─' * 72)

    domain_w = max((len(r['domain']) for r in results), default=20) + 2

    for r in results:
        c     = status_colour(r['status'])
        label = status_label(r)
        expiry = r['expiry_date'] or '—'
        print(f"  {c}{r['domain']:<{domain_w}}{Colour.RESET}  {expiry}   {c}{label}{Colour.RESET}")

    print('─' * 72)
    print(
        f"  {Colour.BOLD}Total: {total}{Colour.RESET}  "
        f"{Colour.GREEN}OK: {ok}{Colour.RESET}  "
        f"{Colour.YELLOW}Warning: {warnings}{Colour.RESET}  "
        f"{Colour.RED}Critical/Expired: {critical}{Colour.RESET}  "
        f"{Colour.GREY}Error: {errors}{Colour.RESET}"
    )
    print()


# ── Export helpers ────────────────────────────────────────────────────────

def export_json(results: list[dict], path: str) -> None:
    with open(path, 'w') as f:
        json.dump({'generated_at': datetime.now(timezone.utc).isoformat(), 'results': results}, f, indent=2)
    print(f"JSON report saved to {path}")

def export_csv(results: list[dict], path: str) -> None:
    fields = ['domain', 'port', 'status', 'days_left', 'expiry_date', 'issuer', 'error', 'checked_at']
    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(results)
    print(f"CSV report saved to {path}")


# ── CLI ───────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(
        description='Check SSL/TLS certificate expiry for one or more domains.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python ssl_monitor.py
  python ssl_monitor.py -d google.com
  python ssl_monitor.py -f domains.txt --warn-days 60
  python ssl_monitor.py -f domains.txt --json report.json --csv report.csv
        """
    )
    p.add_argument('-d', '--domain',    help='Single domain to check')
    p.add_argument('-f', '--file',      default='domains.txt', help='File with one domain per line (default: domains.txt)')
    p.add_argument('-p', '--port',      type=int, default=DEFAULT_PORT, help=f'Port to connect on (default: {DEFAULT_PORT})')
    p.add_argument('-t', '--timeout',   type=int, default=DEFAULT_TIMEOUT, help=f'Connection timeout in seconds (default: {DEFAULT_TIMEOUT})')
    p.add_argument('--warn-days',       type=int, default=DEFAULT_WARN_DAYS, dest='warn_days', help=f'Days before expiry to warn (default: {DEFAULT_WARN_DAYS})')
    p.add_argument('--json',            metavar='FILE', help='Export results to JSON file')
    p.add_argument('--csv',             metavar='FILE', help='Export results to CSV file')
    return p.parse_args()


def main():
    args = parse_args()

    # Build domain list
    if args.domain:
        domains = [args.domain]
    else:
        fp = Path(args.file)
        if not fp.exists():
            print(f"Error: domain file '{args.file}' not found.")
            print("Create a 'domains.txt' file with one domain per line, or use -d <domain>.")
            sys.exit(1)
        domains = fp.read_text().splitlines()

    if not domains:
        print("No domains to check.")
        sys.exit(0)

    print(f"Checking {len([d for d in domains if d.strip() and not d.startswith('#')])} domain(s)…")

    results = run_checks(domains, warn_days=args.warn_days, port=args.port, timeout=args.timeout)

    print_report(results, warn_days=args.warn_days)

    if args.json: export_json(results, args.json)
    if args.csv:  export_csv(results, args.csv)

    # Exit with non-zero code if any certs are critical/expired (useful in CI)
    if any(r['status'] in ('critical', 'expired', 'error') for r in results):
        sys.exit(1)


if __name__ == '__main__':
    main()
