import json
import datetime
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from num2words import num2words
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML
from PyPDF2 import PdfMerger
import sys, os

# ─────────── Resource Path Fix (for PyInstaller) ───────────
def resource_path(relative_path: str) -> str:
    """ Get absolute path to resource (works for dev and PyInstaller .exe) """
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)



# ─────────── Paths ───────────
APP_DIR = Path(resource_path("."))

# Store data in AppData (Windows) or home dir (Linux/Mac)
USER_DATA_DIR = Path(os.getenv("APPDATA", Path.home() / ".trilok_precast"))
USER_DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = APP_DIR / "data/config.json"   # static, bundled
TEMPLATE_FILE = APP_DIR / "template.html"    # static, bundled

# dynamic (writable) → lives outside exe, persists across runs
COUNTER_FILE = USER_DATA_DIR / "counter.json"
CUSTOMERS_FILE = USER_DATA_DIR / "customers.json"
 

STATE_LIST = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand",
    "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan",
    "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh",
    "Uttarakhand", "West Bengal"
]

# ─────────── Config Management ───────────
def _ensure_json(path: Path, default: dict) -> dict:
    if path.exists():
        with path.open(encoding="utf-8") as fp:
            return json.load(fp)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fp:
        json.dump(default, fp, indent=2)
    return default

_config_default = {
  "company": {
    "name": "TRILOK PRECAST",
    "gstin": "27AAVFT2748K1ZC",
    "address": "S.R No.239, Opp. Indian Oil Petrol Pump. Hyderabad Highway, Vill. Kakndi (Nanded)",
    "phone": "+91 9850008931",
    "AuthorizedSignatory": "Jagdish bhai",
    "msme": "UDYAM-MH-21-0053662",
    "bank": {
      "name": "HDFC Bank - Nanded CIDCO",
      "account": "50200090095335",
      "ifsc": "HDFC0007138"
    }
  },
  "tax": {
    "cgst_rate": 9,
    "sgst_rate": 9
  }
}

config = _ensure_json(CONFIG_FILE, _config_default)

def get_current_invoice_number() -> str:
    counter = _ensure_json(COUNTER_FILE, {"next_invoice": 1})
    return f"{counter['next_invoice']:02d}"

def increment_invoice_number():
    counter = _ensure_json(COUNTER_FILE, {"next_invoice": 1})
    number = counter["next_invoice"]
    counter["next_invoice"] += 1
    with COUNTER_FILE.open("w", encoding="utf-8") as fp:
        json.dump(counter, fp, indent=2)
    return f"{number:02d}"

# ─────────── Customer Management ───────────
def load_customers():
    if CUSTOMERS_FILE.exists():
        with CUSTOMERS_FILE.open(encoding="utf-8") as fp:
            return json.load(fp)
    return []

def save_customers(customers):
    with CUSTOMERS_FILE.open("w", encoding="utf-8") as fp:
        json.dump(customers, fp, indent=2)

def find_customer_by_name(customers, name):
    for c in customers:
        if c["name"].lower() == name.lower():
            return c
    return None

def add_or_update_customer(customers, cust):
    # If exists, update; else, add
    for i, c in enumerate(customers):
        if c["name"].lower() == cust["name"].lower():
            customers[i] = cust
            return
    customers.append(cust)

def customer_fields_from_vars(name, addr, gstin, state, code):
    return {
        "name": name.get(),
        "address": addr.get(),
        "gstin": gstin.get(),
        "state": state.get(),
        "code": code.get()
    }

def autofill_customer_fields(vars, customer):
    vars["name"].set(customer["name"])
    vars["addr"].set(customer["address"])
    vars["gstin"].set(customer["gstin"])
    vars["state"].set(customer["state"])
    vars["code"].set(customer["code"])

def update_combobox_values(combobox, customers):
    combobox["values"] = [c["name"] for c in customers]

