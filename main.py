import tkinter as tk

from tkinter import simpledialog, messagebox
import math   # used for math.hypot() when calculating arrow geometry
import re     # regular expressions – used to parse / normalise formula text

# ── Colour palette (Catppuccin Mocha dark theme) ──────────────────────────────
# BG = background, FG = foreground, COL = accent colour.
BG_APP    = "#1e1e2e"   # main window background
BG_NAV    = "#181825"   # top navbar / formula bar background
BG_PANEL  = "#11111b"   # status-bar background
BG_CARD   = "#313244"   # state circles and button backgrounds
FG_TEXT   = "#cdd6f4"   # normal white-ish text
FG_MUTED  = "#6c7086"   # dimmed / secondary text
FG_SUB    = "#a6adc8"   # slightly brighter secondary text
COL_BLUE  = "#89b4fa"   # "Add State" accent + Check button
COL_GREEN = "#a6e3a1"   # arrows (arcs between states)
COL_YELLOW= "#f9e2af"   # selected-state highlight ring
COL_RED   = "#f38ba8"   # Delete / Clear All buttons
COL_PEACH = "#fab387"   # "Edit State" accent
COL_MAUVE = "#cba6f7"   # Example button accent


# ─────────────────────────────────────────────────────────────────────────────
# Main application class
# Everything – the model (graph data) and the GUI – lives inside this class.
# ─────────────────────────────────────────────────────────────────────────────
class CTLChecker:
    def __init__(self, root):
        self.root = root
        self.root.title("CTL Model Checker")
        self.root.configure(bg=BG_APP)

        # ── Kripke structure data ────────────────────────────────────────────────
        self.states = {}        # canvas oval ID  →  state name (e.g. "s0")
        self.state_labels = {}  # state name  →  canvas text ID
        self.transitions = {}   # state name  →  list of successor state names
        self.propositions = {}  # state name  →  set of atomic proposition strings
        self.state_order = []   # state names in creation order (first = initial state)

        self.state_id = 0            # counter for auto-naming: s0, s1, s2, …
        self.selected_state = None   # Arc mode: source state waiting for target click
        self.mode = "state"          # current editing mode: state | arc | edit | delete

        self._build_navbar()
        self._build_canvas()
        self._build_formula_bar()
        self._build_statusbar()

    # ══════════════════════════════════════════════════════════════════════════
    #  UI construction  –  each _build_* method creates one horizontal band
    # ══════════════════════════════════════════════════════════════════════════

    def _build_navbar(self):
        """Create the top navigation bar that holds the mode-switching buttons."""
        nav = tk.Frame(self.root, bg=BG_NAV, pady=7)
        nav.pack(fill=tk.X, side=tk.TOP)

        tk.Label(nav, text="CTL Model Checker", fg=FG_TEXT, bg=BG_NAV,
                 font=("Segoe UI", 13, "bold")).pack(side=tk.LEFT, padx=14)

        tk.Frame(nav, width=2, bg=BG_CARD).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=4)

        self.btn_state = self._nav_btn(nav, "Add State",    lambda: self.set_mode("state"),  COL_BLUE)
        self.btn_arc   = self._nav_btn(nav, "Add Arc",      lambda: self.set_mode("arc"),    COL_GREEN)
        self.btn_edit  = self._nav_btn(nav, "Edit State",   lambda: self.set_mode("edit"),   COL_PEACH)
        self.btn_delete= self._nav_btn(nav, "Delete State", lambda: self.set_mode("delete"), COL_RED)

        tk.Frame(nav, width=2, bg=BG_CARD).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=4)

        tk.Button(nav, text="🗑  Clear All", command=self.clear_all,
                  bg=COL_RED, fg=BG_NAV, relief=tk.FLAT,
                  font=("Segoe UI", 10, "bold"), padx=12, pady=4,
                  cursor="hand2", activebackground="#eb6f92").pack(side=tk.LEFT, padx=4)

        tk.Label(nav, text="  S · A · E · D  keys also switch modes",
                 fg=FG_MUTED, bg=BG_NAV, font=("Segoe UI", 9)).pack(side=tk.RIGHT, padx=14)

        # Keyboard shortcuts: s/a/e/d switch modes.
        self.root.bind("<s>", lambda e: self.set_mode("state"))
        self.root.bind("<a>", lambda e: self.set_mode("arc"))
        self.root.bind("<e>", lambda e: self.set_mode("edit"))
        self.root.bind("<d>", lambda e: self.set_mode("delete"))
        self._refresh_nav()

    def _nav_btn(self, parent, text, cmd, accent):
        """Create a styled navbar button; stores accent colour for _refresh_nav."""
        btn = tk.Button(parent, text=text, command=cmd,
                        bg=BG_CARD, fg=FG_TEXT, relief=tk.FLAT,
                        font=("Segoe UI", 10), padx=14, pady=5,
                        cursor="hand2", activebackground=BG_APP,
                        activeforeground=FG_TEXT)
        btn.pack(side=tk.LEFT, padx=3)
        btn._accent = accent
        return btn

    def _refresh_nav(self):
        """Highlight the active mode button; dim the others."""
        for btn, mode in [(self.btn_state, "state"),
                          (self.btn_arc,   "arc"),
                          (self.btn_edit,  "edit"),
                          (self.btn_delete, "delete")]:
            if self.mode == mode:
                btn.config(bg=btn._accent, fg=BG_NAV)
            else:
                btn.config(bg=BG_CARD, fg=FG_TEXT)

    def _build_canvas(self):
        """Create the drawing area where states and arcs are placed."""
        frame = tk.Frame(self.root, bg=BG_PANEL, bd=0)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=(6, 0))

        self.canvas = tk.Canvas(frame, bg=BG_APP, highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<Configure>", self._draw_grid)  # redraw grid on resize
        self.canvas.bind("<Button-1>",  self._on_click)   # left-click: mode action
        self.canvas.bind("<Button-3>",  self._on_right_click)  # right-click: quick-edit

    def _draw_grid(self, event=None):
        """Draw a faint background grid; called on resize."""
        self.canvas.delete("grid")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        gap = 40
        for x in range(0, w, gap):
            self.canvas.create_line(x, 0, x, h, fill="#2a2a3e", tags="grid")
        for y in range(0, h, gap):
            self.canvas.create_line(0, y, w, y, fill="#2a2a3e", tags="grid")
        self.canvas.tag_lower("grid")

    def _build_formula_bar(self):
        """Create the formula input bar below the canvas."""
        bar = tk.Frame(self.root, bg=BG_NAV, pady=8)
        bar.pack(fill=tk.X, padx=8, pady=(5, 0))

        tk.Label(bar, text="CTL Formula:", fg=FG_SUB, bg=BG_NAV,
                 font=("Segoe UI", 10)).pack(side=tk.LEFT, padx=(10, 4))

        self.formula_entry = tk.Entry(
            bar, width=42, bg=BG_CARD, fg=FG_TEXT,
            insertbackground=FG_TEXT, relief=tk.FLAT,
            font=("Consolas", 11), bd=5)
        self.formula_entry.pack(side=tk.LEFT, padx=4)
        self.formula_entry.bind("<Return>", lambda _: self.check_formula())

        tk.Button(bar, text="  Check ✓  ", command=self.check_formula,
                  bg=COL_BLUE, fg=BG_NAV, relief=tk.FLAT,
                  font=("Segoe UI", 10, "bold"), padx=8, pady=4,
                  cursor="hand2", activebackground=COL_MAUVE).pack(side=tk.LEFT, padx=8)

        tk.Button(bar, text="⚗  Example", command=self.load_example,
                  bg=COL_MAUVE, fg=BG_NAV, relief=tk.FLAT,
                  font=("Segoe UI", 10), padx=8, pady=4,
                  cursor="hand2", activebackground=COL_PEACH).pack(side=tk.LEFT, padx=4)

        # Syntax cheat-sheet
        tk.Label(bar,
                 text="AX/EX p  AF/EF p  AG/EG p  A(p U q)  E(p U q)  ¬p  p L q  p V q  p→q",
                 fg=FG_MUTED, bg=BG_NAV, font=("Segoe UI", 9)
                 ).pack(side=tk.LEFT, padx=6)

    def _build_statusbar(self):
        """Create the status bar at the bottom showing context-sensitive hints."""
        self.status_var = tk.StringVar()
        bar = tk.Frame(self.root, bg=BG_PANEL, pady=4)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Label(bar, textvariable=self.status_var, fg=FG_MUTED, bg=BG_PANEL,
                 font=("Segoe UI", 9), anchor="w").pack(side=tk.LEFT, padx=12)
        self._update_status()

    # ══════════════════════════════════════════════════════════════════════════
    #  Mode management
    #  The app is always in one of four modes.  The mode controls what a
    #  left-click on the canvas DOES.
    # ══════════════════════════════════════════════════════════════════════════

    # Lookup table: mode name → hint text shown in the status bar.
    _STATUS = {
        "state":  "ADD STATE — click anywhere on the canvas to place a new state.",
        "arc":    "ADD ARC — click a source state, then click the target state (same state = self-loop).",
        "edit":   "EDIT STATE — click a state to set its propositions.",
        "delete": "DELETE STATE — click a state to remove it and all connected transitions.",
    }

    def set_mode(self, mode):
        """Switch editing mode; resets arc selection and updates UI."""
        self.mode = mode
        self.selected_state = None
        self._clear_selection_highlight()
        self._refresh_nav()
        self._update_status()

    def _update_status(self):
        """Push the hint text for the current mode into the status bar."""
        self.status_var.set(self._STATUS.get(self.mode, ""))

    def _clear_selection_highlight(self):
        """Reset all state circles back to their default blue outline.
        Called when switching modes or after a check result fades out."""
        for cid in self.states:
            self._recolor_state(cid)

    # ══════════════════════════════════════════════════════════════════════════
    #  Canvas event dispatch
    #  tkinter calls these when the user clicks on the canvas.
    # ══════════════════════════════════════════════════════════════════════════

    def _on_click(self, event):
        """Left-click dispatcher: routes to the handler for the active mode."""
        if self.mode == "state":
            self.create_state(event)
        elif self.mode == "arc":
            self.handle_arc_click(event)
        elif self.mode == "edit":
            self.edit_state(event)
        elif self.mode == "delete":
            self.delete_state(event)

    def _on_right_click(self, event):
        """Right-click shortcut to edit a state's propositions without switching mode."""
        old = self.mode
        self.mode = "edit"
        self.edit_state(event)
        self.mode = old
        self._refresh_nav()
        self._update_status()

    # ══════════════════════════════════════════════════════════════════════════
    #  Model building  –  methods that modify the Kripke structure
    # ══════════════════════════════════════════════════════════════════════════

    def create_state(self, event):
        """Place a new state circle at the clicked position."""
        r = 24
        x, y = event.x, event.y
        name = f"s{self.state_id}"
        self.state_id += 1

        cid = self.canvas.create_oval(
            x-r, y-r, x+r, y+r,
            fill=BG_CARD, outline=COL_BLUE, width=2)
        tid = self.canvas.create_text(
            x, y, text=name, fill=FG_TEXT, font=("Segoe UI", 10, "bold"))

        self.states[cid]        = name
        self.state_labels[name] = tid
        self.transitions[name]  = []
        self.propositions[name] = set()
        self.state_order.append(name)

    def get_state_at(self, x, y):
        """Return the canvas ID of the state circle under pixel (x, y), or None."""
        for item in reversed(self.canvas.find_overlapping(x-6, y-6, x+6, y+6)):
            if item in self.states:
                return item
        return None

    def handle_arc_click(self, event):
        """Handle a click in Arc mode.  Requires TWO clicks:
          1st click → select the source state (turns yellow).
          2nd click → select the target state, draw the arrow.
        Clicking the same state twice creates a self-loop.
        Duplicate arcs are silently ignored."""
        state = self.get_state_at(event.x, event.y)
        if not state:
            return

        if self.selected_state is None:
            # First click: select source state
            self.selected_state = state
            self.canvas.itemconfig(state, outline=COL_YELLOW, width=3)
            self.status_var.set("ADD ARC — source selected. Now click the target state.")
        else:
            # Second click: draw arc from source to target
            s1 = self.states[self.selected_state]
            s2 = self.states[state]

            if s1 == s2:
                if s1 not in self.transitions[s1]:  # avoid duplicate self-loop
                    self.transitions[s1].append(s1)
                    self._draw_self_loop(self.selected_state)
            elif s2 not in self.transitions[s1]:    # avoid duplicate arc
                self.transitions[s1].append(s2)
                self._draw_arrow(self.selected_state, state)

            self.canvas.itemconfig(self.selected_state, outline=COL_BLUE, width=2)
            self.selected_state = None
            self._update_status()

    def _draw_arrow(self, from_id, to_id):
        """Draw a directed arrow between two state circles.
        Shortens both ends by the circle radius so the arrowhead lands on the border."""
        x1, y1, x2, y2 = self.canvas.coords(from_id)
        x3, y3, x4, y4 = self.canvas.coords(to_id)
        cx1, cy1 = (x1+x2)/2, (y1+y2)/2
        cx2, cy2 = (x3+x4)/2, (y3+y4)/2

        # Unit vector scaled by radius to offset arrowhead from circle border
        r = 24
        dx, dy = cx2 - cx1, cy2 - cy1
        dist = math.hypot(dx, dy) or 1
        sx, sy = dx/dist*r, dy/dist*r

        self.canvas.create_line(
            cx1+sx, cy1+sy,
            cx2-sx, cy2-sy,
            arrow=tk.LAST, fill=COL_GREEN, width=2,
            arrowshape=(14, 16, 5), smooth=True, tags="arc")

    def _draw_self_loop(self, state_id):
        """Draw a small loop oval above a state to represent a self-transition."""
        x1, y1, x2, y2 = self.canvas.coords(state_id)
        cx = (x1+x2)/2
        cy = y1
        r = 16
        self.canvas.create_oval(
            cx-r, cy-r*2, cx+r, cy,
            outline=COL_GREEN, width=2, tags="arc")

    def _state_id_by_name(self, state_name):
        """Return the canvas oval ID for a given state name, or None."""
        for cid, name in self.states.items():
            if name == state_name:
                return cid
        return None

    def _redraw_arcs(self):
        """Delete all arc graphics and redraw from the transitions data."""
        self.canvas.delete("arc")
        for s1, targets in self.transitions.items():
            from_id = self._state_id_by_name(s1)
            if from_id is None:
                continue
            for s2 in targets:
                to_id = self._state_id_by_name(s2)
                if to_id is None:
                    continue
                if from_id == to_id:
                    self._draw_self_loop(from_id)
                else:
                    self._draw_arrow(from_id, to_id)

    def delete_state(self, event):
        """Remove the clicked state, its canvas items, and all connected transitions."""
        state = self.get_state_at(event.x, event.y)
        if not state:
            return

        name = self.states[state]
        if not messagebox.askyesno("Delete State", f"Delete state '{name}'?", parent=self.root):
            return

        text_id = self.state_labels.get(name)
        if text_id:
            self.canvas.delete(text_id)
        self.canvas.delete(state)

        self.states.pop(state, None)
        self.state_labels.pop(name, None)
        self.propositions.pop(name, None)
        self.state_order = [s for s in self.state_order if s != name]

        self.transitions.pop(name, None)
        for s in self.transitions:  # remove incoming transitions to this state
            self.transitions[s] = [t for t in self.transitions[s] if t != name]

        if self.selected_state == state:
            self.selected_state = None

        self._redraw_arcs()

    def edit_state(self, event):
        """Open a dialog to set the atomic propositions for the clicked state."""
        state = self.get_state_at(event.x, event.y)
        if not state:
            return

        name = self.states[state]
        cur = ", ".join(sorted(self.propositions[name]))

        prop = simpledialog.askstring(
            "Edit Propositions",
            f"Atomic propositions for  '{name}'  (comma-separated):\n"
            f"Leave blank to clear all.",
            initialvalue=cur,
            parent=self.root)

        if prop is not None:
            self.propositions[name] = {p.strip() for p in prop.split(",") if p.strip()}
            self._update_state_label(name)

        self._recolor_state(state)

    def _update_state_label(self, name):
        """Redraw the text inside the state circle: 's0' or 's0\n{p, q}'."""
        props = self.propositions[name]
        label = name + (f"\n{{{', '.join(sorted(props))}}}" if props else "")
        tid = self.state_labels.get(name)
        if tid:
            self.canvas.itemconfig(tid, text=label)

    def _recolor_state(self, cid):
        """Reset a state circle to its default appearance (dark fill, blue outline).
        Called after highlights from selection or formula results fade."""
        self.canvas.itemconfig(cid, fill=BG_CARD, outline=COL_BLUE, width=2)

    def clear_all(self):
        """Wipe the entire Kripke structure after confirmation."""
        if messagebox.askyesno("Clear All", "Remove all states and transitions?", parent=self.root):
            self.canvas.delete("all")
            self.states.clear()
            self.state_labels.clear()
            self.transitions.clear()
            self.propositions.clear()
            self.state_order.clear()
            self.state_id = 0
            self.selected_state = None
            self._draw_grid()

    # ══════════════════════════════════════════════════════════════════════════
    #  Formula checking  –  glue between the GUI and the CTL engine
    # ══════════════════════════════════════════════════════════════════════════

    def check_formula(self):
        """Evaluate the CTL formula, show the result, and flash satisfying states."""
        formula = self.formula_entry.get().strip()
        if not formula:
            messagebox.showwarning("No formula", "Please enter a CTL formula.", parent=self.root)
            return

        start_state = self._first_state_name()  # initial state for result reporting
        if not start_state:
            messagebox.showwarning("No states", "Create at least one state first.", parent=self.root)
            return

        try:
            sat = self.evaluate(formula)
        except Exception as exc:
            messagebox.showerror("Parse error", str(exc), parent=self.root)
            return

        holds = start_state in sat
        msg = (
            f"Formula:  {formula}\n\n"
            f"Start state (first created):  {start_state}\n"
            f"Satisfied by states:          {', '.join(sorted(sat)) or '(none)'}\n\n"
            f"Result at start state:  {'TRUE ✓' if holds else 'FALSE ✗'}"
        )

        messagebox.showinfo("Model Checking Result", msg, parent=self.root)
        self._flash_satisfied(sat)   # highlight satisfying states on canvas

    def _flash_satisfied(self, sat):
        """Highlight satisfying states green for 2.5 seconds, then restore."""
        for cid, name in self.states.items():
            if name in sat:
                self.canvas.itemconfig(cid, fill="#1e4a2e", outline=COL_GREEN, width=3)
        self.root.after(2500, self._clear_selection_highlight)

    # ══════════════════════════════════════════════════════════════════════════
    #  CTL formula engine
    #
    #  Pipeline:  raw string
    #               → _normalize_formula()   (text aliases → canonical symbols)
    #               → _tokenize()            (string → list of token strings)
    #               → _parse()               (tokens → AST tuple tree)
    #               → _eval_ast()            (AST → set of satisfying states)
    # ══════════════════════════════════════════════════════════════════════════

    def _first_state_name(self):
        """Return the name of the first state that was created (the initial state).
        Returns None if no states exist yet."""
        for name in self.state_order:
            if name in self.transitions:
                return name
        return None

    def _normalize_formula(self, text):
        """Convert the raw user-typed formula into a canonical form.

        This lets users type natural English or common symbols:
          'for all'  → A        'there exists' → E
          'next'     → X        'finally'      → F
          'globally' → G        'not'          → ¬
          'until'    → U        'and'          → L
          'or'       → V        '-->'          → →
          '!'        → ¬        '&&'           → L
          '||'       → V

        After this step the formula contains only the canonical single
        characters/symbols that the tokeniser understands.
        """
        f = text.strip()
        if not f:
            return f

        # Multi-word phrases must be replaced BEFORE single-word aliases
        # to avoid 'all' being matched inside 'for all'.
        f = re.sub(r"\bfor\s+all\b",     "A", f, flags=re.IGNORECASE)
        f = re.sub(r"\bthere\s+exists\b", "E", f, flags=re.IGNORECASE)

        f = re.sub(r"\bexists\b",    "E",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bnext\b",      "X",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bfinally\b",   "F",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bglobally\b",  "G",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bgenerally\b", "G",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bnot\b",       "¬",  f, flags=re.IGNORECASE)
        f = re.sub(r"\buntil\b",     "U",  f, flags=re.IGNORECASE)
        f = re.sub(r"\band\b",       "L",  f, flags=re.IGNORECASE)
        f = re.sub(r"\bor\b",        "V",  f, flags=re.IGNORECASE)

        f = f.replace("-->", "→").replace("->", "→").replace("=>", "→")
        f = f.replace("~", "¬").replace("!", "¬")
        f = f.replace("&&", "L").replace("/\\", "L").replace("∧", "L")
        f = f.replace("||", "V").replace("\\/", "V").replace("∨", "V")

        return " ".join(f.split())

    # ── Tokenizer ──────────────────────────────────────────────────────────────
    #
    # Token types produced:
    #   Compound CTL ops : "AX" "EX" "AF" "EF" "AG" "EG"   (emitted as 2-char str)
    #   Path quantifiers : "A"  "E"                         (standalone, before "(")
    #   Temporal ops     : "X"  "F"  "G"                    (bare; default → E-variant)
    #   Binary ops       : "U"  "L"  "V"  "→"
    #   Grouping / neg   : "("  ")"  "¬"
    #   Atoms / keywords : any identifier string
    # ──────────────────────────────────────────────────────────────────────────

    def _tokenize(self, formula):
        """Break the normalised formula string into a flat list of token strings.

        Examples:
          "AX p"     → ['AX', 'p']
          "A(p U q)" → ['A', '(', 'p', 'U', 'q', ')']
          "¬p L q"   → ['¬', 'p', 'L', 'q']
        """
        tokens = []
        i = 0
        while i < len(formula):
            c = formula[i]

            if c.isspace():
                i += 1
                continue

            # Two-char compound CTL operators must be checked before single-char
            if i + 1 < len(formula):
                two = (c + formula[i + 1]).upper()
                if two in ("AX", "EX", "AF", "EF", "AG", "EG"):
                    tokens.append(two)
                    i += 2
                    continue

            if c in "()¬→":
                tokens.append(c)
                i += 1
                continue

            if c == "|":
                tokens.append("V")
                i += 1
                if i < len(formula) and formula[i] == "|":
                    i += 1
                continue

            # Single-char operators: emit only if not followed by an identifier char
            nxt = formula[i + 1] if i + 1 < len(formula) else ""
            if c.upper() in ("U", "L", "V", "X", "F", "G", "A", "E"):
                if not (nxt.isalnum() or nxt == "_"):
                    tokens.append(c.upper())
                    i += 1
                    continue

            if c.isalpha() or c == "_":
                j = i + 1
                while j < len(formula) and (formula[j].isalnum() or formula[j] == "_"):
                    j += 1
                tokens.append(formula[i:j])
                i = j
                continue

            raise ValueError(f"Unexpected character: '{c}'")

        return tokens

    # ── Recursive-descent parser ───────────────────────────────────────────────
    #
    # Grammar:
    #   formula     ::= implication
    #   implication ::= or_expr ( '→' implication )?          (right-assoc)
    #   or_expr     ::= and_expr ( 'V' and_expr )*
    #   and_expr    ::= unary    ( 'L' unary    )*
    #   unary       ::= '¬' unary
    #               |  AX|EX|AF|EF|AG|EG  unary
    #               |  'A' '(' formula 'U' formula ')'
    #               |  'E' '(' formula 'U' formula ')'
    #               |  'X'|'F'|'G'  unary          (bare → EX / EF / EG)
    #               |  '(' formula ')'
    #               |  'true' | 'false' | atom
    # ──────────────────────────────────────────────────────────────────────────

    def _parse(self, tokens):
        """Parse tokens into an AST tuple.
          "AG p" → ('ag', ('atom', 'p'))
          "p L q" → ('and', ('atom','p'), ('atom','q'))
        """
        self._tok = tokens
        self._pos = 0
        expr = self._parse_implication()
        if self._pos != len(self._tok):
            raise ValueError(
                f"Unexpected token '{self._tok[self._pos]}' near end of formula")
        return expr

    def _peek(self):
        """Return the current token without consuming it, or None at end."""
        return self._tok[self._pos] if self._pos < len(self._tok) else None

    def _eat(self, expected=None):
        """Consume and return the current token; raises if it doesn't match expected."""
        tok = self._peek()
        if tok is None:
            raise ValueError("Unexpected end of formula")
        if expected is not None and tok != expected:
            raise ValueError(f"Expected '{expected}' but found '{tok}'")
        self._pos += 1
        return tok

    # Precedence (tightest → loosest):  unary/CTL ops > AND (L) > OR (V) > implication (→)

    def _parse_implication(self):
        """p → q  (right-associative)."""
        left = self._parse_or()
        if self._peek() == "→":
            self._eat("→")
            return ("imp", left, self._parse_implication())
        return left

    def _parse_or(self):
        """p V q V r  (left-associative)."""
        left = self._parse_and()
        while self._peek() == "V":
            self._eat("V")
            left = ("or", left, self._parse_and())
        return left

    def _parse_and(self):
        """p L q L r  (left-associative)."""
        left = self._parse_unary()
        while self._peek() == "L":
            self._eat("L")
            left = ("and", left, self._parse_unary())
        return left

    def _parse_unary(self):
        """Handle prefix/unary operators, atoms, and parenthesised expressions."""
        tok = self._peek()

        if tok == "¬":
            self._eat("¬")
            return ("not", self._parse_unary())

        # Compound CTL operators: AX, EX, AF, EF, AG, EG
        if tok in ("AX", "EX", "AF", "EF", "AG", "EG"):
            self._eat(tok)
            return (tok.lower(), self._parse_unary())

        # A(φ U ψ) or E(φ U ψ) — path-quantified Until
        if tok in ("A", "E"):
            q = self._eat(tok)
            self._eat("(")
            left  = self._parse_implication()
            self._eat("U")
            right = self._parse_implication()
            self._eat(")")
            return ("au" if q == "A" else "eu", left, right)

        # Bare X / F / G without explicit quantifier → default to existential
        if tok == "X":
            self._eat("X")
            return ("ex", self._parse_unary())
        if tok == "F":
            self._eat("F")
            return ("ef", self._parse_unary())
        if tok == "G":
            self._eat("G")
            return ("eg", self._parse_unary())

        if tok == "(":
            self._eat("(")
            expr = self._parse_implication()
            self._eat(")")
            return expr

        if tok is None:
            raise ValueError("Formula ended unexpectedly")

        word = self._eat()
        if word == "true":  return ("true",)
        if word == "false": return ("false",)
        return ("atom", word)

    # ── AST evaluator (returns the set of states satisfying the formula) ───────
    #
    # Key reductions (per requirement):
    #   EF φ  =  E(true U φ)   →  _eu(S, φ, S)
    #   AF φ  =  A(true U φ)   →  _au(S, φ, S)
    #   EG φ  =  ¬AF(¬φ)       →  S − _au(S, S−φ, S)
    #   AG φ  =  ¬EF(¬φ)       →  S − _eu(S, S−φ, S)
    # ──────────────────────────────────────────────────────────────────────────

    def _eval_ast(self, node, S):
        """Recursively evaluate an AST node; returns the set of states in S satisfying it.

        S = complete set of state names.  Semantics:  M,s ⊨ φ  iff  s ∈ result.

        Key reductions:
          EF φ = E(true U φ)      AF φ = A(true U φ)
          EG φ = ¬AF(¬φ)          AG φ = ¬EF(¬φ)
        """
        kind = node[0]

        # ── Propositional base cases ───────────────────────────────────────────
        if kind == "atom":  return {s for s in S if node[1] in self.propositions[s]}
        if kind == "true":  return set(S)
        if kind == "false": return set()

        # ── Boolean connectives ────────────────────────────────────────────────
        if kind == "not":   return S - self._eval_ast(node[1], S)
        if kind == "and":   return self._eval_ast(node[1], S) & self._eval_ast(node[2], S)
        if kind == "or":    return self._eval_ast(node[1], S) | self._eval_ast(node[2], S)
        if kind == "imp":   return (S - self._eval_ast(node[1], S)) | self._eval_ast(node[2], S)  # ¬φ ∨ ψ

        # ── Next-time operators ────────────────────────────────────────────────
        if kind == "ex":    return self._ex(self._eval_ast(node[1], S), S)   # ∃ next-state with φ
        if kind == "ax":    return self._ax(self._eval_ast(node[1], S), S)   # ∀ next-states with φ

        # ── Eventually / Globally (reduced to Until) ───────────────────────────
        if kind == "ef":    return self._eu(S, self._eval_ast(node[1], S), S)          # E(true U φ)
        if kind == "af":    return self._au(S, self._eval_ast(node[1], S), S)          # A(true U φ)
        if kind == "eg":                                                                # ¬AF(¬φ)
            phi = self._eval_ast(node[1], S)
            return S - self._au(S, S - phi, S)
        if kind == "ag":                                                                # ¬EF(¬φ)
            phi = self._eval_ast(node[1], S)
            return S - self._eu(S, S - phi, S)

        # ── Until operators ────────────────────────────────────────────────────
        if kind == "eu":    return self._eu(self._eval_ast(node[1], S), self._eval_ast(node[2], S), S)
        if kind == "au":    return self._au(self._eval_ast(node[1], S), self._eval_ast(node[2], S), S)

        raise ValueError(f"Unsupported formula node kind: '{kind}'")

    def evaluate(self, f):
        """Evaluate a raw formula string; returns the set of satisfying state names."""
        f      = self._normalize_formula(f)
        tokens = self._tokenize(f)
        ast    = self._parse(tokens)
        S      = set(self.transitions.keys())
        return self._eval_ast(ast, S)

    # ── Fixpoint helpers (operate on state-name sets, not canvas IDs) ──────────

    def _ex(self, z, S):
        """EX z — states in S with at least one successor in z."""
        return {s for s in S if any(t in z for t in self.transitions[s])}

    def _ax(self, z, S):
        """AX z — states in S where ALL successors are in z (deadlock states excluded)."""
        return {s for s in S
                if self.transitions[s] and all(t in z for t in self.transitions[s])}

    def _eu(self, p, q, S):
        """E(p U q) — least fixpoint: Z = q ∪ (p ∩ EX Z).
        Iteratively adds states that satisfy p and can reach a Z-state in one step.
        """
        z = set(q)
        while True:
            nz = z | (p & self._ex(z, S))
            if nz == z:
                return z
            z = nz

    def _au(self, p, q, S):
        """A(p U q) — least fixpoint: Z = q ∪ (p ∩ AX Z).
        Like EU but uses AX: every successor must be in Z, ensuring ALL paths satisfy p U q.
        """
        z = set(q)
        while True:
            nz = z | (p & self._ax(z, S))
            if nz == z:
                return z
            z = nz


    # ══════════════════════════════════════════════════════════════════════════
    #  Built-in example
    # ══════════════════════════════════════════════════════════════════════════

    def load_example(self):
        """Pre-load a small 3-state Kripke structure:

          s0 ──→ s1 ──→ s2 ↺
          s0={}  s1={p}  s2={p,q}

        Interesting formulas to try:
          EX p / AX p   → {s0,s1,s2}
          EF q / AF q   → {s0,s1,s2}
          AG p / EG p   → {s1,s2}
          A(p U q) / E(p U q) → {s1,s2}
        """
        self.canvas.delete("all")
        self.states.clear()
        self.state_labels.clear()
        self.transitions.clear()
        self.propositions.clear()
        self.state_order.clear()
        self.state_id = 0
        self.selected_state = None
        self._draw_grid()

        r = 24
        nodes = [
            ("s0", 180, 280, set()),
            ("s1", 420, 280, {"p"}),
            ("s2", 660, 280, {"p", "q"}),
        ]
        for name, x, y, props in nodes:
            cid = self.canvas.create_oval(
                x - r, y - r, x + r, y + r,
                fill=BG_CARD, outline=COL_BLUE, width=2)
            tid = self.canvas.create_text(
                x, y, text=name, fill=FG_TEXT, font=("Segoe UI", 10, "bold"))
            self.states[cid]        = name
            self.state_labels[name] = tid
            self.transitions[name]  = []
            self.propositions[name] = props
            self.state_order.append(name)
            self.state_id += 1
            self._update_state_label(name)

        self.transitions["s0"].append("s1")  # s0 → s1
        self.transitions["s1"].append("s2")  # s1 → s2
        self.transitions["s2"].append("s2")  # s2 → s2 (self-loop)
        self._redraw_arcs()

        # Pre-fill a meaningful formula so the user can hit Check straight away.
        self.formula_entry.delete(0, tk.END)
        self.formula_entry.insert(0, "AF q")
        self.status_var.set(
            "Example loaded: s0 → s1 → s2 ↺  |  s1={p}  s2={p,q}  |  "
            "Try: EX p · AX p · EF q · AG p · EG p · A(p U q)")


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    root = tk.Tk()
    root.geometry("1060x700")
    root.minsize(820, 560)
    CTLChecker(root)
    root.mainloop()