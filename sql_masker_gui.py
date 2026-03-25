import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import json
import sql_masker
import sqlglot
from pygments import lexers, lex
from pygments.token import Token
import ctypes
import os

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
    Token.Keyword: "#569cd6",
    Token.Keyword.Reserved: "#569cd6",
    Token.Keyword.Declaration: "#569cd6",
    Token.Name: "#9cdcfe",
    Token.Name.Builtin: "#dcdcaa",
    Token.Name.Function: "#dcdcaa",
    Token.Name.Variable: "#9cdcfe",
    Token.Name.Tag: "#569cd6", # Added for JSON keys
    Token.Literal.String: "#ce9178",
    Token.Literal.Number: "#b5cea8",
    Token.Comment: "#6a9955",
    Token.Comment.Single: "#6a9955",
    Token.Comment.Multiline: "#6a9955",
    Token.Operator: "#d4d4d4",
    Token.Punctuation: "#d4d4d4",
    Token.Text: "#d4d4d4",
    Token.Literal.String.Double: "#ce9178", # Added for JSON strings
}

class SQLMaskerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("SQL Masker GUI")
        self.root.geometry("1200x850")
        self.root.configure(bg=BG_COLOR)
        
        try:
            self.root.state('zoomed')
        except:
            pass
        
        self.apply_dark_title_bar()
        
        self.mapping = {}
        self.reverse_mapping = {}
        self.mapping_file_path = None
        self.debounce_timer = None
        self.is_syncing = False
        self.is_syncing_scroll = False
        self.last_focused = "left_sql"
        self.sql_lexer = lexers.SqlLexer()
        self.json_lexer = lexers.JsonLexer()
        
        self.setup_styles()
        self.create_widgets()
        
        # Setup tags for all text widgets
        for w in [self.left_sql_text, self.right_sql_text, self.left_misc_text, self.right_misc_text, self.mapping_text]:
            self.setup_tags(w)
        
        self.root.after(100, self.center_sashes)

    def apply_dark_title_bar(self):
        try:
            self.root.update()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)
        except Exception:
            pass

    def center_sashes(self):
        width = self.main_paned.winfo_width()
        height = self.main_paned.winfo_height()
        # Horizontal sashes
        self.top_paned.sash_place(0, width // 2, 0)
        self.bottom_paned.sash_place(0, width // 2, 0)
        # Vertical sash
        self.main_paned.sash_place(0, 0, height // 2)

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("TFrame", background=HEADER_BG)
        style.configure("TLabel", background=HEADER_BG, foreground=FG_COLOR, font=("Segoe UI", 10))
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

        self.edit_mapping_btn = tk.Button(self.toolbar, text="Edit mappings", command=self.toggle_mapping_editor,
                                         bg=BTN_BG, fg=BTN_FG, activebackground="#404040", 
                                         activeforeground=BTN_FG, relief=tk.FLAT, padx=10)
        self.edit_mapping_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.dialect_label = tk.Label(self.toolbar, text="Dialect:", bg=HEADER_BG, fg=FG_COLOR)
        self.dialect_label.pack(side=tk.LEFT, padx=(20, 5))
        
        self.dialect_var = tk.StringVar(value="None")
        dialects = ["None", "postgres", "snowflake", "bigquery", "mysql", "oracle", "sqlite", "tsql"]
        self.dialect_menu = tk.OptionMenu(self.toolbar, self.dialect_var, *dialects, command=self.on_dialect_change)
        self.dialect_menu.config(bg=BTN_BG, fg=BTN_FG, activebackground=BTN_BG, activeforeground=BTN_FG, 
                                 relief=tk.FLAT, highlightthickness=0, indicatoron=0)
        self.dialect_menu["menu"].config(bg=BTN_BG, fg=BTN_FG, tearoff=0)
        self.dialect_menu.pack(side=tk.LEFT, padx=5)

        self.format_btn = tk.Button(self.toolbar, text="Format Current SQL", command=self.format_active_sql,
                                   bg=BTN_BG, fg=BTN_FG, activebackground="#404040", 
                                   activeforeground=BTN_FG, relief=tk.FLAT, padx=10)
        self.format_btn.pack(side=tk.LEFT, padx=20, pady=5)
        
        # Status Bar
        self.status_var = tk.StringVar(value="Ready")
        self.status_bar = tk.Label(self.root, textvariable=self.status_var, bg=BG_COLOR, fg="#858585", 
                                  anchor=tk.W, padx=10, pady=2)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # Main Vertical PanedWindow (SQL & Misc view)
        self.main_paned = tk.PanedWindow(self.root, orient=tk.VERTICAL, bg=BG_COLOR, sashwidth=4, bd=0)
        self.main_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Top Section: SQL
        self.top_paned = tk.PanedWindow(self.main_paned, orient=tk.HORIZONTAL, bg=BG_COLOR, sashwidth=4, bd=0)
        self.main_paned.add(self.top_paned)

        # Left SQL
        self.left_sql_frame = self.create_text_frame(self.top_paned, "Unmasked SQL (Proprietary)", "left_sql")
        self.left_sql_text = self.left_sql_frame.text
        self.top_paned.add(self.left_sql_frame)

        # Right SQL
        self.right_sql_frame = self.create_text_frame(self.top_paned, "Masked SQL (Generic)", "right_sql")
        self.right_sql_text = self.right_sql_frame.text
        self.top_paned.add(self.right_sql_frame)

        # Bottom Section: Misc (Simple Replace)
        self.bottom_paned = tk.PanedWindow(self.main_paned, orient=tk.HORIZONTAL, bg=BG_COLOR, sashwidth=4, bd=0)
        self.main_paned.add(self.bottom_paned)

        # Left Misc
        self.left_misc_frame = self.create_text_frame(self.bottom_paned, "Unmasked Misc (Text/Errors)", "left_misc")
        self.left_misc_text = self.left_misc_frame.text
        self.bottom_paned.add(self.left_misc_frame)

        # Right Misc
        self.right_misc_frame = self.create_text_frame(self.bottom_paned, "Masked Misc (Text/Errors)", "right_misc")
        self.right_misc_text = self.right_misc_frame.text
        self.bottom_paned.add(self.right_misc_frame)

        # Mapping Editor View (Initially hidden)
        self.mapping_editor_frame = tk.Frame(self.root, bg=BG_COLOR)
        label = tk.Label(self.mapping_editor_frame, text="Edit mapping.json", bg=BG_COLOR, fg=FG_COLOR, font=("Segoe UI", 10, "bold"))
        label.pack(pady=(0, 5))
        
        self.mapping_text = tk.Text(self.mapping_editor_frame, undo=True, wrap=tk.NONE, 
                                  bg=TEXT_BG, fg=FG_COLOR, insertbackground=FG_COLOR,
                                  selectbackground=HIGHLIGHT_BG, font=("Consolas", 11),
                                  bd=0, padx=10, pady=10)
        self.mapping_text.pack(fill=tk.BOTH, expand=True)
        self.mapping_text.bind("<<Modified>>", lambda e: self.on_mapping_modified())
        
        # Bind sync scrolling
        for side in ["left_sql", "right_sql", "left_misc", "right_misc"]:
            w = self.get_widget_by_id(side)
            w.config(yscrollcommand=lambda *args, s=side: self.sync_scroll(s, "y", *args))
            w.config(xscrollcommand=lambda *args, s=side: self.sync_scroll(s, "x", *args))

    def toggle_mapping_editor(self):
        if self.mapping_editor_frame.winfo_viewable():
            # If there's a pending save, do it now
            if self.debounce_timer:
                self.root.after_cancel(self.debounce_timer)
                self.debounce_timer = None
                self.perform_mapping_save()
            
            # Back to main view
            self.mapping_editor_frame.pack_forget()
            self.main_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            self.edit_mapping_btn.config(text="Edit mappings", bg=BTN_BG)
            
            # Immediately re-process both views
            self.perform_sync("left_sql")
            self.perform_sync("left_misc")
        else:
            # Show mapping editor
            if not self.mapping_file_path:
                messagebox.showwarning("Warning", "No mapping file loaded.")
                return
            
            self.main_paned.pack_forget()
            self.mapping_editor_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
            self.edit_mapping_btn.config(text="Back to SQL", bg=ACCENT_COLOR)
            
            # Load current content
            with open(self.mapping_file_path, 'r') as f:
                content = f.read()
            
            self.is_syncing = True
            self.mapping_text.delete("1.0", tk.END)
            self.mapping_text.insert("1.0", content)
            self.apply_highlighting("mapping")
            self.mapping_text.edit_modified(False)
            self.is_syncing = False

    def sync_scroll(self, side_id, orient, *args):
        if self.is_syncing_scroll or self.is_syncing:
            return
        self.is_syncing_scroll = True
        try:
            target_id = {
                "left_sql": "right_sql",
                "right_sql": "left_sql",
                "left_misc": "right_misc",
                "right_misc": "left_misc"
            }[side_id]
            target_widget = self.get_widget_by_id(target_id)
            if orient == "y":
                target_widget.yview_moveto(args[0])
            else:
                target_widget.xview_moveto(args[0])
        finally:
            self.is_syncing_scroll = False

    def create_text_frame(self, parent, label_text, side_id):
        frame = tk.Frame(parent, bg=BG_COLOR)
        label = tk.Label(frame, text=label_text, bg=BG_COLOR, fg=FG_COLOR, font=("Segoe UI", 10, "bold"))
        label.pack(pady=(0, 5))
        
        text = tk.Text(frame, undo=True, wrap=tk.NONE, 
                      bg=TEXT_BG, fg=FG_COLOR, insertbackground=FG_COLOR,
                      selectbackground=HIGHLIGHT_BG, font=("Consolas", 11),
                      bd=0, padx=10, pady=10)
        text.pack(fill=tk.BOTH, expand=True)
        
        text.bind("<<Modified>>", lambda e: self.on_text_modified(side_id))
        text.bind("<FocusIn>", lambda e: self.set_last_focused(side_id))
        
        # Word navigation and deletion
        text.bind("<Control-BackSpace>", self.ctrl_backspace)
        text.bind("<Control-Left>", lambda e: self.skip_word(e, -1))
        text.bind("<Control-Right>", lambda e: self.skip_word(e, 1))
        
        frame.text = text
        return frame

    def ctrl_backspace(self, event):
        widget = event.widget
        if widget.tag_ranges("sel"):
            widget.delete("sel.first", "sel.last")
        else:
            widget.delete("insert -1c wordstart", "insert")
        return "break"

    def skip_word(self, event, direction):
        widget = event.widget
        if direction == -1:
            widget.mark_set("insert", "insert -1c wordstart")
        else:
            widget.mark_set("insert", "insert wordend +1c")
        return "break"

    def setup_tags(self, text_widget):
        for token, color in TOKEN_COLORS.items():
            text_widget.tag_configure(str(token), foreground=color)

    def apply_highlighting(self, side_id):
        text_widget = self.get_widget_by_id(side_id)
        content = text_widget.get("1.0", tk.END)
        for token in TOKEN_COLORS.keys():
            text_widget.tag_remove(str(token), "1.0", tk.END)
        
        lexer = self.json_lexer if side_id == "mapping" else self.sql_lexer
        
        row = 1
        col = 0
        for ttype, value in lex(content, lexer):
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
                    text_widget.tag_add(str(match_type), f"{row}.{col}", f"{row}.{col + len(line)}")
                if i < len(lines) - 1:
                    row += 1
                    col = 0
                else:
                    col += len(line)

    def get_widget_by_id(self, side_id):
        return {
            "left_sql": self.left_sql_text,
            "right_sql": self.right_sql_text,
            "left_misc": self.left_misc_text,
            "right_misc": self.right_misc_text,
            "mapping": self.mapping_text
        }[side_id]

    def set_last_focused(self, side_id):
        self.last_focused = side_id

    def on_dialect_change(self, *args):
        self.trigger_sync("left_sql")

    def load_mapping(self):
        file_path = filedialog.askopenfilename(filetypes=[("JSON files", "*.json")])
        if not file_path: return
        self.mapping_file_path = file_path
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)
                self.mapping = {str(k).lower(): str(v) for k, v in data.items()}
                self.reverse_mapping = {str(v).lower(): str(k) for k, v in self.mapping.items() if v}
            self.status_var.set(f"Loaded {os.path.basename(file_path)} with {len(self.mapping)} entries.")
            self.trigger_sync("left_sql")
            self.trigger_sync("left_misc")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load mapping: {e}")

    def on_text_modified(self, side_id):
        widget = self.get_widget_by_id(side_id)
        if widget.edit_modified():
            if not self.is_syncing:
                self.trigger_sync(side_id)
            widget.edit_modified(False)

    def on_mapping_modified(self):
        if self.mapping_text.edit_modified():
            if not self.is_syncing:
                self.trigger_mapping_save()
            self.mapping_text.edit_modified(False)

    def trigger_mapping_save(self):
        if self.debounce_timer:
            self.root.after_cancel(self.debounce_timer)
        self.debounce_timer = self.root.after(500, self.perform_mapping_save)

    def perform_mapping_save(self):
        if not self.mapping_file_path: return
        content = self.mapping_text.get("1.0", tk.END).strip()
        if not content: return
        
        try:
            # Validate JSON before saving
            data = json.loads(content)
            with open(self.mapping_file_path, 'w') as f:
                json.dump(data, f, indent=4)
            
            # Update internal mapping
            self.mapping = {str(k).lower(): str(v) for k, v in data.items()}
            self.reverse_mapping = {str(v).lower(): str(k) for k, v in self.mapping.items() if v}
            
            self.apply_highlighting("mapping")
            self.status_var.set(f"Mapping saved and updated ({len(self.mapping)} entries)")
            
            # Re-sync main views if they are visible
            if self.main_paned.winfo_viewable():
                self.perform_sync("left_sql")
                self.perform_sync("left_misc")
        except json.JSONDecodeError as e:
            self.status_var.set(f"JSON Error: {str(e)}")
        except Exception as e:
            self.status_var.set(f"Save Error: {str(e)}")

    def trigger_sync(self, source_id):
        if self.debounce_timer:
            self.root.after_cancel(self.debounce_timer)
        self.debounce_timer = self.root.after(300, lambda: self.perform_sync(source_id))

    def format_active_sql(self):
        if "sql" not in self.last_focused: return
        widget = self.get_widget_by_id(self.last_focused)
        content = widget.get("1.0", tk.END).strip()
        if not content: return
        try:
            dialect = self.dialect_var.get()
            if dialect == "None": dialect = None
            formatted = sql_masker.mask_sql(content, {}, dialect=dialect, pretty=True, tabs=True)
            self.is_syncing = True
            widget.delete("1.0", tk.END)
            widget.insert("1.0", formatted)
            self.apply_highlighting(self.last_focused)
            widget.edit_modified(False)
            self.is_syncing = False
        except Exception as e:
            self.status_var.set(f"Format error: {str(e)}")

    def perform_sync(self, source_id):
        if self.is_syncing: return
        
        is_sql = "sql" in source_id
        source_widget = self.get_widget_by_id(source_id)
        
        if is_sql:
            target_id = "right_sql" if "left" in source_id else "left_sql"
            active_map = self.mapping if "left" in source_id else self.reverse_mapping
        else:
            target_id = "right_misc" if "left" in source_id else "left_misc"
            active_map = self.mapping if "left" in source_id else self.reverse_mapping

        target_widget = self.get_widget_by_id(target_id)
        content = source_widget.get("1.0", tk.END).strip()
        self.apply_highlighting(source_id)
        
        if not content:
            self.is_syncing = True
            target_widget.delete("1.0", tk.END)
            target_widget.edit_modified(False)
            self.is_syncing = False
            return

        if not active_map and "left" in source_id: return

        self.is_syncing = True
        try:
            if is_sql:
                dialect = self.dialect_var.get()
                if dialect == "None": dialect = None
                processed = sql_masker.mask_sql(content, active_map, dialect=dialect, pretty=True, tabs=True)
            else:
                processed = sql_masker.simple_replace(content, active_map)
            
            target_widget.delete("1.0", tk.END)
            target_widget.insert("1.0", processed)
            self.apply_highlighting(target_id)
            target_widget.edit_modified(False)
        except Exception as e:
            self.status_var.set(f"Error: {str(e)}")
        finally:
            self.is_syncing = False

if __name__ == "__main__":
    root = tk.Tk()
    try: root.option_add("*Font", "{Segoe UI} 10")
    except: pass
    app = SQLMaskerGUI(root)
    root.mainloop()