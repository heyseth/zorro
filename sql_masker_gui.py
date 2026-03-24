import tkinter as tk
from tkinter import filedialog, messagebox
import json
import sql_masker
import sqlglot

class SQLMaskerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("SQL Masker GUI")
        self.root.geometry("1000x700")
        
        self.mapping = {}
        self.reverse_mapping = {}
        self.debounce_timer = None
        self.is_syncing = False
        self.last_focused = "left"
        
        # Toolbar
        self.toolbar = tk.Frame(root)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        
        self.load_btn = tk.Button(self.toolbar, text="Load mapping.json", command=self.load_mapping)
        self.load_btn.pack(side=tk.LEFT, padx=5, pady=5)
        
        self.dialect_label = tk.Label(self.toolbar, text="Dialect:")
        self.dialect_label.pack(side=tk.LEFT, padx=(20, 5))
        
        self.dialect_var = tk.StringVar(value="None")
        dialects = ["None", "postgres", "snowflake", "bigquery", "mysql", "oracle", "sqlite", "tsql"]
        self.dialect_menu = tk.OptionMenu(self.toolbar, self.dialect_var, *dialects, command=self.on_dialect_change)
        self.dialect_menu.pack(side=tk.LEFT, padx=5)

        self.format_btn = tk.Button(self.toolbar, text="Format Current", command=self.format_active)
        self.format_btn.pack(side=tk.LEFT, padx=20, pady=5)
        
        self.status_var = tk.StringVar(value="Ready")
        self.status_bar = tk.Label(root, textvariable=self.status_var, bd=1, relief=tk.SUNKEN, anchor=tk.W)
        self.status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        # Main content
        self.paned_window = tk.PanedWindow(root, orient=tk.HORIZONTAL)
        self.paned_window.pack(fill=tk.BOTH, expand=True)
        
        # Left side: Unmasked
        self.left_frame = tk.Frame(self.paned_window)
        self.left_label = tk.Label(self.left_frame, text="Unmasked SQL (Proprietary)", font=("Arial", 10, "bold"))
        self.left_label.pack(pady=5)
        self.left_text = tk.Text(self.left_frame, undo=True, wrap=tk.NONE)
        self.left_text.pack(fill=tk.BOTH, expand=True)
        self.paned_window.add(self.left_frame)
        
        # Right side: Masked
        self.right_frame = tk.Frame(self.paned_window)
        self.right_label = tk.Label(self.right_frame, text="Masked SQL (Generic)", font=("Arial", 10, "bold"))
        self.right_label.pack(pady=5)
        self.right_text = tk.Text(self.right_frame, undo=True, wrap=tk.NONE)
        self.right_text.pack(fill=tk.BOTH, expand=True)
        self.paned_window.add(self.right_frame)
        
        # Bindings for modified events
        self.left_text.bind("<<Modified>>", lambda e: self.on_text_modified("left"))
        self.right_text.bind("<<Modified>>", lambda e: self.on_text_modified("right"))
        
        # Track focus to know which side to format
        self.left_text.bind("<FocusIn>", lambda e: self.set_last_focused("left"))
        self.right_text.bind("<FocusIn>", lambda e: self.set_last_focused("right"))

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
        """Manually format the currently focused side."""
        side = self.last_focused
        widget = self.left_text if side == "left" else self.right_text
        content = widget.get("1.0", tk.END).strip()
        if not content:
            return
            
        try:
            dialect = self.dialect_var.get()
            if dialect == "None": dialect = None
            
            # Mask with empty map (or identity map) just to trigger formatting
            # We don't want to actually mask/unmask here if we just want format,
            # but usually the user wants the "clean" version.
            # To just format, we can pass an empty map to mask_sql.
            formatted = sql_masker.mask_sql(content, {}, dialect=dialect, pretty=True)
            
            self.is_syncing = True
            widget.delete("1.0", tk.END)
            widget.insert("1.0", formatted)
            widget.edit_modified(False)
            self.is_syncing = False
            self.status_var.set("Formatted current side")
        except Exception as e:
            self.status_var.set(f"Format error: {str(e)}")

    def perform_sync(self, source_side):
        if self.is_syncing:
            return
        
        source_widget = self.left_text if source_side == "left" else self.right_text
        target_widget = self.right_text if source_side == "left" else self.left_text
        active_map = self.mapping if source_side == "left" else self.reverse_mapping
        
        # We allow sync even without mapping if we want formatting to work
        # but the prompt implies mapping is required for the app's primary purpose.
        # However, if no mapping is loaded, we can still format.
        
        content = source_widget.get("1.0", tk.END).strip()
        if not content:
            self.is_syncing = True
            target_widget.delete("1.0", tk.END)
            target_widget.edit_modified(False)
            self.is_syncing = False
            return

        self.is_syncing = True
        self.status_var.set("Processing...")
        self.root.update_idletasks()
        
        try:
            dialect = self.dialect_var.get()
            if dialect == "None": dialect = None
            
            # We use pretty=True to ensure the target is ALWAYS formatted.
            processed = sql_masker.mask_sql(content, active_map, dialect=dialect, pretty=True)
            
            # Update target widget
            target_widget.delete("1.0", tk.END)
            target_widget.insert("1.0", processed)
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
    app = SQLMaskerGUI(root)
    root.mainloop()
