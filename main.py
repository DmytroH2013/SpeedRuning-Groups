import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import api
import db

# ── Palette ───────────────────────────────────────────────────────────────────
BG      = "#0a0a0a"
SURF    = "#141414"
SURF2   = "#1e1e1e"
ACCENT  = "#00ff88"
RED     = "#ff4466"
GOLD    = "#ffd700"
TEXT    = "#f0f0f0"
MUTED   = "#555555"
BORDER  = "#2a2a2a"

FM = ("Courier New", 11)
FB = ("Courier New", 44, "bold")
FS = ("Courier New",  9)
FT = ("Courier New", 13, "bold")

def btn(parent, text, cmd, fg=ACCENT, bg=SURF2, w=None, pad=(10,5)):
    kw = dict(text=text, command=cmd, bg=bg, fg=fg,
              font=FS, relief="flat", cursor="hand2",
              padx=pad[0], pady=pad[1], activebackground=BORDER,
              activeforeground=fg)
    if w: kw["width"] = w
    return tk.Button(parent, **kw)

def label(parent, text, fg=TEXT, font=FS, **kw):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=fg, font=font, **kw)

def entry(parent, var, show=None, w=30):
    kw = dict(textvariable=var, bg=SURF2, fg=ACCENT,
              insertbackground=ACCENT, font=FM,
              relief="flat", bd=6, width=w)
    if show: kw["show"] = show
    return tk.Entry(parent, **kw)

