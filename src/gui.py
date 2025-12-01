"""
GUI module for Web Reports User Deletion Tool.
Provides a graphical interface for selecting users and performing operations.
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import threading
import logging
import sys
from typing import Optional, Dict, Any

from src.db_adapter import create_adapter, DatabaseAdapter
from src.config import Config


logger = logging.getLogger(__name__)


class UserDeletionGUI:
    """Main GUI window for user deletion tool."""

    def __init__(
        self,
        root: tk.Tk,
        prefilled_from_user: Optional[str] = None,
        config_path: Optional[str] = None,
    ):
        self.root = root
        self.root.title("Web Reports User Deletion Tool")
        self.root.geometry("900x700")
        self.root.resizable(True, True)

        self.config = Config(config_path)
        self.db: Optional[DatabaseAdapter] = None
        self.users_data = []
        self.from_user: Optional[Dict[str, Any]] = None
        self.to_user: Optional[Dict[str, Any]] = None
        self.prefilled_from_user = prefilled_from_user

        self.create_widgets()
        self.setup_logging()

    def create_widgets(self):
        """Create and layout GUI widgets."""
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(2, weight=1)
        main_frame.rowconfigure(4, weight=1)

        # ===== Connection Section =====
        conn_frame = ttk.LabelFrame(
            main_frame, text="Database Connection", padding="10"
        )
        conn_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        conn_frame.columnconfigure(1, weight=1)

        # Database type selection
        ttk.Label(conn_frame, text="Database Type:").grid(
            row=0, column=0, sticky=tk.W, padx=(0, 10)
        )
        self.db_type_var = tk.StringVar(value="db2")
        self.db_type_var.trace_add('write', self.on_db_type_changed)  # Callback when DB type changes

        db_type_frame = ttk.Frame(conn_frame)
        db_type_frame.grid(row=0, column=1, sticky=tk.W)
        ttk.Radiobutton(
            db_type_frame, text="DB2 (Linux)", variable=self.db_type_var, value="db2"
        ).pack(side=tk.LEFT, padx=(0, 20))
        ttk.Radiobutton(
            db_type_frame,
            text="SQL Server (Windows)",
            variable=self.db_type_var,
            value="mssql",
        ).pack(side=tk.LEFT)

        # Connection string
        ttk.Label(conn_frame, text="Connection String:").grid(
            row=1, column=0, sticky=tk.W, padx=(0, 10), pady=(5, 0)
        )
        self.conn_str_var = tk.StringVar()
        ttk.Entry(conn_frame, textvariable=self.conn_str_var, width=60).grid(
            row=1, column=1, sticky=(tk.W, tk.E), pady=(5, 0)
        )

        # Initialize with template for default database type
        self.populate_connection_template()

        # Connect button
        self.connect_btn = ttk.Button(
            conn_frame, text="Connect to Database", command=self.connect_to_database
        )
        self.connect_btn.grid(row=2, column=0, columnspan=2, pady=(10, 0))

        # ===== User Selection Section =====
        selection_frame = ttk.LabelFrame(
            main_frame, text="User Selection", padding="10"
        )
        selection_frame.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        selection_frame.columnconfigure(0, weight=1)

        # From User
        from_frame = ttk.Frame(selection_frame)
        from_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 5))
        from_frame.columnconfigure(1, weight=1)

        ttk.Label(from_frame, text="From User:").grid(
            row=0, column=0, sticky=tk.W, padx=(0, 10)
        )
        self.from_user_var = tk.StringVar()
        self.from_user_entry = ttk.Entry(
            from_frame, textvariable=self.from_user_var, state="readonly"
        )
        self.from_user_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 10))
        self.from_user_btn = ttk.Button(
            from_frame, text="Select From", command=self.set_from_user, state="disabled"
        )
        self.from_user_btn.grid(row=0, column=2)

        # To User
        to_frame = ttk.Frame(selection_frame)
        to_frame.grid(row=1, column=0, sticky=(tk.W, tk.E))
        to_frame.columnconfigure(1, weight=1)

        ttk.Label(to_frame, text="To User:").grid(
            row=0, column=0, sticky=tk.W, padx=(0, 10)
        )
        self.to_user_var = tk.StringVar()
        self.to_user_entry = ttk.Entry(
            to_frame, textvariable=self.to_user_var, state="readonly"
        )
        self.to_user_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), padx=(0, 10))
        self.to_user_btn = ttk.Button(
            to_frame, text="Select To", command=self.set_to_user, state="disabled"
        )
        self.to_user_btn.grid(row=0, column=2)

        # ===== Users List =====
        list_frame = ttk.LabelFrame(main_frame, text="Available Users", padding="10")
        list_frame.grid(row=2, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        list_frame.columnconfigure(0, weight=1)
        list_frame.rowconfigure(0, weight=1)

        # Create treeview for users
        columns = ("userid", "loginname", "displayname", "isaduser")
        self.users_tree = ttk.Treeview(
            list_frame, columns=columns, show="headings", height=10
        )

        self.users_tree.heading("userid", text="User ID")
        self.users_tree.heading("loginname", text="Login Name")
        self.users_tree.heading("displayname", text="Display Name")
        self.users_tree.heading("isaduser", text="AD User")

        self.users_tree.column("userid", width=80)
        self.users_tree.column("loginname", width=200)
        self.users_tree.column("displayname", width=250)
        self.users_tree.column("isaduser", width=80)

        # Scrollbar for treeview
        scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.users_tree.yview
        )
        self.users_tree.configure(yscrollcommand=scrollbar.set)

        self.users_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))

        # ===== Options Section =====
        options_frame = ttk.LabelFrame(main_frame, text="Options", padding="10")
        options_frame.grid(row=3, column=0, sticky=(tk.W, tk.E), pady=(0, 10))

        self.delete_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            options_frame,
            text="Delete source user after reassignment",
            variable=self.delete_var,
        ).pack(anchor=tk.W)

        # ===== Log Output Section =====
        log_frame = ttk.LabelFrame(main_frame, text="Operation Log", padding="10")
        log_frame.grid(row=4, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=10, state="disabled"
        )
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

        # ===== Action Buttons =====
        button_frame = ttk.Frame(main_frame)
        button_frame.grid(row=5, column=0, sticky=(tk.W, tk.E))

        self.proceed_btn = ttk.Button(
            button_frame,
            text="Proceed",
            command=self.proceed_operation,
            state="disabled",
            width=15,
        )
        self.proceed_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.cancel_btn = ttk.Button(
            button_frame, text="Quit", command=self.quit_application, width=15
        )
        self.cancel_btn.pack(side=tk.LEFT)

        # Status label
        self.status_var = tk.StringVar(value="Not connected")
        status_label = ttk.Label(
            button_frame, textvariable=self.status_var, foreground="gray"
        )
        status_label.pack(side=tk.RIGHT)

    def setup_logging(self):
        """Setup logging to GUI text widget."""

        class TextHandler(logging.Handler):
            def __init__(self, text_widget):
                super().__init__()
                self.text_widget = text_widget

            def emit(self, record):
                msg = self.format(record)

                def append():
                    self.text_widget.configure(state="normal")
                    self.text_widget.insert(tk.END, msg + "\n")
                    self.text_widget.configure(state="disabled")
                    self.text_widget.see(tk.END)

                self.text_widget.after(0, append)

        handler = TextHandler(self.log_text)
        handler.setFormatter(
            logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", "%H:%M:%S")
        )
        logging.getLogger().addHandler(handler)
        logging.getLogger().setLevel(logging.INFO)

    def log_message(self, message: str, level: str = "info"):
        """Add a message to the log window."""
        if level == "error":
            logger.error(message)
        elif level == "warning":
            logger.warning(message)
        else:
            logger.info(message)

    def get_connection_template(self, db_type: str) -> str:
        """Get a sample connection string template for the specified database type."""
        if db_type == "db2":
            return "DATABASE=BESREPOR;HOSTNAME=localhost;PORT=50000;PROTOCOL=TCPIP;UID=your_username;PWD=your_password"
        elif db_type == "mssql":
            return "DRIVER={ODBC Driver 17 for SQL Server};SERVER=localhost;DATABASE=BESReporting;UID=your_username;PWD=your_password"
        return ""

    def populate_connection_template(self):
        """Populate connection string field with template or config value."""
        db_type = self.db_type_var.get()

        # Try to get connection string from config file first
        conn_str = self.config.get_connection_string(db_type)

        # If no config, use template
        if not conn_str:
            conn_str = self.get_connection_template(db_type)

        self.conn_str_var.set(conn_str)

    def on_db_type_changed(self, *args):
        """Callback when database type selection changes."""
        # Only update if connection string is empty or is a template
        current_conn_str = self.conn_str_var.get().strip()

        # Check if current string is empty or a template from the other DB type
        is_empty = not current_conn_str
        is_db2_template = current_conn_str.startswith("DATABASE=BESREPOR")
        is_mssql_template = current_conn_str.startswith("DRIVER={ODBC Driver")

        # Update with new template if it's empty or switching templates
        if is_empty or is_db2_template or is_mssql_template:
            self.populate_connection_template()

    def connect_to_database(self):
        """Connect to the selected database."""
        db_type = self.db_type_var.get()
        conn_str = self.conn_str_var.get().strip()

        # If no connection string provided, try to get from config file
        if not conn_str:
            conn_str = self.config.get_connection_string(db_type)

        if not conn_str:
            messagebox.showerror(
                "Error",
                "Please provide a connection string or configure database settings in config.json.\n\n"
                "Example config.json:\n"
                "{\n"
                '  "db2": {\n'
                '    "database": "BESREPOR",\n'
                '    "hostname": "localhost",\n'
                '    "port": "50000",\n'
                '    "username": "user",\n'
                '    "password": "pass"\n'
                "  }\n"
                "}",
            )
            return

        # Update the connection string field
        self.conn_str_var.set(conn_str)

        # Disable connect button while connecting
        self.connect_btn.configure(state="disabled")
        self.status_var.set("Connecting...")

        # Connect in a separate thread to avoid blocking GUI
        def connect_thread():
            try:
                self.db = create_adapter(db_type, conn_str)
                self.db.connect()

                # Load users
                self.users_data = self.db.get_all_users()

                # Update GUI in main thread
                self.root.after(0, self.on_connect_success)

            except Exception as e:
                error_msg = str(e)
                self.root.after(0, lambda: self.on_connect_error(error_msg))

        threading.Thread(target=connect_thread, daemon=True).start()

    def on_connect_success(self):
        """Called when database connection succeeds."""
        self.log_message(
            f"Successfully connected to {self.db_type_var.get().upper()} database"
        )
        self.log_message(f"Loaded {len(self.users_data)} users")

        self.status_var.set(f"Connected ({len(self.users_data)} users)")

        # Populate users tree
        for user in self.users_data:
            self.users_tree.insert(
                "",
                tk.END,
                values=(
                    user.get("USERID") or user.get("UserID"),
                    user.get("LOGINNAME") or user.get("LoginName"),
                    user.get("DISPLAYNAME") or user.get("DisplayName"),
                    "Yes" if (user.get("ISADUSER") or user.get("IsADUser")) else "No",
                ),
            )

        # Enable buttons
        self.from_user_btn.configure(state="normal")
        self.to_user_btn.configure(state="normal")

        # If from_user was prefilled, select it
        if self.prefilled_from_user:
            for item in self.users_tree.get_children():
                values = self.users_tree.item(item)["values"]
                if values[1] == self.prefilled_from_user:
                    self.users_tree.selection_set(item)
                    self.users_tree.see(item)
                    self.set_from_user()
                    break

    def on_connect_error(self, error_msg: str):
        """Called when database connection fails."""
        self.log_message(f"Connection failed: {error_msg}", "error")
        self.status_var.set("Connection failed")
        self.connect_btn.configure(state="normal")
        messagebox.showerror(
            "Connection Error", f"Failed to connect to database:\n\n{error_msg}"
        )

    def set_from_user(self):
        """Set the selected user as the 'from' user."""
        selection = self.users_tree.selection()
        if not selection:
            messagebox.showwarning(
                "No Selection", "Please select a user from the list."
            )
            return

        item = selection[0]
        values = self.users_tree.item(item)["values"]

        # Find the user data
        loginname = values[1]
        for user in self.users_data:
            user_login = user.get("LOGINNAME") or user.get("LoginName")
            if user_login == loginname:
                self.from_user = user
                self.from_user_var.set(f"{loginname} (ID: {values[0]})")
                self.log_message(f"Selected FROM user: {loginname}")
                break

        self.update_proceed_button()

    def set_to_user(self):
        """Set the selected user as the 'to' user."""
        selection = self.users_tree.selection()
        if not selection:
            messagebox.showwarning(
                "No Selection", "Please select a user from the list."
            )
            return

        item = selection[0]
        values = self.users_tree.item(item)["values"]

        # Find the user data
        loginname = values[1]
        for user in self.users_data:
            user_login = user.get("LOGINNAME") or user.get("LoginName")
            if user_login == loginname:
                self.to_user = user
                self.to_user_var.set(f"{loginname} (ID: {values[0]})")
                self.log_message(f"Selected TO user: {loginname}")
                break

        self.update_proceed_button()

    def update_proceed_button(self):
        """Enable/disable proceed button based on selections."""
        if self.from_user and self.to_user:
            from_id = self.from_user.get("USERID") or self.from_user.get("UserID")
            to_id = self.to_user.get("USERID") or self.to_user.get("UserID")

            if from_id == to_id:
                self.proceed_btn.configure(state="disabled")
                self.log_message("Cannot reassign to the same user", "warning")
            else:
                self.proceed_btn.configure(state="normal")
        else:
            self.proceed_btn.configure(state="disabled")

    def proceed_operation(self):
        """Proceed with the user reassignment operation."""
        if not self.from_user or not self.to_user:
            messagebox.showerror("Error", "Please select both FROM and TO users.")
            return

        from_login = self.from_user.get("LOGINNAME") or self.from_user.get("LoginName")
        to_login = self.to_user.get("LOGINNAME") or self.to_user.get("LoginName")
        delete_user = self.delete_var.get()

        # Confirm with user
        message = f"Reassign all content from:\n  {from_login}\nto:\n  {to_login}\n\n"
        if delete_user:
            message += f"The user '{from_login}' will be PERMANENTLY DELETED after reassignment!\n\n"
        message += "Do you want to proceed?"

        if not messagebox.askyesno("Confirm Operation", message):
            return

        # Disable buttons during operation
        self.proceed_btn.configure(state="disabled")
        self.from_user_btn.configure(state="disabled")
        self.to_user_btn.configure(state="disabled")
        self.connect_btn.configure(state="disabled")
        self.status_var.set("Operation in progress...")

        # Perform operation in separate thread
        def operation_thread():
            try:
                from_userid = self.from_user.get("USERID") or self.from_user.get(
                    "UserID"
                )
                to_userid = self.to_user.get("USERID") or self.to_user.get("UserID")

                self.db.begin_transaction()

                # Reassign content
                self.log_message("=" * 60)
                self.log_message("Starting content reassignment...")
                self.log_message("=" * 60)

                updates = self.db.reassign_user_content(
                    from_userid, to_userid, from_login, to_login
                )

                if updates:
                    self.log_message("\nContent reassignment summary:")
                    total_rows = 0
                    for table, count in updates.items():
                        self.log_message(f"  {table}: {count} rows")
                        total_rows += count
                    self.log_message(f"\nTotal rows updated: {total_rows}")
                else:
                    self.log_message("No content found for reassignment")

                # Delete user if requested
                if delete_user:
                    self.log_message("\n" + "=" * 60)
                    self.log_message("Deleting source user...")
                    self.log_message("=" * 60)

                    deletions = self.db.delete_user(from_userid)

                    self.log_message("\nUser deletion summary:")
                    for table, count in deletions.items():
                        self.log_message(f"  {table}: {count} rows")

                # Commit transaction
                self.db.commit()

                self.log_message("\n" + "=" * 60)
                self.log_message("Operation completed successfully!")
                self.log_message("=" * 60)

                self.root.after(0, self.on_operation_success)

            except Exception as e:
                error_msg = str(e)
                self.log_message(f"\nOperation failed: {error_msg}", "error")
                self.log_message("Rolling back transaction...", "warning")
                self.db.rollback()
                self.root.after(0, lambda: self.on_operation_error(error_msg))

        threading.Thread(target=operation_thread, daemon=True).start()

    def on_operation_success(self):
        """Called when operation completes successfully."""
        self.status_var.set("Operation completed")
        messagebox.showinfo("Success", "Operation completed successfully!")

        # Reset selections
        self.from_user = None
        self.to_user = None
        self.from_user_var.set("")
        self.to_user_var.set("")
        self.delete_var.set(False)

        # Re-enable buttons
        self.from_user_btn.configure(state="normal")
        self.to_user_btn.configure(state="normal")
        self.connect_btn.configure(state="normal")

        # Reload users
        try:
            self.users_data = self.db.get_all_users()
            self.users_tree.delete(*self.users_tree.get_children())
            for user in self.users_data:
                self.users_tree.insert(
                    "",
                    tk.END,
                    values=(
                        user.get("USERID") or user.get("UserID"),
                        user.get("LOGINNAME") or user.get("LoginName"),
                        user.get("DISPLAYNAME") or user.get("DisplayName"),
                        (
                            "Yes"
                            if (user.get("ISADUSER") or user.get("IsADUser"))
                            else "No"
                        ),
                    ),
                )
            self.status_var.set(f"Connected ({len(self.users_data)} users)")
        except Exception as e:
            self.log_message(f"Failed to reload users: {e}", "error")

    def on_operation_error(self, error_msg: str):
        """Called when operation fails."""
        self.status_var.set("Operation failed")
        messagebox.showerror("Operation Failed", f"Operation failed:\n\n{error_msg}")

        # Re-enable buttons
        self.from_user_btn.configure(state="normal")
        self.to_user_btn.configure(state="normal")
        self.connect_btn.configure(state="normal")
        self.update_proceed_button()

    def quit_application(self):
        """Quit the application."""
        if self.db:
            try:
                self.db.disconnect()
            except:
                pass
        self.root.quit()


def launch_gui(
    prefilled_from_user: Optional[str] = None, config_path: Optional[str] = None
):
    """Launch the GUI application."""
    root = tk.Tk()
    app = UserDeletionGUI(root, prefilled_from_user, config_path)
    root.mainloop()
