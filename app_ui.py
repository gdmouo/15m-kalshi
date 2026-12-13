import tkinter as tk
from tkinter import ttk, filedialog

from config import(LOGONORMAL, EMPIRICAL, ABLITERATION_T, MIX, WHATEVERTHISIS, QUARTER_KELLY, FULL_KELLY, HALF_KELLY, DEMO,
                   PRODUCTION, IMMEDIATE_OR_CANCEL, FILL_OR_KILL, GOOD_TILL_CANCELED, ExecutionLoopParams)

class AppUI:
    def __init__(self, root, app):
        self.root = root
        self.app = app
        self.root.title('Crypto 15M Market Kalshi Bot')
        self.root.state('zoomed')
        self.root.minsize(680, 450) 
        self.machine_panels = {}

        self.build_ui()

    def build_ui(self):
        self.build_panels()
        self.build_auth()
        self.build_settings_ui()

    def build_panels(self):
        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.main_frame.columnconfigure(0, weight=1)
        self.main_frame.rowconfigure(1, weight=1)

        self.settings_panel = ttk.Frame(self.main_frame)
        self.settings_panel.grid(row=0, column=0, sticky="ew", pady=(0, 5))

        self.markets_frame = ttk.Frame(self.main_frame)
        self.markets_frame.grid(row=1, column=0, sticky="nsew")
        self.markets_frame.rowconfigure(0, weight=1)

        machine_panels = [ttk.Frame(self.markets_frame) for _ in range(4)]

        for column, panel in enumerate(machine_panels):
            self.markets_frame.columnconfigure(column, weight=1, uniform="markets")
            panel.grid(row=0, column=column, sticky="nsew", padx=2)

        self.machine_panels = machine_panels
        self.settings_panel.columnconfigure(1, weight=1)

    def build_auth(self):
        frame = ttk.LabelFrame(self.settings_panel, text="Kalshi API connection", padding=10)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=6)

        self.balance_label = ttk.Label(frame, text='Available balance: —', font=('Segoe UI', 14, 'bold'))
        self.balance_label.pack(anchor='w')

        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        self.last_updated_label = ttk.Label(row, text='Last updated: -')
        self.last_updated_label.pack(side='left')
        
        row = ttk.Frame(frame); row.pack(fill='x', pady=5)
        
        ttk.Label(row, text='Environment:', width=14).pack(side='left')
        self.environment = tk.StringVar(value="Production")
        self.environment_combo_box = ttk.Combobox(row, textvariable=self.environment, values=[PRODUCTION,DEMO],state='readonly', width=15)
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
        self.connect_button = ttk.Button(row, text='Connect', command=self.app.connect_to_api)
        self.connect_button.pack(side='left')
        self.api_connection_label = ttk.Label(row, text='Not connected', foreground='chocolate1')
        self.api_connection_label.pack(side='left', padx=12)

    def build_settings_ui(self):
        frame = ttk.Frame(self.settings_panel)
        frame.grid(row=0, column=1, sticky="nsew", padx=(5, 0), pady=6)

        frame.columnconfigure(0, weight=1, uniform="overview")
        frame.columnconfigure(1, weight=1, uniform="overview")
        frame.rowconfigure(0, weight=1)

        left = ttk.LabelFrame(frame, text="Machine settings", padding=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 4))

        right = ttk.LabelFrame(frame, text="Extensions", padding=8)
        right.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        self.execute_loop_button = ttk.Button(row, text='Execute', command=self.app.execute_machines)
        self.execute_loop_button.pack(side='left')
        ttk.Label(row, text='Run every: ').pack(side='left', padx=12)
        self.sec_entry = ttk.Entry(
                row,
                width=10,
            )
        self.sec_entry.pack(side='left', fill='x', expand=False)
        self.sec_entry.insert(0, '5')
        ttk.Label(row, text='seconds').pack(side='left', padx=12)

        self.enable_m_a = tk.BooleanVar(value=True)
        self.enable_m_a_checkbox = ttk.Checkbutton(
            row,
            text="BTC",
            variable=self.enable_m_a,
            command=None
        )
        self.enable_m_a_checkbox.pack(side='left')

        self.enable_m_b = tk.BooleanVar(value=True)
        self.enable_m_b_checkbox = ttk.Checkbutton(
            row,
            text="ETH",
            variable=self.enable_m_b,
            command=None
        )
        self.enable_m_b_checkbox.pack(side='left')

        self.enable_m_c = tk.BooleanVar(value=True)
        self.enable_m_c_checkbox = ttk.Checkbutton(
            row,
            text="SOL",
            variable=self.enable_m_c,
            command=None
        )
        self.enable_m_c_checkbox.pack(side='left')

        self.enable_m_d = tk.BooleanVar(value=True)
        self.enable_m_d_checkbox = ttk.Checkbutton(
            row,
            text="XRP",
            variable=self.enable_m_d,
            command=None
        )
        self.enable_m_d_checkbox.pack(side='left')

        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Manual bankroll').pack(side='left')
        self.bal_min_entry = ttk.Entry(row, width=7)
        self.bal_min_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Balance minimum').pack(side='left')
        self.bal_max_entry = ttk.Entry(row, width=7)
        self.bal_max_entry.pack(side='left', padx=5)

        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Edge min:').pack(side='left')
        self.edge_min_entry = ttk.Spinbox(row, from_=0, to=1, increment=0.01,width=7)
        self.edge_min_entry.set(0)
        self.edge_min_entry.pack(side='left', padx=5)

        ttk.Label(row, text='Market wait time').pack(side='left')
        self.market_wait_time = ttk.Entry(row, width=7)
        self.market_wait_time.insert(0, '12')
        self.market_wait_time.pack(side='left', padx=5)

        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Estimation method: ', width = 17).pack(side='left')
        
        self.estimation_method = tk.StringVar(value=LOGONORMAL)

        self.estimation_method_combo = ttk.Combobox(
        row,
        textvariable=self.estimation_method,
        values=[
            LOGONORMAL,EMPIRICAL,ABLITERATION_T,MIX,WHATEVERTHISIS
        ],
        state="readonly",
        width=18
        )
        self.estimation_method_combo.pack(side="left")

        #row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Buy time in force: ', width = 15).pack(side='left')
                
        self.time_in_force = tk.StringVar(value=IMMEDIATE_OR_CANCEL)

        self.time_in_force_combo = ttk.Combobox(
        row,
        textvariable=self.time_in_force,
        values=[
            IMMEDIATE_OR_CANCEL,FILL_OR_KILL
        ],
        state="readonly",
        width=18
        )
        self.time_in_force_combo.pack(side="left")

        row = ttk.Frame(left); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text="Kelly Fraction:", width=14).pack(side="left")
        self.kelly_fraction = tk.StringVar(value=QUARTER_KELLY)
        self.kelly_fraction_combo = ttk.Combobox(
        row,
        textvariable=self.kelly_fraction,
        values=[
            FULL_KELLY,
            HALF_KELLY,
            QUARTER_KELLY,
        ],
        state="readonly",
        width=18
        )
        self.kelly_fraction_combo.pack(side="left")

        #row = ttk.Frame(left); row.pack(fill='x')
        ttk.Label(row, text='Take profit %').pack(side='left')
        self.tp_entry = ttk.Entry(row, width=7)
        self.tp_entry.insert(0, '50')
        self.tp_entry.pack(side='left', padx=5)
        #ttk.Label(row, text='Stop loss %').pack(side='left')
        self.sl_entry = ttk.Entry(row, width=7)
        self.sl_entry.insert(0, '50')
        self.sl_entry.pack(side='left', padx=5)

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_a_bool = tk.BooleanVar(value=False)
        self.extension_a_checkbox = ttk.Checkbutton(
            row,
            text="Use manual bankroll",
            variable=self.extension_a_bool,
            command=None
        )
        self.extension_a_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_b_bool = tk.BooleanVar(value=False)
        self.extension_b_checkbox = ttk.Checkbutton(
            row,
            text="Just choose winning side",
            variable=self.extension_b_bool,
            command=None
        )
        self.extension_b_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_c_bool = tk.BooleanVar(value=False)
        self.extension_c_checkbox = ttk.Checkbutton(
            row,
            text="Use total fees per contract when checking edge",
            variable=self.extension_c_bool,
            command=None
        )
        self.extension_c_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_d_bool = tk.BooleanVar(value=False)
        self.extension_d_checkbox = ttk.Checkbutton(
            row,
            text="50 cent minimum contract",
            variable=self.extension_d_bool,
            command=None
        )
        self.extension_d_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_e_bool = tk.BooleanVar(value=False)
        self.extension_e_checkbox = ttk.Checkbutton(
            row,
            text="Auto take/stop",
            variable=self.extension_e_bool,
            command=None
        )
        self.extension_e_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_f_bool = tk.BooleanVar(value=False)
        self.extension_f_checkbox = ttk.Checkbutton(
            row,
            text="Keep buying even if order existed",
            variable=self.extension_f_bool,
            command=None
        )
        self.extension_f_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_g_bool = tk.BooleanVar(value=False)
        self.extension_g_checkbox = ttk.Checkbutton(
            row,
            text="Divide bankroll to 4 in last 5 minutes",
            variable=self.extension_g_bool,
            command=None
        )
        self.extension_g_checkbox.pack(side='left')

        row = ttk.Frame(right); row.pack(fill='x')
        self.extension_h_bool = tk.BooleanVar(value=False)
        self.extension_h_checkbox = ttk.Checkbutton(
            row,
            text="Consider Kalshi OBI",
            variable=self.extension_h_bool,
            command=None
        )
        self.extension_h_checkbox.pack(side='left')

    def browse_pem(self):
        path = filedialog.askopenfilename(
            title="Select Kalshi private key PEM",
            filetypes=[("PEM files", "*.pem"), ("All files", "*.*")]
        )
        if path:
            self.private_key_path_entry.delete(0, "end")
            self.private_key_path_entry.insert(0, path)

    def reenable_all_ui_buttons(self):
        self.sec_entry.configure(state='normal')
        self.kelly_fraction_combo.configure(state='normal')
        self.bal_max_entry.configure(state='normal')
        self.bal_min_entry.configure(state='normal')
        self.estimation_method_combo.configure(state='normal')
        self.market_wait_time.configure(state='normal')
        self.edge_min_entry.configure(state='normal')
        self.extension_a_checkbox.state(["!disabled"])
        self.extension_b_checkbox.state(["!disabled"])
        self.extension_c_checkbox.state(["!disabled"])
        self.extension_d_checkbox.state(["!disabled"])
        self.extension_e_checkbox.state(["!disabled"])
        self.extension_f_checkbox.state(["!disabled"])
        self.extension_g_checkbox.state(["!disabled"])
        self.extension_h_checkbox.state(["!disabled"])
        self.tp_entry.configure(state='normal')
        self.sl_entry.configure(state='normal')
        self.enable_m_a_checkbox.state(["!disabled"])
        self.enable_m_b_checkbox.state(["!disabled"])
        self.enable_m_c_checkbox.state(["!disabled"])
        self.enable_m_d_checkbox.state(["!disabled"])
        self.time_in_force_combo.configure(state='normal')

    def disable_all_ui_buttons(self):
        self.sec_entry.configure(state='disabled')
        self.kelly_fraction_combo.configure(state='disabled')
        self.bal_max_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.estimation_method_combo.configure(state='disabled')
        self.market_wait_time.configure(state='disabled')
        self.edge_min_entry.configure(state='disabled')
        self.extension_a_checkbox.state(["disabled"])
        self.extension_b_checkbox.state(["disabled"])
        self.extension_c_checkbox.state(["disabled"])
        self.extension_d_checkbox.state(["disabled"])
        self.extension_e_checkbox.state(["disabled"])
        self.extension_f_checkbox.state(["disabled"])
        self.extension_g_checkbox.state(["disabled"])
        self.extension_h_checkbox.state(["disabled"])
        self.tp_entry.configure(state='disabled')
        self.sl_entry.configure(state='disabled')
        self.enable_m_a_checkbox.state(["disabled"])
        self.enable_m_b_checkbox.state(["disabled"])
        self.enable_m_c_checkbox.state(["disabled"])
        self.enable_m_d_checkbox.state(["disabled"])
        self.time_in_force_combo.configure(state='disabled')
