#!/usr/bin/env python3
"""
gui.py — SSL/TLS Certificate Monitor — Desktop GUI
---------------------------------------------------
Dark-mode desktop GUI matching the vanshshah.dev portfolio aesthetic.
Domain list supports add / edit (double-click) / remove / reorder.
Uses only Python's standard library (tkinter + ssl + socket).

Run with:
    python gui.py
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
from datetime import datetime
from pathlib import Path

from ssl_monitor import (
    run_checks, export_json, export_csv,
    DEFAULT_WARN_DAYS, DEFAULT_PORT, DEFAULT_TIMEOUT,
)

# ── Design tokens ─────────────────────────────────────────────────────────

C = {
    'bg':       '#0D0D0C',
    'nav':      '#0D0D0C',
    'surface':  '#111110',
    'surface2': '#191918',
    'rule':     '#1E1E1C',
    'ink':      '#F0F0EE',
    'mid':      '#999896',
    'body':     '#C0C0BC',
    'foot':     '#3A3A38',
    'accent':   '#5B8EFF',
    'abg':      '#0F1A33',
    'pillt':    '#A8A8A4',
    'ok':       '#22C55E',
    'warning':  '#F59E0B',
    'critical': '#EF4444',
    'error':    '#6B7280',
}

STATUS_COLOR = {
    'ok':      C['ok'],
    'warning': C['warning'],
    'critical':C['critical'],
    'expired': C['critical'],
    'error':   C['error'],
    'unknown': C['mid'],
}
STATUS_LABEL = {
    'ok':      'OK',
    'warning': 'WARNING',
    'critical':'CRITICAL',
    'expired': 'EXPIRED',
    'error':   'ERROR',
    'unknown': '—',
}

F = {
    'title':   ('Helvetica Neue', 14, 'bold'),
    'heading': ('Helvetica Neue', 11, 'bold'),
    'body':    ('Helvetica Neue', 11),
    'small':   ('Helvetica Neue', 9),
    'mono':    ('Menlo', 10),
    'stat':    ('Helvetica Neue', 20, 'bold'),
}

DEFAULT_DOMAINS = ['google.com', 'github.com', 'python.org']


# ── Helpers ───────────────────────────────────────────────────────────────

def frame(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or C['bg'], **kw)

def label(parent, text='', font=None, fg=None, bg=None, **kw):
    return tk.Label(parent, text=text,
                    font=font or F['body'],
                    fg=fg or C['ink'],
                    bg=bg or C['bg'], **kw)

def rule(parent):
    tk.Frame(parent, bg=C['rule'], height=1).pack(fill='x')

def vline(parent):
    tk.Frame(parent, bg=C['rule'], width=1).pack(side='left', fill='y')

def section_tag(parent, text, bg=None):
    l = label(parent, text=text.upper(), font=F['small'],
              fg=C['mid'], bg=bg or C['surface'])
    l.pack(anchor='w', padx=20, pady=(18, 8))
    return l

def ghost_btn(parent, text, cmd, fg=None):
    return tk.Button(
        parent, text=text, font=F['small'],
        bg=C['surface2'], fg=fg or C['mid'],
        activebackground=C['rule'],
        activeforeground=C['ink'],
        relief='flat', bd=0, cursor='hand2',
        padx=10, pady=5,
        command=cmd,
    )

def accent_btn(parent, text, cmd, width=None):
    kw = {'width': width} if width else {}
    return tk.Button(
        parent, text=text, font=F['heading'],
        bg=C['accent'], fg='#ffffff',
        activebackground='#4a7aee', activeforeground='#ffffff',
        relief='flat', bd=0, cursor='hand2',
        pady=10, **kw,
        command=cmd,
    )


# ── Domain entry dialog ───────────────────────────────────────────────────

class DomainDialog(tk.Toplevel):
    """Small modal for adding or editing a domain."""

    def __init__(self, parent, initial='', title='Add Domain'):
        super().__init__(parent)
        self.result = None
        self.title(title)
        self.resizable(False, False)
        self.configure(bg=C['surface'])
        self.transient(parent)
        self.grab_set()

        # Content
        frame(self, bg=C['surface'], height=1).pack(fill='x')  # top border colour

        inner = frame(self, bg=C['surface'])
        inner.pack(padx=24, pady=(20, 0), fill='x')

        label(inner, text='Domain', font=F['small'], fg=C['mid'],
              bg=C['surface']).pack(anchor='w', pady=(0, 6))

        self.entry = tk.Entry(
            inner, font=F['mono'],
            bg=C['surface2'], fg=C['ink'],
            insertbackground=C['ink'],
            relief='flat', bd=0, width=34,
            highlightthickness=1,
            highlightbackground=C['rule'],
            highlightcolor=C['accent'],
        )
        self.entry.pack(fill='x', ipady=8, padx=1)
        self.entry.insert(0, initial)
        self.entry.select_range(0, 'end')
        self.entry.focus_set()

        label(inner, text='e.g.  example.com  or  example.com:8443',
              font=F['small'], fg=C['foot'], bg=C['surface']).pack(anchor='w', pady=(5, 0))

        # Buttons
        btn_row = frame(self, bg=C['surface'])
        btn_row.pack(padx=24, pady=16, fill='x')

        ghost_btn(btn_row, 'Cancel', self.destroy).pack(side='right', padx=(6, 0))
        accent_btn(btn_row, 'Save', self._save).pack(side='right')

        self.entry.bind('<Return>', lambda e: self._save())
        self.entry.bind('<Escape>', lambda e: self.destroy())

        # Centre over parent
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width()  - self.winfo_width())  // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_height()) // 2
        self.geometry(f'+{x}+{y}')

    def _save(self):
        val = self.entry.get().strip()
        # Strip protocol if pasted with https://
        val = val.replace('https://', '').replace('http://', '').rstrip('/')
        if not val:
            self.entry.configure(highlightbackground=C['critical'])
            return
        self.result = val
        self.destroy()


# ── Domain list widget ────────────────────────────────────────────────────

class DomainList(tk.Frame):
    """
    Managed list of domains with add / edit / remove / reorder.
    Replaces the plain Text widget.
    """

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=C['surface'], **kw)
        self._build()

    def _build(self):
        # Scrollable listbox
        list_wrap = frame(self, bg=C['surface2'])
        list_wrap.pack(fill='both', expand=True, padx=20)

        sb = ttk.Scrollbar(list_wrap, orient='vertical', style='Vertical.TScrollbar')
        self.lb = tk.Listbox(
            list_wrap,
            font=F['mono'],
            bg=C['surface2'], fg=C['ink'],
            selectbackground=C['accent'],
            selectforeground='#ffffff',
            activestyle='none',
            relief='flat', bd=0,
            highlightthickness=1,
            highlightbackground=C['rule'],
            highlightcolor=C['accent'],
            yscrollcommand=sb.set,
            height=10,
        )
        sb.configure(command=self.lb.yview)
        self.lb.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')

        # Inline edit on double-click
        self.lb.bind('<Double-Button-1>', lambda e: self._edit())
        # Delete key removes
        self.lb.bind('<Delete>',          lambda e: self._remove())
        self.lb.bind('<BackSpace>',       lambda e: self._remove())

        # Toolbar
        toolbar = frame(self, bg=C['surface'])
        toolbar.pack(fill='x', padx=20, pady=(8, 0))

        ghost_btn(toolbar, '+ Add',    self._add).pack(side='left')
        ghost_btn(toolbar, 'Edit',     self._edit).pack(side='left', padx=(5, 0))
        ghost_btn(toolbar, 'Remove',   self._remove, fg=C['critical']).pack(side='left', padx=(5, 0))

        # Reorder arrows on the right
        ghost_btn(toolbar, '↑', self._move_up).pack(side='right')
        ghost_btn(toolbar, '↓', self._move_down).pack(side='right', padx=(0, 5))

        # Load / Save row
        file_row = frame(self, bg=C['surface'])
        file_row.pack(fill='x', padx=20, pady=(6, 0))
        ghost_btn(file_row, 'Load file',  self._load_file).pack(side='left')
        ghost_btn(file_row, 'Save list',  self._save_file).pack(side='left', padx=(5, 0))
        ghost_btn(file_row, 'Clear all',  self._clear).pack(side='left', padx=(5, 0))

        # Count label
        self.count_lbl = label(file_row, text='', font=F['small'],
                                fg=C['foot'], bg=C['surface'])
        self.count_lbl.pack(side='right')

        # Seed defaults
        for d in DEFAULT_DOMAINS:
            self.lb.insert('end', d)
        self._update_count()

    # ── Internal helpers ──────────────────────────────────────────────────

    def _update_count(self):
        n = self.lb.size()
        self.count_lbl.configure(text=f'{n} domain{"s" if n != 1 else ""}')

    def _selected_idx(self):
        sel = self.lb.curselection()
        return sel[0] if sel else None

    # ── Public API ────────────────────────────────────────────────────────

    def get_domains(self):
        return list(self.lb.get(0, 'end'))

    def set_domains(self, domains):
        self.lb.delete(0, 'end')
        for d in domains:
            d = d.strip()
            if d and not d.startswith('#'):
                self.lb.insert('end', d)
        self._update_count()

    # ── Actions ───────────────────────────────────────────────────────────

    def _add(self):
        dlg = DomainDialog(self.winfo_toplevel(), title='Add Domain')
        self.wait_window(dlg)
        if dlg.result:
            # Avoid duplicates
            existing = self.lb.get(0, 'end')
            if dlg.result in existing:
                messagebox.showinfo('Already exists',
                                     f'{dlg.result} is already in the list.')
                return
            self.lb.insert('end', dlg.result)
            self.lb.see('end')
            self.lb.selection_clear(0, 'end')
            self.lb.selection_set('end')
            self._update_count()

    def _edit(self):
        idx = self._selected_idx()
        if idx is None:
            messagebox.showinfo('Select a domain', 'Click a domain in the list first.')
            return
        current = self.lb.get(idx)
        dlg = DomainDialog(self.winfo_toplevel(), initial=current, title='Edit Domain')
        self.wait_window(dlg)
        if dlg.result and dlg.result != current:
            self.lb.delete(idx)
            self.lb.insert(idx, dlg.result)
            self.lb.selection_set(idx)

    def _remove(self):
        idx = self._selected_idx()
        if idx is None:
            return
        domain = self.lb.get(idx)
        if not messagebox.askyesno('Remove domain',
                                    f'Remove  {domain}  from the list?'):
            return
        self.lb.delete(idx)
        # Select the next item (or previous if at end)
        new_size = self.lb.size()
        if new_size > 0:
            self.lb.selection_set(min(idx, new_size - 1))
        self._update_count()

    def _move_up(self):
        idx = self._selected_idx()
        if idx is None or idx == 0:
            return
        val = self.lb.get(idx)
        self.lb.delete(idx)
        self.lb.insert(idx - 1, val)
        self.lb.selection_set(idx - 1)

    def _move_down(self):
        idx = self._selected_idx()
        if idx is None or idx >= self.lb.size() - 1:
            return
        val = self.lb.get(idx)
        self.lb.delete(idx)
        self.lb.insert(idx + 1, val)
        self.lb.selection_set(idx + 1)

    def _load_file(self):
        path = filedialog.askopenfilename(
            title='Load domain list',
            filetypes=[('Text files', '*.txt'), ('All files', '*.*')],
        )
        if not path:
            return
        try:
            lines = Path(path).read_text().splitlines()
            domains = [l.strip() for l in lines
                       if l.strip() and not l.strip().startswith('#')]
            if not domains:
                messagebox.showinfo('Empty file', 'No valid domains found in that file.')
                return
            if messagebox.askyesno('Load file',
                                    f'Replace current list with {len(domains)} domain(s) from file?'):
                self.set_domains(domains)
        except Exception as e:
            messagebox.showerror('Error', f'Could not read file:\n{e}')

    def _save_file(self):
        domains = self.get_domains()
        if not domains:
            messagebox.showinfo('Nothing to save', 'Add some domains first.')
            return
        path = filedialog.asksaveasfilename(
            title='Save domain list',
            defaultextension='.txt',
            filetypes=[('Text files', '*.txt')],
            initialfile='domains.txt',
        )
        if not path:
            return
        try:
            Path(path).write_text('\n'.join(domains) + '\n')
            messagebox.showinfo('Saved', f'Domain list saved to:\n{path}')
        except Exception as e:
            messagebox.showerror('Error', f'Could not save file:\n{e}')

    def _clear(self):
        if self.lb.size() == 0:
            return
        if messagebox.askyesno('Clear list', 'Remove all domains from the list?'):
            self.lb.delete(0, 'end')
            self._update_count()


# ── Main application ──────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('SSL/TLS Certificate Monitor')
        self.geometry('1060x720')
        self.minsize(840, 580)
        self.configure(bg=C['bg'])

        self.results     = []
        self.running     = False
        self.warn_days   = tk.IntVar(value=DEFAULT_WARN_DAYS)
        self.port_var    = tk.IntVar(value=DEFAULT_PORT)
        self.timeout_var = tk.IntVar(value=DEFAULT_TIMEOUT)

        self._styles()
        self._build()

    def _styles(self):
        s = ttk.Style(self)
        s.theme_use('clam')
        s.configure('Vertical.TScrollbar',
                     background=C['surface2'], troughcolor=C['surface'],
                     bordercolor=C['rule'], arrowcolor=C['mid'], relief='flat')
        s.configure('TProgressbar',
                     background=C['accent'], troughcolor=C['surface2'],
                     bordercolor=C['rule'], thickness=2)

    def _build(self):
        self._topbar()
        rule(self)
        body = frame(self)
        body.pack(fill='both', expand=True)
        self._left(body)
        vline(body)
        self._right(body)

    # ── Top bar ───────────────────────────────────────────────────────────

    def _topbar(self):
        bar = frame(self, bg=C['nav'], height=52)
        bar.pack(fill='x')
        bar.pack_propagate(False)

        label(bar, text='Vansh Shah',
              font=F['title'], fg=C['ink'], bg=C['nav']).pack(side='left', padx=20)
        frame(bar, bg=C['accent'], width=1).pack(side='left', fill='y', pady=14)
        label(bar, text='SSL / TLS Certificate Monitor',
              font=F['body'], fg=C['mid'], bg=C['nav']).pack(side='left', padx=14)

        self.last_run_lbl = label(bar, text='', font=F['small'],
                                   fg=C['foot'], bg=C['nav'])
        self.last_run_lbl.pack(side='right', padx=20)

    # ── Left panel ────────────────────────────────────────────────────────

    def _left(self, parent):
        panel = frame(parent, bg=C['surface'], width=300)
        panel.pack(side='left', fill='y')
        panel.pack_propagate(False)

        section_tag(panel, 'Domains')

        # Domain manager widget
        self.domain_list = DomainList(panel)
        self.domain_list.pack(fill='both', expand=True)

        frame(panel, bg=C['rule'], height=1).pack(fill='x', pady=(12, 0))
        section_tag(panel, 'Settings')

        self._setting(panel, 'Warn after (days)', self.warn_days)
        self._setting(panel, 'Port',               self.port_var)
        self._setting(panel, 'Timeout (sec)',       self.timeout_var)

        frame(panel, bg=C['rule'], height=1).pack(fill='x', pady=(6, 14))

        self.run_btn = accent_btn(panel, 'Run Check', self._run)
        self.run_btn.pack(fill='x', padx=20, pady=(0, 10))

        self.progress = ttk.Progressbar(panel, mode='indeterminate')
        self.progress.pack(fill='x', padx=20)

        frame(panel, bg=C['rule'], height=1).pack(fill='x', pady=14)
        section_tag(panel, 'Export')

        exp_row = frame(panel, bg=C['surface'])
        exp_row.pack(fill='x', padx=20, pady=(0, 20))
        ghost_btn(exp_row, 'JSON', self._export_json).pack(side='left')
        ghost_btn(exp_row, 'CSV',  self._export_csv).pack(side='left', padx=(6, 0))

    # ── Right panel ───────────────────────────────────────────────────────

    def _right(self, parent):
        right = frame(parent)
        right.pack(side='left', fill='both', expand=True)

        # Stat bar
        stat_bar = frame(right, bg=C['surface'], height=72)
        stat_bar.pack(fill='x')
        stat_bar.pack_propagate(False)
        self._stat_cells(stat_bar)
        rule(right)

        # Table header
        header = frame(right, bg=C['surface2'], height=30)
        header.pack(fill='x')
        header.pack_propagate(False)
        for text, w in [('Domain', 28), ('Status', 10), ('Days Left', 9),
                         ('Expiry', 12), ('Issuer', 0)]:
            label(header, text=text.upper(), font=F['small'], fg=C['mid'],
                  bg=C['surface2'], width=w, anchor='w').pack(side='left', padx=(14, 0))
        rule(right)

        # Scrollable rows
        wrap = frame(right)
        wrap.pack(fill='both', expand=True)

        self.canvas = tk.Canvas(wrap, bg=C['bg'], highlightthickness=0, bd=0)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.canvas.yview,
                            style='Vertical.TScrollbar')
        self.rows = frame(self.canvas, bg=C['bg'])
        self.rows.bind('<Configure>',
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.create_window((0, 0), window=self.rows, anchor='nw')
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for seq in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
            self.canvas.bind(seq, self._scroll)

        self.empty_lbl = label(self.rows,
                                text='Add domains on the left and click Run Check',
                                font=F['body'], fg=C['foot'], bg=C['bg'])
        self.empty_lbl.pack(pady=60)

        # Detail panel
        rule(right)
        self.detail_frame = frame(right, bg=C['surface'], height=86)
        self.detail_frame.pack(fill='x')
        self.detail_frame.pack_propagate(False)
        self.detail_lbl = label(self.detail_frame,
                                 text='Click any row to see certificate details',
                                 font=F['small'], fg=C['mid'], bg=C['surface'],
                                 justify='left', anchor='nw')
        self.detail_lbl.pack(fill='both', expand=True, padx=20, pady=12)

    def _stat_cells(self, parent):
        self.stats = {}
        cells = [
            ('total',    'Total',            C['ink']),
            ('ok',       'OK',               C['ok']),
            ('warning',  'Warning',          C['warning']),
            ('critical', 'Critical/Expired', C['critical']),
            ('error',    'Error',            C['error']),
        ]
        for i, (key, lbl_text, colour) in enumerate(cells):
            if i > 0:
                frame(parent, bg=C['rule'], width=1).pack(side='left', fill='y', pady=12)
            cell = frame(parent, bg=C['surface'])
            cell.pack(side='left', padx=18, pady=10)
            num = label(cell, text='—', font=F['stat'], fg=colour, bg=C['surface'])
            num.pack()
            label(cell, text=lbl_text, font=F['small'], fg=C['mid'], bg=C['surface']).pack()
            self.stats[key] = num

    # ── Widget builders ───────────────────────────────────────────────────

    def _setting(self, parent, lbl_text, var):
        row = frame(parent, bg=C['surface'])
        row.pack(fill='x', padx=20, pady=(0, 8))
        label(row, text=lbl_text, font=F['small'], fg=C['mid'],
              bg=C['surface'], width=20, anchor='w').pack(side='left')
        vcmd = (self.register(lambda v: v.isdigit() or v == ''), '%P')
        tk.Entry(row, textvariable=var, font=F['mono'],
                  bg=C['surface2'], fg=C['ink'],
                  insertbackground=C['ink'],
                  relief='flat', bd=0, width=6,
                  highlightthickness=1,
                  highlightbackground=C['rule'],
                  highlightcolor=C['accent'],
                  validate='key', validatecommand=vcmd,
                  ).pack(side='left', ipady=4)

    # ── Scroll ────────────────────────────────────────────────────────────

    def _scroll(self, e):
        if e.num == 4:      self.canvas.yview_scroll(-1, 'units')
        elif e.num == 5:    self.canvas.yview_scroll(1, 'units')
        else:               self.canvas.yview_scroll(int(-1*(e.delta/120)), 'units')

    # ── Run ───────────────────────────────────────────────────────────────

    def _run(self):
        if self.running:
            return
        domains = self.domain_list.get_domains()
        if not domains:
            messagebox.showwarning('No domains', 'Add at least one domain.')
            return

        self.running = True
        self.run_btn.configure(state='disabled', text='Checking…')
        self.progress.start(10)
        self._clear_rows()

        def worker():
            results = run_checks(
                domains,
                warn_days=self.warn_days.get(),
                port=self.port_var.get(),
                timeout=self.timeout_var.get(),
            )
            self.after(0, lambda: self._done(results))

        threading.Thread(target=worker, daemon=True).start()

    def _done(self, results):
        self.results = results
        self.running = False
        self.run_btn.configure(state='normal', text='Run Check')
        self.progress.stop()
        self.last_run_lbl.configure(
            text=f'Last run  {datetime.now().strftime("%H:%M:%S")}')
        self._render(results)
        self._update_stats(results)

    def _clear_rows(self):
        for w in self.rows.winfo_children():
            w.destroy()

    # ── Results ───────────────────────────────────────────────────────────

    def _render(self, results):
        self._clear_rows()
        if not results:
            label(self.rows, text='No results.', font=F['body'],
                  fg=C['foot'], bg=C['bg']).pack(pady=60)
            return
        for i, r in enumerate(results):
            self._row(r, i)

    def _row(self, r, idx):
        bg     = C['bg'] if idx % 2 == 0 else C['surface2']
        colour = STATUS_COLOR.get(r['status'], C['mid'])

        row = frame(self.rows, bg=bg)
        row.pack(fill='x')
        row.configure(cursor='hand2')

        def enter(e):
            row.configure(bg=C['rule'])
            for c in row.winfo_children():
                try: c.configure(bg=C['rule'])
                except: pass

        def leave(e):
            row.configure(bg=bg)
            for c in row.winfo_children():
                try: c.configure(bg=bg)
                except: pass

        row.bind('<Enter>',    enter)
        row.bind('<Leave>',    leave)
        row.bind('<Button-1>', lambda e, res=r: self._show_detail(res))

        def lbl(text, width, fg=C['body'], font=F['body'], anchor='w'):
            l = label(row, text=text, font=font, fg=fg, bg=bg,
                       width=width, anchor=anchor)
            l.pack(side='left', padx=(14, 0), pady=7)
            l.bind('<Enter>',    enter)
            l.bind('<Leave>',    leave)
            l.bind('<Button-1>', lambda e, res=r: self._show_detail(res))
            return l

        lbl(r['domain'],                          28, fg=C['ink'],  font=F['heading'])
        lbl(STATUS_LABEL.get(r['status'], '?'),   10, fg=colour,    font=F['heading'])
        days = str(r['days_left']) if r['days_left'] is not None else '—'
        lbl(days,                                  9, fg=colour)
        lbl(r['expiry_date'] or '—',              12, fg=C['mid'])
        issuer = r.get('issuer') or r.get('error') or '—'
        if len(issuer) > 58: issuer = issuer[:58] + '…'
        lbl(issuer, 0, fg=C['mid'], font=F['small'])

        frame(self.rows, bg=C['rule'], height=1).pack(fill='x')

    def _show_detail(self, r):
        colour = STATUS_COLOR.get(r['status'], C['mid'])
        lines  = [f"  {r['domain']}   ·   {STATUS_LABEL.get(r['status'], '?')}"]
        if r['days_left'] is not None:
            lines.append(f"  Expires {r['expiry_date']}  ·  {r['days_left']} days remaining")
        if r.get('issuer'):
            lines.append(f"  Issuer   {r['issuer']}")
        if r.get('error'):
            lines.append(f"  Error    {r['error']}")
        self.detail_lbl.configure(text='\n'.join(lines), fg=colour, font=F['mono'])

    def _update_stats(self, results):
        counts = {
            'total':    len(results),
            'ok':       sum(1 for r in results if r['status'] == 'ok'),
            'warning':  sum(1 for r in results if r['status'] == 'warning'),
            'critical': sum(1 for r in results if r['status'] in ('critical', 'expired')),
            'error':    sum(1 for r in results if r['status'] == 'error'),
        }
        for key, lbl in self.stats.items():
            lbl.configure(text=str(counts[key]))

    # ── Export ────────────────────────────────────────────────────────────

    def _export_json(self):
        if not self.results:
            messagebox.showinfo('No data', 'Run a check first.')
            return
        path = filedialog.asksaveasfilename(
            defaultextension='.json', filetypes=[('JSON', '*.json')],
            initialfile='ssl_report.json')
        if path:
            export_json(self.results, path)
            messagebox.showinfo('Saved', f'JSON saved to:\n{path}')

    def _export_csv(self):
        if not self.results:
            messagebox.showinfo('No data', 'Run a check first.')
            return
        path = filedialog.asksaveasfilename(
            defaultextension='.csv', filetypes=[('CSV', '*.csv')],
            initialfile='ssl_report.csv')
        if path:
            export_csv(self.results, path)
            messagebox.showinfo('Saved', f'CSV saved to:\n{path}')


# ── Entry point ───────────────────────────────────────────────────────────

if __name__ == '__main__':
    app = App()
    app.mainloop()
