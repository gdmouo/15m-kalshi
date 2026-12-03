import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import datetime as dt

from config import (
    MACHINE_A_SETTINGS_FILE,
    MACHINE_B_SETTINGS_FILE,
    MACHINE_C_SETTINGS_FILE,
    MACHINE_D_SETTINGS_FILE,
    MACHINE_A_ORDER_HISTORY_FILE,
    MACHINE_B_ORDER_HISTORY_FILE,
    MACHINE_C_ORDER_HISTORY_FILE,
    MACHINE_D_ORDER_HISTORY_FILE,
    SETTINGS_FILE
)
from loop_machine import (
    LoopMachine
)
from kalshi_api import (
    API
)

class LoopApp:
    def __init__(self, root):
        self.root = root
        self.root.title('Crypto 15M Market Kalshi Bot')
        self.root.state('zoomed')
        self.root.minsize(680, 450)    
        self.api = None
        self.balance = 0

        self.refresh_thread = threading.Event()
        self.refresh_running = False
        self.portfolio = None

        self.build_ui()

        self.machine_a = LoopMachine(root, self.panel2, self, MACHINE_A_SETTINGS_FILE, MACHINE_A_ORDER_HISTORY_FILE)
        self.machine_b = LoopMachine(root, self.panel3, self, MACHINE_B_SETTINGS_FILE, MACHINE_B_ORDER_HISTORY_FILE)
        self.machine_c = LoopMachine(root, self.panel4, self, MACHINE_C_SETTINGS_FILE, MACHINE_C_ORDER_HISTORY_FILE)
        self.machine_d = LoopMachine(root, self.panel5, self, MACHINE_D_SETTINGS_FILE, MACHINE_D_ORDER_HISTORY_FILE)

        self.load_settings()

    def run_worker(self, job, success, error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.root.after(0, lambda e=str(exc):
                                (error(e) if error else self.send_error(e)))
            else:
                self.root.after(0, lambda result=result: success(result))
        threading.Thread(target=worker, daemon=True).start()

    def build_ui(self):
        self.build_layout()
        self.panel1.columnconfigure(1, weight=1)
        self.build_auth()
        self.build_right_panel()
        #self.build_layout()
        #self.build_auth()

    def build_right_panel(self):
        self.right_panel = ttk.LabelFrame(self.panel1, text="Overview", padding=10)
        self.right_panel.grid(row=0, column=1, sticky="nsew", padx=(5, 0), pady=6)

        ttk.Label(self.right_panel, text="*Note: Kelly wager is calculated using minimum balance as bankroll, as was shown to be more profitable.").pack(anchor="w")
        ttk.Label(self.right_panel, text="*Note: When remaining minutes <= 2, contract minimum is moved up to 30 cents to avoid purchasing flop contracts. Otherwise, it is set at 8 cents, alongside the max of 93 cents.").pack(anchor="w")
        ttk.Label(self.right_panel, text="*Note: Edge calculating contains an error intentionally left in, as was shown to be more profitable.").pack(anchor="w")

    def build_layout(self):
        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.rowconfigure(1, weight=1)

        self.panel1 = ttk.Frame(self.main_frame)
        self.panel1.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        self.markets_frame = ttk.Frame(self.main_frame)
        self.markets_frame.grid(row=1, column=0, sticky="nsew")
        self.markets_frame.rowconfigure(0, weight=1)

        self.panel2 = ttk.Frame(self.markets_frame)
        self.panel3 = ttk.Frame(self.markets_frame)
        self.panel4 = ttk.Frame(self.markets_frame)
        self.panel5 = ttk.Frame(self.markets_frame)

        for column, panel in enumerate(
        (self.panel2, self.panel3, self.panel4, self.panel5)
        ):
            self.markets_frame.columnconfigure(column, weight=1, uniform="markets")
            panel.grid(row=0, column=column, sticky="nsew", padx=2)

    def start_refresh(self, api):
        self.refresh_running = True

        def worker():
            try:
                self.refresh_loop(api, 5)
            except Exception as exc:
                self.send_error('Error: ', exc)          
            finally:
                self.refresh_thread.set()
                self.refresh_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def refresh_loop(self, api, interval):
        while not self.refresh_thread.wait(interval):
            try:
                self.refresh_balance(api)
            except Exception:
                continue
            continue

    def build_auth(self):
        #frame = ttk.LabelFrame(self.panel1, text='Kalshi API connection', padding=10)
        #frame.pack(fill='x', pady=6)

        frame = ttk.LabelFrame(self.panel1, text="Kalshi API connection", padding=10)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=6)

        self.balance_label = ttk.Label(frame, text='Available balance: —', font=('Segoe UI', 14, 'bold'))
        self.balance_label.pack(anchor='w')

        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        self.last_updated_label = ttk.Label(row, text='Last updated: -')
        self.last_updated_label.pack(side='left')
        
        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        
        ttk.Label(row, text='Environment:', width=14).pack(side='left')
        self.environment = tk.StringVar(value='Production')
        self.environment_combo_box = ttk.Combobox(row, textvariable=self.environment, values=['Production', 'Demo'],state='readonly', width=15)
        self.environment_combo_box.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=3)
        ttk.Label(row, text='API Key ID:', width=14).pack(side='left')
        self.api_key_entry = ttk.Entry(row,width=30,show='*')
        self.api_key_entry.pack(side='left', fill='x', expand=False)
        row = ttk.Frame(frame); row.pack(fill='x', pady=3)
        ttk.Label(row, text='PEM Path:', width=14).pack(side='left')
        self.private_key_path_entry = ttk.Entry(row, width=30)
        self.private_key_path_entry.pack(side='left', fill='x', expand=False)
        self.browse_button = ttk.Button(row, text="Browse…", command=self.browse_pem)
        self.browse_button.pack(side="left", padx=(6, 0))
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.connect_button = ttk.Button(row, text='Connect', command=self.connect_to_api)
        self.connect_button.pack(side='left')
        self.api_connection_label = ttk.Label(row, text='Not connected', foreground='chocolate1')
        self.api_connection_label.pack(side='left', padx=12)

    def connect_to_api(self):
        api_key = self.api_key_entry.get().strip()
        private_path = self.private_key_path_entry.get().strip()
        env = self.environment.get()

        self.api_connection_label.config(text='Connecting…')
        def job():
            api = API(api_key, private_path, env)
            self.refresh_balance(api)
            return api
        def success(result):
            self.api = result
            self.api_connection_label.config(text='Connected')
            self.connect_button.configure(state='disabled')
            self.save_settings()
            if self.refresh_running == False:
                self.start_refresh(self.api)
        self.run_worker(job, success,
                        lambda error: (self.api_connection_label.config(text='Not connected'),
                                        self.send_error('Error: ', error)))

    def refresh_balance(self, api):
        self.portfolio = api.get('/portfolio/balance')
        balance = self.portfolio['balance'] / 100
        if not balance:
            raise ValueError('Balance cannot be retrieved')
        self.balance_label.config(text=f'Available balance: ${balance:.2f}')
        self.last_updated_label.config(text=f'Last updated (UTC): {dt.datetime.now(dt.timezone.utc)}')
        self.balance = balance

    def save_settings(self):
            settings = {
                "kalshi_api_key": self.api_key_entry.get().strip(),
                "pem_path": self.private_key_path_entry.get().strip(),
                "environment": self.environment.get(),
            }
    
            with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
                json.dump(settings, file, indent=4)
    
    
    def load_settings(self):
        if not SETTINGS_FILE.exists():
            return

        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
                settings = json.load(file)

            environment = settings.get("environment")
            if environment in ("Demo", "Production"):
                self.environment.set(environment)

            self.api_key_entry.delete(0, tk.END)
            self.api_key_entry.insert(
                0, settings.get("kalshi_api_key", "")
            )

            self.private_key_path_entry.delete(0, tk.END)
            self.private_key_path_entry.insert(
                0, settings.get("pem_path", "")
            )

        except (OSError, ValueError) as exc:
            self.send_error('Error: ',exc)

    def send_error(self, head, text):
        messagebox.showinfo(head, text)
        raise ValueError(text)

    def browse_pem(self):
        path = filedialog.askopenfilename(
            title="Select Kalshi private key PEM",
            filetypes=[("PEM files", "*.pem"), ("All files", "*.*")]
        )
        if path:
            self.private_key_path_entry.delete(0, "end")
            self.private_key_path_entry.insert(0, path)