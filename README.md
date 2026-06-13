# SSL/TLS Certificate Monitor

A tool for checking SSL/TLS certificate expiry across multiple domains. Comes with both a **desktop GUI** and a **command-line interface** — same core logic, two ways to run it.

No external dependencies. Uses Python's standard library only.

---

## Running the GUI

```bash
python gui.py
```

The GUI lets you:
- Type or paste domains directly, or load a `.txt` file
- Adjust warning threshold, port, and timeout
- See colour-coded results in a sortable table (green / amber / red)
- Click any row to see full certificate details (issuer, subject, expiry)
- Export results to JSON or CSV with one click

![GUI screenshot](screenshot.png)

---

## Running the CLI

```bash
# Check all domains in domains.txt
python ssl_monitor.py

# Check a single domain
python ssl_monitor.py -d example.com

# Custom domain file, 60-day warning, export both formats
python ssl_monitor.py -f domains.txt --warn-days 60 --json report.json --csv report.csv
```

### CLI output

```
SSL/TLS Certificate Monitor  —  2026-06-12 09:41:00
Warn threshold: 30 days   Critical threshold: 7 days
────────────────────────────────────────────────────────────────────────
  google.com          2026-08-20   OK          (69 days)
  github.com          2026-07-15   OK          (33 days)
  expiring-soon.io    2026-06-18   WARNING     (18 days)
  critical-cert.com   2026-06-14   CRITICAL    (2 days)
  broken-dns.xyz      —            ERROR       DNS resolution failed
────────────────────────────────────────────────────────────────────────
  Total: 5  OK: 2  Warning: 1  Critical/Expired: 1  Error: 1
```

---

## Requirements

- Python 3.10+
- No pip installs needed — uses only `ssl`, `socket`, `tkinter`, and other stdlib modules

> `tkinter` is included with most Python installers. If you get a `ModuleNotFoundError`,
> reinstall Python and ensure the "tcl/tk" option is checked during setup.

---

## Domain file format

```
# Lines starting with # are ignored
google.com
github.com
your-client-domain.com.au
```

---

## Scheduling (CLI only)

```bash
# Run every morning at 8am and save a JSON report
0 8 * * * python3 /path/to/ssl_monitor.py -f domains.txt --json /var/log/ssl_report.json
```

## Exit codes (CLI only)

| Code | Meaning |
|------|---------|
| `0`  | All certs OK or warning only |
| `1`  | One or more certs critical, expired, or errored |

---

## Background

Expired SSL/TLS certificates are one of the most common and avoidable causes of outages in production banking environments. This tool was built to make monitoring faster and scriptable — replacing a manual, domain-by-domain check with a single command or a one-click GUI scan.

---

Built by [Vansh Shah](https://github.com/Vansh-Shah)


A lightweight command-line tool that checks SSL/TLS certificate expiry dates across multiple domains — built out of a real need in a banking support environment where expired certs take down client-facing services.

## Features

- Checks any number of domains in parallel
- Colour-coded terminal output (OK / Warning / Critical / Expired / Error)
- Configurable warning thresholds
- Exports to JSON or CSV for reporting or integration with other tools
- Non-zero exit code when certs are critical or expired (useful in CI pipelines)
- No external dependencies — uses Python's standard library only

## Requirements

- Python 3.10+
- No pip installs needed

## Usage

```bash
# Check all domains in domains.txt
python ssl_monitor.py

# Check a single domain
python ssl_monitor.py -d example.com

# Use a custom domain file
python ssl_monitor.py -f my_domains.txt

# Warn 60 days before expiry instead of the default 30
python ssl_monitor.py --warn-days 60

# Export to JSON and CSV
python ssl_monitor.py --json report.json --csv report.csv

# All options combined
python ssl_monitor.py -f domains.txt --warn-days 60 --json out.json --csv out.csv
```

## Domain file format

Create a `domains.txt` file with one domain per line:

```
# Lines starting with # are ignored
google.com
github.com
yourdomain.com
```

## Output example

```
SSL/TLS Certificate Monitor  —  2026-06-12 09:41:00
Warn threshold: 30 days   Critical threshold: 7 days
────────────────────────────────────────────────────────────────────────
  google.com        2026-08-20   OK          (69 days)
  github.com        2026-07-15   OK          (33 days)
  expiring-soon.io  2026-06-18   WARNING     (6 days)
  expired-site.com  2026-06-10   CRITICAL    (2 days)
  broken-dns.xyz    —            ERROR       DNS resolution failed
────────────────────────────────────────────────────────────────────────
  Total: 5  OK: 2  Warning: 1  Critical/Expired: 1  Error: 1
```

## Exit codes

| Code | Meaning |
|------|---------|
| `0`  | All certs OK or warning only |
| `1`  | One or more certs critical, expired, or errored |

This makes it easy to plug into a cron job or CI pipeline and alert on failure.

## Scheduling (optional)

To run automatically every day on Linux/macOS, add to cron:

```bash
# Run every day at 8am, save output to a log file
0 8 * * * /usr/bin/python3 /path/to/ssl_monitor.py -f /path/to/domains.txt --json /path/to/report.json
```

On Windows, use Task Scheduler pointing to `python ssl_monitor.py`.

## Background

Expired SSL/TLS certificates are one of the most common and avoidable causes of outages in production banking environments. This tool was built to make the monitoring process faster and scriptable — replacing a manual, domain-by-domain check with a single command that covers an entire environment.

---

Built by [Vansh Shah](https://github.com/Vansh-Shah)