def save_new_customer_if_needed(customers, name_var, addr_var, gstin_var, state_var, code_var):
    name = name_var.get().strip()
    if not name:
        return
    if not find_customer_by_name(customers, name):
        cust = customer_fields_from_vars(name_var, addr_var, gstin_var, state_var, code_var)
        add_or_update_customer(customers, cust)
        save_customers(customers)

# ─────────── Calculation & PDF Generator ───────────
def calc_totals(rows):
    taxable = sum(r["qty"] * r["rate"] for r in rows)
    cgst = round(taxable * config["tax"]["cgst_rate"] / 100)
    sgst = round(taxable * config["tax"]["sgst_rate"] / 100)
    total = taxable + cgst + sgst
    return taxable, cgst, sgst, total

# ─────────── PDF Generator ───────────
def build_pdf(data, filepath):
    env = Environment(loader=FileSystemLoader(APP_DIR))
    template = env.get_template(TEMPLATE_FILE.name)

    merger = PdfMerger()
    labels = ["Original for Recipient", "Duplicate for Transporter", "Triplicate for Supplier"]

    for lbl in labels:
        data["copy_name"] = lbl
        data["config"] = config
        html_out = template.render(**data)

        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        HTML(string=html_out).write_pdf(tmp.name)
        merger.append(tmp.name)

    merger.write(filepath)
    merger.close()