def sep(parent):
    tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", pady=6)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Speedrun Timer")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.geometry("620x700")

        # State
        self.user          = None   # {uid, token, username, email}
        self.active_group  = None   # {code, name}
        self.game_name     = None
        self.category_name = None
        self.running       = False
        self.start_time    = None
        self.elapsed_ms    = 0
        self.splits        = []
        self._timer_job    = None
        self._search_res   = []

        db.init()
        self._build()
        self.bind("<space>", lambda e: self._toggle_timer())
        self.bind("<F1>",    lambda e: self._split())
        self.bind("<F2>",    lambda e: self._reset())

    # ══════════════════════════════════════════════════════════════════════════
    #  BUILD
    # ══════════════════════════════════════════════════════════════════════════

    def _build(self):
        # Header bar
        hdr = tk.Frame(self, bg=SURF, pady=8, padx=14)
        hdr.pack(fill="x")

        label(hdr, "⏱  SPEEDRUN TIMER", fg=ACCENT, font=("Courier New",13,"bold")).pack(side="left")

        self._user_lbl = label(hdr, "Not logged in", fg=MUTED)
        self._user_lbl.pack(side="left", padx=12)

        self._login_btn = btn(hdr, "LOG IN / REGISTER", self._open_auth)
        self._login_btn.pack(side="right")

        # Notebook
        style = ttk.Style(self)
        style.theme_use("default")
        style.configure("TNotebook",       background=BG, borderwidth=0)
        style.configure("TNotebook.Tab",   background=SURF2, foreground=MUTED,
                        font=FS, padding=[14,6])
        style.map("TNotebook.Tab",
                  background=[("selected", BG)],
                  foreground=[("selected", ACCENT)])

        self._nb = ttk.Notebook(self)
        self._nb.pack(fill="both", expand=True, padx=0, pady=0)

        self._tab_timer  = tk.Frame(self._nb, bg=BG)
        self._tab_groups = tk.Frame(self._nb, bg=BG)
        self._tab_lb     = tk.Frame(self._nb, bg=BG)

        self._nb.add(self._tab_timer,  text="  Timer  ")
        self._nb.add(self._tab_groups, text="  Groups  ")
        self._nb.add(self._tab_lb,     text="  Leaderboard  ")

        self._build_timer_tab()
        self._build_groups_tab()
        self._build_lb_tab()

        # Status bar
        self._status = label(self, "Select a game, then press Space to start.",
                             fg=MUTED, anchor="w")
        self._status.pack(fill="x", padx=14, pady=(0,6))

    # ── Timer tab ─────────────────────────────────────────────────────────────

    def _build_timer_tab(self):
        t = self._tab_timer

        # Game selector
        gf = tk.Frame(t, bg=SURF, padx=12, pady=8)
        gf.pack(fill="x", padx=12, pady=(12,4))

        self._game_lbl = label(gf, "No game selected", fg=MUTED)
        self._game_lbl.pack(side="left")
        btn(gf, "CHANGE GAME", self._open_game_selector).pack(side="right")

        # Group badge
        self._grp_badge = label(t, "", fg=GOLD)
        self._grp_badge.pack()

        # Timer
        tf = tk.Frame(t, bg=BG)
        tf.pack(pady=(8,0))

        self._timer_var = tk.StringVar(value="00:00.000")
        tk.Label(tf, textvariable=self._timer_var, bg=BG, fg=ACCENT,
                 font=FB).pack()

        self._pb_lbl = label(tf, "PB: --:--.---", fg=MUTED)
        self._pb_lbl.pack()

        # Controls
        cf = tk.Frame(t, bg=BG, pady=8)
        cf.pack()

        self._start_btn = btn(cf, "▶  START  [Space]", self._toggle_timer, pad=(14,7))
        self._start_btn.grid(row=0, column=0, padx=4)
        btn(cf, "⚑  SPLIT  [F1]", self._split, fg=TEXT, pad=(14,7)).grid(row=0, column=1, padx=4)
        btn(cf, "↺  RESET  [F2]", self._reset, fg=RED,  pad=(14,7)).grid(row=0, column=2, padx=4)

        # Splits
        sf_outer = tk.Frame(t, bg=SURF, padx=12, pady=8)
        sf_outer.pack(fill="x", padx=12, pady=4)
        label(sf_outer, "SPLITS", fg=MUTED).pack(anchor="w")
        self._splits_f = tk.Frame(sf_outer, bg=SURF)
        self._splits_f.pack(fill="x")
        label(self._splits_f, "Press F1 during a run to record a split.", fg=MUTED).pack(pady=4)

    # ── Groups tab ────────────────────────────────────────────────────────────

    def _build_groups_tab(self):
        g = self._tab_groups
        g.configure(bg=BG)

        label(g, "GROUPS", fg=MUTED, font=FT).pack(anchor="w", padx=14, pady=(14,4))
        label(g, "Run with friends — share a code and password to race together.",
              fg=MUTED).pack(anchor="w", padx=14)
        sep(g)

        # My groups list
        self._groups_list_f = tk.Frame(g, bg=BG)
        self._groups_list_f.pack(fill="x", padx=14)
        label(self._groups_list_f, "Log in to see your groups.", fg=MUTED).pack(pady=4)

        sep(g)

        # Create group
        cf = tk.Frame(g, bg=SURF, padx=14, pady=10)
        cf.pack(fill="x", padx=14, pady=4)
        label(cf, "CREATE GROUP", fg=ACCENT, font=FT).pack(anchor="w")

        self._new_grp_name = tk.StringVar()
        self._new_grp_pw   = tk.StringVar()

        r1 = tk.Frame(cf, bg=SURF); r1.pack(fill="x", pady=3)
        label(r1, "Name:    ", fg=MUTED, anchor="w").pack(side="left")
        entry(r1, self._new_grp_name, w=24).pack(side="left")

        r2 = tk.Frame(cf, bg=SURF); r2.pack(fill="x", pady=3)
        label(r2, "Password:", fg=MUTED, anchor="w").pack(side="left")
        entry(r2, self._new_grp_pw, show="•", w=24).pack(side="left")

        btn(cf, "CREATE", self._create_group, bg=ACCENT, fg=BG,
            pad=(14,6)).pack(anchor="w", pady=(6,0))

        sep(g)

        # Join group
        jf = tk.Frame(g, bg=SURF, padx=14, pady=10)
        jf.pack(fill="x", padx=14, pady=4)
        label(jf, "JOIN GROUP", fg=GOLD, font=FT).pack(anchor="w")

        self._join_code = tk.StringVar()
        self._join_pw   = tk.StringVar()

        r3 = tk.Frame(jf, bg=SURF); r3.pack(fill="x", pady=3)
        label(r3, "Code:    ", fg=MUTED, anchor="w").pack(side="left")
        entry(r3, self._join_code, w=10).pack(side="left")

        r4 = tk.Frame(jf, bg=SURF); r4.pack(fill="x", pady=3)
        label(r4, "Password:", fg=MUTED, anchor="w").pack(side="left")
        entry(r4, self._join_pw, show="•", w=24).pack(side="left")

        btn(jf, "JOIN", self._join_group, bg=GOLD, fg=BG,
            pad=(14,6)).pack(anchor="w", pady=(6,0))

    # ── Leaderboard tab ───────────────────────────────────────────────────────

    def _build_lb_tab(self):
        l = self._tab_lb
        label(l, "LEADERBOARD", fg=MUTED, font=FT).pack(anchor="w", padx=14, pady=(14,2))

        self._lb_scope_var = tk.StringVar(value="personal")
        sf = tk.Frame(l, bg=BG)
        sf.pack(anchor="w", padx=14, pady=4)

        for val, txt in [("personal","My Runs"), ("group","Group")]:
            tk.Radiobutton(sf, text=txt, variable=self._lb_scope_var,
                           value=val, command=self._refresh_lb,
                           bg=BG, fg=TEXT, selectcolor=BG,
                           activebackground=BG, font=FS).pack(side="left", padx=6)

        sep(l)
        self._lb_f = tk.Frame(l, bg=BG)
        self._lb_f.pack(fill="both", expand=True, padx=14)
        label(self._lb_f, "Select a game to see the leaderboard.", fg=MUTED).pack(pady=8)

    # ══════════════════════════════════════════════════════════════════════════
    #  AUTH
    # ══════════════════════════════════════════════════════════════════════════

    def _open_auth(self):
        if not db.is_configured():
            messagebox.showinfo("Firebase not set up",
                "Open firebase_config.py and paste your Firebase project keys.\n"
                "See README.md for step-by-step instructions.", parent=self)
            return

        win = tk.Toplevel(self)
        win.title("Log In / Register")
        win.configure(bg=BG)
        win.geometry("360x340")
        win.grab_set()

        label(win, "ACCOUNT", fg=ACCENT, font=FT).pack(pady=(16,4))

        mode = tk.StringVar(value="login")
        mf = tk.Frame(win, bg=BG); mf.pack()
        for v,t in [("login","Log In"),("register","Register")]:
            tk.Radiobutton(mf, text=t, variable=mode, value=v,
                           bg=BG, fg=TEXT, selectcolor=BG,
                           activebackground=BG, font=FS).pack(side="left", padx=8)

        sep(win)

        uname_var = tk.StringVar()
        email_var = tk.StringVar()
        pw_var    = tk.StringVar()
        err_var   = tk.StringVar()

        frm = tk.Frame(win, bg=BG, padx=24); frm.pack(fill="x")

        # Username (register only)
        urow = tk.Frame(frm, bg=BG); urow.pack(fill="x", pady=3)
        label(urow, "Username:", fg=MUTED, w=10, anchor="w").pack(side="left")
        entry(urow, uname_var, w=22).pack(side="left")

        erow = tk.Frame(frm, bg=BG); erow.pack(fill="x", pady=3)
        label(erow, "Email:   ", fg=MUTED, w=10, anchor="w").pack(side="left")
        entry(erow, email_var, w=22).pack(side="left")

        prow = tk.Frame(frm, bg=BG); prow.pack(fill="x", pady=3)
        label(prow, "Password:", fg=MUTED, w=10, anchor="w").pack(side="left")
        entry(prow, pw_var, show="•", w=22).pack(side="left")

        tk.Label(win, textvariable=err_var, bg=BG, fg=RED, font=FS,
                 wraplength=300).pack(pady=4)

        def toggle_uname(*_):
            urow.pack_forget() if mode.get()=="login" else urow.pack(fill="x",pady=3,before=erow)
        mode.trace_add("write", toggle_uname)
        toggle_uname()

        def submit():
            email = email_var.get().strip()
            pw    = pw_var.get().strip()
            try:
                if mode.get() == "register":
                    uname = uname_var.get().strip()
                    if not uname:
                        err_var.set("Username required."); return
                    self.user = db.sign_up(email, pw, uname)
                else:
                    self.user = db.sign_in(email, pw)
                self._on_login()
                win.destroy()
            except Exception as e:
                err_var.set(str(e))

        btn(win, "CONFIRM", submit, bg=ACCENT, fg=BG, pad=(20,7)).pack(pady=8)

    def _on_login(self):
        self._user_lbl.config(text=f"👤  {self.user['username']}", fg=ACCENT)
        self._login_btn.config(text="LOGGED IN", state="disabled", fg=MUTED)
        self._status.config(text=f"Welcome, {self.user['username']}! Select a game to begin.")
        self._refresh_groups_list()
        self._refresh_lb()

    # ══════════════════════════════════════════════════════════════════════════
    #  GROUPS
    # ══════════════════════════════════════════════════════════════════════════

    def _require_login(self):
        if not self.user:
            messagebox.showinfo("Login required",
                "Please log in first (top-right button).", parent=self)
            return False
        if not db.is_configured():
            messagebox.showinfo("Firebase not configured",
                "Add your Firebase keys to firebase_config.py first.", parent=self)
            return False
        return True

    def _create_group(self):
        if not self._require_login(): return
        name = self._new_grp_name.get().strip()
        pw   = self._new_grp_pw.get().strip()
        if not name or not pw:
            messagebox.showwarning("Missing fields", "Enter a group name and password.", parent=self)
            return
        try:
            code = db.create_group(name, pw, self.user)
            db.save_member_group_ref(code, name, self.user)
            messagebox.showinfo("Group created!",
                f"Group created!\n\nCode:  {code}\nPassword:  {pw}\n\nShare these with your friends.",
                parent=self)
            self._new_grp_name.set("")
            self._new_grp_pw.set("")
            self._set_active_group(code, name)
            self._refresh_groups_list()
        except Exception as e:
            messagebox.showerror("Error", str(e), parent=self)

    def _join_group(self):
        if not self._require_login(): return
        code = self._join_code.get().strip().upper()
        pw   = self._join_pw.get().strip()
        if not code or not pw:
            messagebox.showwarning("Missing fields", "Enter a code and password.", parent=self)
            return
        try:
            group = db.join_group(code, pw, self.user)
            db.save_member_group_ref(code, group.get("name", code), self.user)
            messagebox.showinfo("Joined!", f"Joined group: {group.get('name', code)}", parent=self)
            self._join_code.set("")
            self._join_pw.set("")
            self._set_active_group(code, group.get("name", code))
            self._refresh_groups_list()
        except Exception as e:
            messagebox.showerror("Error", str(e), parent=self)

    def _set_active_group(self, code, name):
        self.active_group = {"code": code, "name": name}
        self._grp_badge.config(text=f"🏷  Group: {name}  [{code}]")
        self._refresh_lb()

    def _refresh_groups_list(self):
        for w in self._groups_list_f.winfo_children():
            w.destroy()
        if not self.user:
            label(self._groups_list_f, "Log in to see your groups.", fg=MUTED).pack(pady=4)
            return
        try:
            groups = db.get_my_groups(self.user)
        except:
            groups = []
        if not groups:
            label(self._groups_list_f, "You're not in any groups yet.", fg=MUTED).pack(pady=4)
            return
        label(self._groups_list_f, "YOUR GROUPS:", fg=MUTED).pack(anchor="w")
        for g in groups:
            row = tk.Frame(self._groups_list_f, bg=SURF2, pady=4, padx=8)
            row.pack(fill="x", pady=2)
            label(row, f"📌  {g.get('name','?')}   [{g.get('code','?')}]",
                  fg=TEXT).pack(side="left")
            code = g.get("code","")
            name = g.get("name","")
            btn(row, "ACTIVATE", lambda c=code, n=name: self._set_active_group(c, n),
                fg=ACCENT, pad=(8,3)).pack(side="right")

    # ══════════════════════════════════════════════════════════════════════════
    #  GAME SELECTOR
    # ══════════════════════════════════════════════════════════════════════════

    def _open_game_selector(self):
        win = tk.Toplevel(self)
        win.title("Select Game")
        win.configure(bg=BG)
        win.geometry("480x500")
        win.grab_set()

        label(win, "SEARCH GAME", fg=ACCENT, font=FT).pack(anchor="w", padx=16, pady=(12,4))

        sv = tk.StringVar()
        ef = tk.Frame(win, bg=BG, padx=16); ef.pack(fill="x")
        entry(ef, sv, w=32).pack(side="left")
        btn(ef, "GO", lambda: do_search(), pad=(10,5)).pack(side="left", padx=4)

        status_lbl = label(win, "", fg=MUTED); status_lbl.pack()

        lf = tk.Frame(win, bg=SURF, padx=12, pady=8)
        lf.pack(fill="both", expand=True, padx=16, pady=4)

        label(lf, "Games", fg=MUTED).pack(anchor="w")
        game_lb = tk.Listbox(lf, bg=SURF2, fg=TEXT, font=FS,
                              selectbackground=ACCENT, selectforeground=BG,
                              relief="flat", bd=0, activestyle="none")
        game_lb.pack(fill="both", expand=True)

        label(lf, "Categories", fg=MUTED).pack(anchor="w", pady=(8,0))
        cat_lb  = tk.Listbox(lf, bg=SURF2, fg=TEXT, font=FS,
                              selectbackground=ACCENT, selectforeground=BG,
                              relief="flat", bd=0, activestyle="none", height=5)
        cat_lb.pack(fill="x")
        cat_lb._cats = []

        self._search_res = []

        def do_search(*_):
            q = sv.get().strip()
            if len(q) < 2: return
            status_lbl.config(text="Searching…"); win.update()
            results = api.search_games(q)
            self._search_res = results
            game_lb.delete(0, "end"); cat_lb.delete(0, "end")
            for g in results: game_lb.insert("end", g["name"])
            status_lbl.config(text=f"{len(results)} result(s)" if results else "No results.")

        def on_game(*_):
            idx = game_lb.curselection()
            if not idx: return
            g = self._search_res[idx[0]]
            cat_lb.delete(0, "end")
            cats = g.get("categories") or api.get_categories(g["id"])
            cat_lb._cats = cats
            for c in cats: cat_lb.insert("end", c["name"])

        def confirm():
            gi = game_lb.curselection(); ci = cat_lb.curselection()
            if not gi: messagebox.showwarning("Pick game","Select a game.",parent=win); return
            if not ci: messagebox.showwarning("Pick cat","Select a category.",parent=win); return
            gname = self._search_res[gi[0]]["name"]
            cname = cat_lb._cats[ci[0]]["name"]
            self._set_game(gname, cname)
            win.destroy()

        sv.bind("<Return>", do_search)
        game_lb.bind("<<ListboxSelect>>", on_game)

        bf = tk.Frame(win, bg=BG); bf.pack(pady=6)
        btn(bf, "Search",  do_search,                    pad=(12,5)).pack(side="left", padx=6)
        btn(bf, "Confirm", confirm, bg=ACCENT, fg=BG,    pad=(12,5)).pack(side="left", padx=6)

    def _set_game(self, game, category):
        self.game_name     = game
        self.category_name = category
        self._game_lbl.config(text=f"{game}  ›  {category}", fg=TEXT)
        self._reset()
        self._refresh_pb()
        self._refresh_lb()
        self._status.config(text="Game set! Press Space to start.")

    # ══════════════════════════════════════════════════════════════════════════
    #  TIMER
    # ══════════════════════════════════════════════════════════════════════════

    def _toggle_timer(self):
        if not self.game_name:
            messagebox.showinfo("No game", "Select a game first."); return
        (self._stop if self.running else self._start)()

    def _start(self):
        self.running    = True
        self.start_time = time.time() - self.elapsed_ms / 1000
        self._start_btn.config(text="■  STOP  [Space]", fg=RED)
        self._status.config(text="Running…  F1 = split  |  F2 = reset")
        self._tick()

    def _stop(self):
        self.running    = False
        self.elapsed_ms = int((time.time() - self.start_time) * 1000)
        if self._timer_job: self.after_cancel(self._timer_job)
        self._start_btn.config(text="▶  START  [Space]", fg=ACCENT)
        self._save_run()
        self._status.config(text="Run saved! Press Space for a new run.")

    def _tick(self):
        if not self.running: return
        self.elapsed_ms = int((time.time() - self.start_time) * 1000)
        self._timer_var.set(db.format_time(self.elapsed_ms))
        self._timer_job = self.after(10, self._tick)

    def _split(self):
        if not self.running: return
        self.splits.append(int((time.time() - self.start_time) * 1000))
        self._refresh_splits()

    def _reset(self):
        self.running = False; self.elapsed_ms = 0; self.splits = []
        if self._timer_job: self.after_cancel(self._timer_job)
        self._timer_var.set("00:00.000")
        self._start_btn.config(text="▶  START  [Space]", fg=ACCENT)
        self._refresh_splits()

    def _save_run(self):
        if not self.game_name or self.elapsed_ms < 1000: return
        splits_data = [{"time_ms": s} for s in self.splits]
        gc = self.active_group["code"] if self.active_group else None
        if self.user and db.is_configured():
            threading.Thread(target=db.save_run, daemon=True,
                args=(self.game_name, self.category_name,
                      self.elapsed_ms, splits_data, self.user, gc)).start()
        else:
            db._local_save(self.game_name, self.category_name, self.elapsed_ms)
        self.after(1500, self._refresh_lb)
        self._refresh_pb()

    # ══════════════════════════════════════════════════════════════════════════
    #  LEADERBOARD / SPLITS / PB
    # ══════════════════════════════════════════════════════════════════════════

    def _refresh_splits(self):
        for w in self._splits_f.winfo_children(): w.destroy()
        if not self.splits:
            label(self._splits_f, "Press F1 during a run to record a split.",
                  fg=MUTED).pack(pady=4); return
        prev = 0
        for i, ms in enumerate(self.splits):
            seg = ms - prev
            row = tk.Frame(self._splits_f, bg=SURF); row.pack(fill="x", pady=1)
            label(row, f"Split {i+1}", fg=MUTED, w=10, anchor="w").pack(side="left")
            label(row, db.format_time(ms), fg=TEXT, font=FM, anchor="e").pack(side="left", padx=8)
            label(row, f"(+{db.format_time(seg)})", fg=ACCENT).pack(side="left")
            prev = ms

    def _refresh_lb(self):
        for w in self._lb_f.winfo_children(): w.destroy()
        if not self.game_name:
            label(self._lb_f, "Select a game to see the leaderboard.", fg=MUTED).pack(pady=8)
            return
        scope = self._lb_scope_var.get()
        if scope == "group":
            if not self.active_group:
                label(self._lb_f, "Join or create a group first.", fg=MUTED).pack(pady=8)
                return
            label(self._lb_f, f"Group: {self.active_group['name']}  [{self.active_group['code']}]",
                  fg=GOLD).pack(anchor="w", pady=(0,4))
            try:
                runs = db.get_group_runs(self.game_name, self.category_name,
                                         self.active_group["code"], self.user)
            except:
                runs = []
        else:
            if self.user and db.is_configured():
                try:
                    runs = db.get_personal_runs(self.game_name, self.category_name, self.user)
                except:
                    runs = db._local_get(self.game_name, self.category_name)
            else:
                runs = db._local_get(self.game_name, self.category_name)

        if not runs:
            label(self._lb_f, "No runs yet. Complete a run to appear here!", fg=MUTED).pack(pady=8)
            return

        # Header
        hrow = tk.Frame(self._lb_f, bg=SURF2, padx=6, pady=4); hrow.pack(fill="x", pady=(0,2))
        for txt, w, side in [("#",4,"left"),("Time",14,"left"),
                              ("Player",16,"left"),("Date",16,"left")]:
            label(hrow, txt, fg=MUTED, w=w, anchor="w").pack(side="left")

        for i, run in enumerate(runs[:15]):
            rc = GOLD if i == 0 else TEXT
            row = tk.Frame(self._lb_f, bg=SURF if i%2==0 else SURF2, padx=6, pady=3)
            row.pack(fill="x")
            label(row, f"#{i+1}",                       fg=rc, w=4,  anchor="w").pack(side="left")
            label(row, db.format_time(run["time_ms"]),   fg=rc, w=14, anchor="w", font=FM).pack(side="left")
            label(row, run.get("username","—"),           fg=TEXT,w=16, anchor="w").pack(side="left")
            label(row, run.get("date",""),                fg=MUTED,    anchor="w").pack(side="left")

    def _refresh_pb(self):
        if not self.game_name: return
        runs = db._local_get(self.game_name, self.category_name)
        pb   = runs[0]["time_ms"] if runs else None
        self._pb_lbl.config(text=f"PB: {db.format_time(pb)}",
                             fg=GOLD if pb else MUTED)


if __name__ == "__main__":
    App().mainloop()
