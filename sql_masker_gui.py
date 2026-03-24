import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import json
import sql_masker
import sqlglot
from pygments import lexers, lex
from pygments.token import Token
import ctypes

# --- Dark Mode Colors ---
BG_COLOR = "#1e1e1e"
FG_COLOR = "#d4d4d4"
HEADER_BG = "#2d2d2d"
TEXT_BG = "#252526"
BTN_BG = "#333333"
BTN_FG = "#ffffff"
HIGHLIGHT_BG = "#264f78"
ACCENT_COLOR = "#007acc"

# --- Syntax Highlighting Colors ---
TOKEN_COLORS = {
    Token.Keyword: "#569cd6",        # Blue
    Token.Keyword.Reserved: "#569cd6",
    Token.Keyword.Declaration: "#569cd6",
    Token.Name: "#9cdcfe",           # Light Blue
    Token.Name.Builtin: "#dcdcaa",   # Yellow (Functions)
    Token.Name.Function: "#dcdcaa",
    Token.Name.Variable: "#9cdcfe",
    Token.Literal.String: "#ce9178", # Orange
    Token.Literal.Number: "#b5cea8", # Light Green
    Token.Comment: "#6a9955",        # Green
    Token.Comment.Single: "#6a9955",
    Token.Comment.Multiline: "#6a9955",
    Token.Operator: "#d4d4d4",
    Token.Punctuation: "#d4d4d4",
    Token.Text: "#d4d4d4",
}

class SQLMaskerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("SQL Masker GUI")
        self.root.geometry("1100x750")
        self.root.configure(bg=BG_COLOR)
        
        # Start fully expanded (maximized)
        try:
            self.root.state('zoomed')
        except:
            pass
        
        # Apply dark title bar (Windows only)
        self.apply_dark_title_bar()
        
        self.mapping = {}
        self.reverse_mapping = {}
        self.debounce_timer = None
        self.is_syncing = False
        self.last_focused = "left"
        self.lexer = lexers.SqlLexer()
        
        self.setup_styles()
        self.create_widgets()
        self.setup_tags(self.left_text)
        self.setup_tags(self.right_text)
        
        # Center the sash after the window is drawn
        self.root.after(100, self.center_sash)

    def apply_dark_title_bar(self):
        """Try to set the title bar to dark mode on Windows."""
        try:
            self.root.update()
            # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Windows 11) or 19 (Windows 10)
            # We try 20 first, as it covers modern Win10/11
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)
        except Exception:
            pass

    def center_sash(self):
        """Places the divider exactly in the middle."""
        width = self.paned_window.winfo_width()
        self.paned_window.sash_place(0, width // 2, 0)

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure("TFrame", background=HEADER_BG)
        style.configure("TLabel", background=HEADER_BG, foreground=FG_COLOR, font=("Segoe UI", 10))
        style.configure("Header.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Status.TLabel", background=BG_COLOR, foreground="#999999", font=("Segoe UI", 9))
        
        self.root.option_add("*TCombobox*Listbox.background", TEXT_BG)
        self.root.option_add("*TCombobox*Listbox.foreground", FG_COLOR)
        self.root.option_add("*TCombobox*Listbox.selectBackground", HIGHLIGHT_BG)

    def create_widgets(self):
        # Toolbar
        self.toolbar = tk.Frame(self.root, bg=HEADER_BG, pady=5)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        
        self.load_btn = tk.Button(self.toolbar, text="Load mapping.json", command=self.load_mapping,
                                 bg=ACCENT_COLOR, fg=BTN_FG, activebackground="#005a9e", 
                                 activeforeground=BTN_FG, relief=tk.FLAT, padx=10)
        self.load_btn.pack(side=tk.LEFT, padx=10, pady=5)
        
        self.dialect_label = tk.Label(self.toolbar, text="Dialect:", bg=HEADER_BG, fg=FG_COLOR)
        self.dialect_label.pack(side=tk.LEFT, padx=(20, 5))
        
        self.dialect_var = tk.StringVar(value="None")
        dialects = ["None", "postgres", "snowflake", "bigquery", "mysql", "oracle", "sqlite", "tsql"]
        self.dialect_menu = tk.OptionMenu(self.toolbar, self.dialect_var, *dialects, command=self.on_dialect_change)
        self.dialect_menu.config(bg=BTN_BG, fg=BTN_FG, activebackground=BTN_BG, activeforeground=BTN_FG, 
                                 relief=tk.FLAT, highlightthickness=0, indicatoron=0)
        self.dialect_menu["menu"].config(bg=BTN_BG, fg=BTN_FG, tearoff=0)
        self.dialect_menu.pack(side=tk.LEFT, padx=5)

        self.format_btn = tk.Button(self.toolbar, text="Format Current", command=self.format_active,
                                   bg=BTN_BG, fg=BTN_FG, activebackground="#404040", 
                                   activeforeground=BTN_FG, relief=tk.FLAT, padx=10)
        self.format_btn.pack(side=tk.LEFT, padx=20, pady=5)
        
        # Status Bar
        self.status_var = tk.StringVar(value="Ready")
        self.status_bar = tk.Label(self.root, textvariable=self.status_var, bg=BG_COLOR, fg="#858585", 
                                  anchor=tk.W, padx=10, pady=2)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # Main content
        self.paned_window = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, bg=BG_COLOR, 
                                          sashwidth=4, bd=0, handlesize=0)
        self.paned_window.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Left side: Unmasked
        self.left_frame = tk.Frame(self.paned_window, bg=BG_COLOR)
        self.left_label = tk.Label(self.left_frame, text="Unmasked SQL (Proprietary)", 
                                  bg=BG_COLOR, fg=FG_COLOR, font=("Segoe UI", 10, "bold"))
        self.left_label.pack(pady=(0, 5))
        
        self.left_text = tk.Text(self.left_frame, undo=True, wrap=tk.NONE, 
                                bg=TEXT_BG, fg=FG_COLOR, insertbackground=FG_COLOR,
                                selectbackground=HIGHLIGHT_BG, font=("Consolas", 11),
                                bd=0, padx=10, pady=10)
        self.left_text.pack(fill=tk.BOTH, expand=True)
        self.paned_window.add(self.left_frame)
        
        # Right side: Masked
        self.right_frame = tk.Frame(self.paned_window, bg=BG_COLOR)
        self.right_label = tk.Label(self.right_frame, text="Masked SQL (Generic)", 
                                   bg=BG_COLOR, fg=FG_COLOR, font=("Segoe UI", 10, "bold"))
        self.right_label.pack(pady=(0, 5))
        
        self.right_text = tk.Text(self.right_frame, undo=True, wrap=tk.NONE, 
                                 bg=TEXT_BG, fg=FG_COLOR, insertbackground=FG_COLOR,
                                 selectbackground=HIGHLIGHT_BG, font=("Consolas", 11),
                                 bd=0, padx=10, pady=10)
        self.right_text.pack(fill=tk.BOTH, expand=True)
        self.paned_window.add(self.right_frame)
        
        # Bindings
        self.left_text.bind("<<Modified>>", lambda e: self.on_text_modified("left"))
        self.right_text.bind("<<Modified>>", lambda e: self.on_text_modified("right"))
        self.left_text.bind("<FocusIn>", lambda e: self.set_last_focused("left"))
        self.right_text.bind("<FocusIn>", lambda e: self.set_last_focused("right"))

    def setup_tags(self, text_widget):
        for token, color in TOKEN_COLORS.items():
            tag_name = str(token)
            text_widget.tag_configure(tag_name, foreground=color)

    def apply_highlighting(self, side):
        text_widget = self.left_text if side == "left" else self.right_text
        content = text_widget.get("1.0", tk.END)
        
        for token in TOKEN_COLORS.keys():
            text_widget.tag_remove(str(token), "1.0", tk.END)
            
        row = 1
        col = 0
        for ttype, value in lex(content, self.lexer):
            match_type = None
            temp_type = ttype
            while temp_type is not Token:
                if temp_type in TOKEN_COLORS:
                    match_type = temp_type
                    break
                temp_type = temp_type.parent
            
            lines = value.split('\n')
            for i, line in enumerate(lines):
                if match_type:
                    start_pos = f"{row}.{col}"
                    end_pos = f"{row}.{col + len(line)}"
                    text_widget.tag_add(str(match_type), start_pos, end_pos)
                
                if i < len(lines) - 1:
                    row += 1
                    col = 0
                else:
                    col += len(line)

    def set_last_focused(self, side):
        self.last_focused = side

    def on_dialect_change(self, *args):
        self.trigger_sync("left")

    def load_mapping(self):
        file_path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not file_path:
            return
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
                self.mapping = {str(k).lower(): str(v) for k, v in data.items()}
                self.reverse_mapping = {str(v).lower(): str(k) for k, v in self.mapping.items() if v}
            self.status_var.set(f"Loaded mapping with {len(self.mapping)} entries.")
            self.trigger_sync("left")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load mapping: {e}")

    def on_text_modified(self, side):
        widget = self.left_text if side == "left" else self.right_text
        if widget.edit_modified():
            if not self.is_syncing:
                self.trigger_sync(side)
            widget.edit_modified(False)

    def trigger_sync(self, source_side):
        if self.debounce_timer:
            self.root.after_cancel(self.debounce_timer)
        self.debounce_timer = self.root.after(300, lambda: self.perform_sync(source_side))

    def format_active(self):
        side = self.last_focused
        widget = self.left_text if side == "left" else self.right_text
        content = widget.get("1.0", tk.END).strip()
        if not content: return
            
        try:
            dialect = self.dialect_var.get()
            if dialect == "None": dialect = None
            formatted = sql_masker.mask_sql(content, {}, dialect=dialect, pretty=True)
            
            self.is_syncing = True
            widget.delete("1.0", tk.END)
            widget.insert("1.0", formatted)
            self.apply_highlighting(side)
            widget.edit_modified(False)
            self.is_syncing = False
            self.status_var.set("Formatted current side")
        except Exception as e:
            self.status_var.set(f"Format error: {str(e)}")

    def perform_sync(self, source_side):
        if self.is_syncing: return
        
        source_widget = self.left_text if source_side == "left" else self.right_text
        target_widget = self.right_text if source_side == "left" else self.left_text
        active_map = self.mapping if source_side == "left" else self.reverse_mapping
        target_side = "right" if source_side == "left" else "left"
        
        content = source_widget.get("1.0", tk.END).strip()
        self.apply_highlighting(source_side)
        
        if not content:
            self.is_syncing = True
            target_widget.delete("1.0", tk.END)
            target_widget.edit_modified(False)
            self.is_syncing = False
            return

        if not active_map and source_side == "left":
            return

        self.is_syncing = True
        self.status_var.set("Processing...")
        self.root.update_idletasks()
        
        try:
            dialect = self.dialect_var.get()
            if dialect == "None": dialect = None
            processed = sql_masker.mask_sql(content, active_map, dialect=dialect, pretty=True)
            
            target_widget.delete("1.0", tk.END)
            target_widget.insert("1.0", processed)
            self.apply_highlighting(target_side)
            target_widget.edit_modified(False)
            self.status_var.set("Ready")
        except sqlglot.errors.ParseError:
            self.status_var.set("Parsing error (incomplete SQL)...")
        except Exception as e:
            self.status_var.set(f"Error: {str(e)}")
        finally:
            self.is_syncing = False

if __name__ == "__main__":
    root = tk.Tk()
    try:
        root.option_add("*Font", "{Segoe UI} 10")
    except:
        pass
    app = SQLMaskerGUI(root)
    root.mainloop()