# ─────────── GUI Application ───────────
class InvoiceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.inv_no_var = tk.StringVar(value=get_current_invoice_number())
        self.title("Trilok Precast Invoice Generator")
        self.rows = []
        self.customers = load_customers()
        self._build_gui()
        self.state("zoomed")  # Open window in fullscreen mode (Windows)

    def _build_gui(self):
        self.configure(bg="#f5f6fa")
        style = ttk.Style(self)
        style.theme_use("clam")
        # Button style with hover effect
        style.configure(
            "Accent.TButton",
            font=("Segoe UI", 11, "bold"),
            foreground="#fff",
            background="#4078c0",
            borderwidth=0,
            focusthickness=3,
            focuscolor="#274472"
        )
        style.map(
            "Accent.TButton",
            foreground=[("active", "#4078c0"), ("!active", "#fff")],
            background=[("active", "#fff"), ("!active", "#4078c0")]
        )
        # Attractive label style
        style.configure(
            "Title.TLabel",
            background="#f5f6fa",
            foreground="#274472",
            font=("Segoe UI", 14, "bold")
        )
        style.configure(
            "SubTitle.TLabel",
            background="#f5f6fa",
            foreground="#4078c0",
            font=("Segoe UI", 12, "bold")
        )
        style.configure("TLabel", background="#f5f6fa", font=("Segoe UI", 11))
        style.configure("TEntry", font=("Segoe UI", 11))
        style.configure("TFrame", background="#f5f6fa")
        style.configure("TLabelframe", background="#f5f6fa", font=("Segoe UI", 12, "bold"))
        style.configure("TLabelframe.Label", background="#4078c0", foreground="#fff", font=("Segoe UI", 12, "bold"))
        style.configure("Treeview.Heading", font=("Segoe UI", 11, "bold"), background="#4078c0", foreground="#fff")
        style.configure("Treeview", font=("Segoe UI", 11), rowheight=28, background="#fff", fieldbackground="#fff")

        # Title
        ttk.Label(self, text="Trilok Precast Invoice Generator", style="Title.TLabel").pack(pady=(18, 0))

        frm_top = ttk.LabelFrame(self, text="Invoice Details", padding=(16, 14))
        frm_top.pack(fill="x", padx=20, pady=10)

        # self.inv_no_var = tk.StringVar(value=next_invoice_number())
        ttk.Label(frm_top, text="Invoice No:", style="SubTitle.TLabel").grid(row=0, column=0, sticky="e", padx=7, pady=7)
        ttk.Entry(frm_top, textvariable=self.inv_no_var, state="disabled", width=14).grid(row=0, column=1, padx=7, pady=7)

        self.date_var1 = tk.StringVar(value=datetime.date.today().strftime("%d-%m-%Y"))
        ttk.Label(frm_top, text="Invoice Date:", style="SubTitle.TLabel").grid(row=0, column=2, sticky="e", padx=7, pady=7)
        self.date_entry1 = ttk.Entry(frm_top, textvariable=self.date_var1, width=16)
        self.date_entry1.grid(row=0, column=3, padx=7, pady=7)

        self.date_var = tk.StringVar(value=datetime.date.today().strftime("%d-%m-%Y"))
        ttk.Label(frm_top, text="Date of Supply:", style="SubTitle.TLabel").grid(row=0, column=4, sticky="e", padx=7, pady=7)
        self.date_entry = ttk.Entry(frm_top, textvariable=self.date_var, width=16)
        self.date_entry.grid(row=0, column=5, padx=7, pady=7)

        self.transport_var = tk.StringVar()
        self.vehicle_var = tk.StringVar()
        ttk.Label(frm_top, text="Order No:", style="SubTitle.TLabel").grid(row=1, column=0, sticky="e", padx=7, pady=7)
        self.transport_entry = ttk.Entry(frm_top, textvariable=self.transport_var, width=14)
        self.transport_entry.grid(row=1, column=1, padx=7, pady=7)

        ttk.Label(frm_top, text="Vehicle No:", style="SubTitle.TLabel").grid(row=1, column=2, sticky="e", padx=7, pady=7)
        self.vehicle_entry = ttk.Entry(frm_top, textvariable=self.vehicle_var, width=16)
        self.vehicle_entry.grid(row=1, column=3, padx=7, pady=7)

        self.reverse_var = tk.StringVar(value="No")
        ttk.Label(frm_top, text="Reverse Charge:", style="SubTitle.TLabel").grid(row=1, column=4, sticky="e", padx=7, pady=7)
        self.reverse_combo = ttk.Combobox(frm_top, textvariable=self.reverse_var, values=["Yes", "No"], width=14, state="readonly")
        self.reverse_combo.grid(row=1, column=5, padx=7, pady=7)

        sep = ttk.Separator(self)
        sep.pack(fill="x", padx=20, pady=10)

        frm_cust = ttk.LabelFrame(self, text="Customer Details", padding=(16, 14))
        frm_cust.pack(fill="x", padx=20, pady=10)

        # Bill To
        self.bill_name = tk.StringVar()
        self.bill_addr = tk.StringVar()
        self.bill_state = tk.StringVar()
        self.bill_gstin = tk.StringVar()
        self.bill_code = tk.StringVar()

        self.ship_name = tk.StringVar()
        self.ship_addr = tk.StringVar()
        self.ship_gstin = tk.StringVar()
        self.ship_state = tk.StringVar()
        self.ship_code = tk.StringVar()

        # Bill To Section
        ttk.Label(frm_cust, text="Bill To:", style="SubTitle.TLabel").grid(row=0, column=0, sticky="e", padx=7, pady=7)
        self.bill_name_combo = ttk.Combobox(frm_cust, textvariable=self.bill_name, width=34)
        update_combobox_values(self.bill_name_combo, self.customers)
        self.bill_name_combo.grid(row=0, column=1, padx=7, pady=7)
        self.bill_name_combo.bind("<<ComboboxSelected>>", self._fill_bill_details)
        self.bill_name_combo.bind("<KeyRelease>", self._bill_name_autocomplete)
        # self.bill_name_entry = ttk.Entry(frm_cust, textvariable=self.bill_name, width=34)
        # self.bill_name_entry.grid(row=0, column=1, padx=7, pady=7)
        ttk.Label(frm_cust, text="Address:", style="TLabel").grid(row=1, column=0, sticky="e", padx=7, pady=7)
        self.bill_addr_entry = ttk.Entry(frm_cust, textvariable=self.bill_addr, width=34)
        self.bill_addr_entry.grid(row=1, column=1, padx=7, pady=7)
        ttk.Label(frm_cust, text="GSTIN:", style="TLabel").grid(row=2, column=0, sticky="e", padx=7, pady=7)
        self.bill_gstin_entry = ttk.Entry(frm_cust, textvariable=self.bill_gstin, width=34)
        self.bill_gstin_entry.grid(row=2, column=1, padx=7, pady=7)
        ttk.Label(frm_cust, text="State:", style="TLabel").grid(row=3, column=0, sticky="e", padx=7, pady=7)
        self.bill_state_combo = ttk.Combobox(frm_cust, textvariable=self.bill_state, values=STATE_LIST, width=32, state="readonly")
        self.bill_state_combo.grid(row=3, column=1, padx=7, pady=7)
        ttk.Label(frm_cust, text="Code:", style="TLabel").grid(row=4, column=0, sticky="e", padx=7, pady=7)
        self.bill_code_entry = ttk.Entry(frm_cust, textvariable=self.bill_code, width=34)
        self.bill_code_entry.grid(row=4, column=1, padx=7, pady=7)

        # Ship To Section
        ttk.Label(frm_cust, text="Ship To:", style="SubTitle.TLabel").grid(row=0, column=2, sticky="e", padx=(30,7), pady=7)
        self.ship_name_combo = ttk.Combobox(frm_cust, textvariable=self.ship_name, width=34)
        update_combobox_values(self.ship_name_combo, self.customers)
        self.ship_name_combo.grid(row=0, column=3, padx=7, pady=7)
        self.ship_name_combo.bind("<<ComboboxSelected>>", self._fill_ship_details)
        self.ship_name_combo.bind("<KeyRelease>", self._ship_name_autocomplete)
        # self.ship_name_entry = ttk.Entry(frm_cust, textvariable=self.ship_name, width=34)
        # self.ship_name_entry.grid(row=0, column=3, padx=7, pady=7)
        ttk.Label(frm_cust, text="Address:", style="TLabel").grid(row=1, column=2, sticky="e", padx=(30,7), pady=7)
        self.ship_addr_entry = ttk.Entry(frm_cust, textvariable=self.ship_addr, width=34)
        self.ship_addr_entry.grid(row=1, column=3, padx=7, pady=7)
        ttk.Label(frm_cust, text="GSTIN:", style="TLabel").grid(row=2, column=2, sticky="e", padx=(30,7), pady=7)
        self.ship_gstin_entry = ttk.Entry(frm_cust, textvariable=self.ship_gstin, width=34)
        self.ship_gstin_entry.grid(row=2, column=3, padx=7, pady=7)
        ttk.Label(frm_cust, text="State:", style="TLabel").grid(row=3, column=2, sticky="e", padx=(30,7), pady=7)
        self.ship_state_combo = ttk.Combobox(frm_cust, textvariable=self.ship_state, values=STATE_LIST, width=32, state="readonly")
        self.ship_state_combo.grid(row=3, column=3, padx=7, pady=7)
        ttk.Label(frm_cust, text="Code:", style="TLabel").grid(row=4, column=2, sticky="e", padx=(30,7), pady=7)
        self.ship_code_entry = ttk.Entry(frm_cust, textvariable=self.ship_code, width=34)
        self.ship_code_entry.grid(row=4, column=3, padx=7, pady=7)

        frm_actions = ttk.Frame(self)
        frm_actions.pack(fill="x", pady=14, padx=20)
        ttk.Button(frm_actions, text="➕ Add Item", command=self._open_item_dialog, style="Accent.TButton").pack(side="left", padx=8)
        ttk.Button(frm_actions, text="🖨️ Generate PDF", command=self._generate_pdf, style="Accent.TButton").pack(side="right", padx=8)

        columns = ("desc", "hsn", "qty", "rate", "amount")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=12)
        for col in columns:
            self.tree.heading(col, text=col.upper())
            self.tree.column(col, anchor="center", width=160 if col == "desc" else 100)
        self.tree.pack(fill="both", expand=True, padx=20, pady=10)

        # Add a status bar for feedback
        self.status_var = tk.StringVar(value="Ready")
        self.status_bar = ttk.Label(self, textvariable=self.status_var, anchor="w", background="#4078c0", foreground="#fff", font=("Segoe UI", 10))
        self.status_bar.pack(fill="x", side="bottom")

        # Fix Accent.TButton hover effect for clam theme
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Accent.TButton",
            font=("Segoe UI", 11, "bold"),
            foreground="#fff",
            background="#4078c0",
            borderwidth=0)
        style.map("Accent.TButton",
              foreground=[("active", "#4078c0"), ("!active", "#fff")],
              background=[("active", "#fff"), ("!active", "#4078c0")])

        # Add hover effect for Treeview headings
        style.configure("Treeview.Heading",
            font=("Segoe UI", 11, "bold"),
            background="#4078c0",
            foreground="#fff")
        style.map("Treeview.Heading",
            background=[("active", "#fff"), ("!active", "#4078c0")],
            foreground=[("active", "#4078c0"), ("!active", "#fff")])

    def _open_item_dialog(self):
        dlg = tk.Toplevel(self)
        dlg.title("Add Item")
        dlg.configure(bg="#f5f6fa")
        dlg.geometry("340x220")
        style = ttk.Style(dlg)
        style.theme_use("clam")
        style.configure("Accent.TButton", font=("Segoe UI", 11, "bold"), foreground="#fff", background="#4078c0")
        style.map(
            "Accent.TButton",
            foreground=[("active", "#4078c0"), ("!active", "#fff")],
            background=[("active", "#fff"), ("!active", "#4078c0")]
        )
        style.configure("TLabel", background="#f5f6fa", font=("Segoe UI", 11))
        style.configure("TEntry", font=("Segoe UI", 11))

        vars_ = {k: tk.StringVar() for k in ("desc", "hsn", "qty", "rate")}

        for i, (k, v) in enumerate(vars_.items()):
            ttk.Label(dlg, text=k.upper(), style="TLabel").grid(row=i, column=0, padx=10, pady=10, sticky="e")
            ttk.Entry(dlg, textvariable=v, width=22).grid(row=i, column=1, padx=10, pady=10)

        ttk.Button(dlg, text="Add", command=lambda: self._save_item(dlg, vars_), style="Accent.TButton").grid(row=4, column=1, pady=16)

    def _save_item(self, dlg, vars_):
        try:
            qty = int(vars_["qty"].get())
            rate = int(vars_["rate"].get())
        except ValueError:
            messagebox.showerror("Invalid", "Qty and Rate must be integers")
            return
        amount = qty * rate
        cgst = round(amount * config["tax"]["cgst_rate"] / 100)
        sgst = round(amount * config["tax"]["sgst_rate"] / 100)
        total = amount + cgst + sgst
        row = {
            "desc": vars_["desc"].get(),
            "hsn": vars_["hsn"].get(),
            "qty": qty,
            "rate": rate,
            "amount": amount,
            "cgst": cgst,
            "sgst": sgst,
            "total": total,
        }
        self.rows.append(row)
        self.tree.insert(
            "", "end",
            values=(row["desc"], row["hsn"], qty, rate, row["amount"])
        )
        self.status_var.set("Item added successfully.")
        dlg.destroy()

    def _fill_bill_details(self, event=None):
        name = self.bill_name.get().strip()
        customer = find_customer_by_name(self.customers, name)
        if customer:
            self.bill_addr.set(customer["address"])
            self.bill_gstin.set(customer["gstin"])
            self.bill_state.set(customer["state"])
            self.bill_code.set(customer["code"])

    def _fill_ship_details(self, event=None):
        name = self.ship_name.get().strip()
        customer = find_customer_by_name(self.customers, name)
        if customer:
            self.ship_addr.set(customer["address"])
            self.ship_gstin.set(customer["gstin"])
            self.ship_state.set(customer["state"])
            self.ship_code.set(customer["code"])
    
    def _bill_name_autocomplete(self, event):
        typed = self.bill_name.get().lower()
        matches = [c["name"] for c in self.customers if typed in c["name"].lower()]
        self.bill_name_combo["values"] = matches if matches else [c["name"] for c in self.customers]

    def _ship_name_autocomplete(self, event):
        typed = self.ship_name.get().lower()
        matches = [c["name"] for c in self.customers if typed in c["name"].lower()]
        self.ship_name_combo["values"] = matches if matches else [c["name"] for c in self.customers]


    def _clear_fields(self):
        # Clear all editable fields
        self.date_var1.set(datetime.date.today().strftime("%d-%m-%Y"))
        self.date_var.set(datetime.date.today().strftime("%d-%m-%Y"))
        self.transport_var.set("")
        self.vehicle_var.set("")
        self.reverse_var.set("No")
        self.bill_name.set("")
        self.bill_addr.set("")
        self.bill_state.set("")
        self.bill_gstin.set("")
        self.bill_code.set("")
        self.ship_name.set("")
        self.ship_addr.set("")
        self.ship_gstin.set("")
        self.ship_state.set("")
        self.ship_code.set("")
        self.status_var.set("Fields cleared. Ready for new invoice.")

    def _generate_pdf(self):
        if not self.rows:
            messagebox.showwarning("No items", "Add at least one item")
            self.status_var.set("No items to generate invoice.")
            return
        
        # Save Bill To and Ship To customer if new
        save_new_customer_if_needed(self.customers, self.bill_name, self.bill_addr, self.bill_gstin, self.bill_state, self.bill_code)
        save_new_customer_if_needed(self.customers, self.ship_name, self.ship_addr, self.ship_gstin, self.ship_state, self.ship_code)
        # Update comboboxes with new customer list
        update_combobox_values(self.bill_name_combo, self.customers)
        update_combobox_values(self.ship_name_combo, self.customers)

        taxable, cgst, sgst, total = calc_totals(self.rows)
        data = {
            "company": config["company"],
            "tax": config["tax"],
            "invoice_no": self.inv_no_var.get(),
            "invoice_date": self.date_var1.get(),
            "supply_date": self.date_var.get(),
            "reverse": self.reverse_var.get(),
            "transport": self.transport_var.get(),
            "vehicle_no": self.vehicle_var.get(),
            "place_of_supply": self.bill_state.get(),
            "bill_name": self.bill_name.get(),
            "bill_address": self.bill_addr.get(),
            "bill_gstin": self.bill_gstin.get(),
            "bill_state": self.bill_state.get(),
            "bill_code": self.bill_code.get(),
            "ship_code": self.ship_code.get(),
            "ship_name": self.ship_name.get() or self.bill_name.get(),
            "ship_address": self.ship_addr.get() or self.bill_addr.get(),
            "ship_gstin": self.ship_gstin.get() or self.bill_gstin.get(),
            "ship_state": self.ship_state.get() or self.bill_state.get(),
            "rows": self.rows,
            "taxable": taxable,
            "cgst": cgst,
            "sgst": sgst,
            "cgst_plus_sgst": cgst + sgst,
            "total": total,
            "total_words": num2words(total, lang="en_IN").title(),
        }

        dest = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=f"Invoice_{data['invoice_no']}.pdf")
        if dest:
            try:
                build_pdf(data, dest)
                messagebox.showinfo("Saved", f"Invoice saved to:\n{dest}")
                self.status_var.set("Invoice generated and saved successfully.")

                # Only increment after successful PDF generation
                increment_invoice_number()
                self.inv_no_var.set(get_current_invoice_number())

                # Reset form
                self.rows.clear()
                for item in self.tree.get_children():
                    self.tree.delete(item)
                self._clear_fields()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to generate invoice:\n{e}")
                self.status_var.set("Invoice generation failed.")
        else:
            self.status_var.set("Invoice generation cancelled.")


# ───────────
if __name__ == "__main__":
    InvoiceApp().mainloop()
