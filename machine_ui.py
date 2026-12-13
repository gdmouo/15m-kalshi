from tkinter import ttk
import tkinter as tk
from uuid import uuid4
import datetime as dt

class MachineUI:
    def __init__(self, root, panel, series_ticker, parent_app):
        self.panel = panel
        self.root = root
        self.series_ticker = series_ticker
        self.parent_app = parent_app
        self.build_ui()

    def build_ui(self):
        self.build_market_view()
        self.build_market_metrics()
        self.build_last_order_view_ui()
        self.build_machine_text_box_ui()

    def build_market_view(self):
        frame = ttk.LabelFrame(self.panel, text=f'{self.series_ticker}', padding=10)
        frame.pack(fill='x', pady=5)

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Market ticker: ').pack(side='left')
        self.ticker_label = ttk.Label(row, text='')
        self.ticker_label.pack(side='left')
        ttk.Label(row, text='| Time rem: ').pack(side='left')
        self.minutes_remaining = ttk.Label(row, text='')
        self.minutes_remaining.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='UP ask: ').pack(side='left')
        self.yes_ask_label = ttk.Label(row, text='')
        self.yes_ask_label.pack(side='left')
        ttk.Label(row, text='DOWN ask: ').pack(side='left')
        self.no_ask_label = ttk.Label(row, text='')
        self.no_ask_label.pack(side='left')

        self.spread_label = ttk.Label(row, text='')
        self.spread_label.pack(side='left')
        #row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        #ttk.Label(row, text='Est fee: ').pack(side='left')
        self.fee_label = ttk.Label(row, text='')
        self.fee_label.pack(side='left')


        
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='UP edge: ').pack(side='left')
        self.yes_edge_label = ttk.Label(row, text='')
        self.yes_edge_label.pack(side='left')
        ttk.Label(row, text='DOWN edge: ').pack(side='left')
        self.no_edge_label = ttk.Label(row, text='')
        self.no_edge_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='UP k-fraction:').pack(side='left')
        self.kelly_up_fraction = ttk.Label(row, text='')
        self.kelly_up_fraction.pack(side='left')
        ttk.Label(row, text='DOWN k-fraction:').pack(side='left')
        self.kelly_down_fraction = ttk.Label(row, text='')
        self.kelly_down_fraction.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        #ttk.Label(row, text='Spread: ').pack(side='left')
        ttk.Label(row, text='OBI: ').pack(side='left')
        self.obi_label = ttk.Label(row, text='')
        self.obi_label.pack(side='left')
        #row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        #ttk.Label(row, text='OBI: ').pack(side='left')
       # self.obi_label = ttk.Label(row, text='')
       # self.obi_label.pack(side='left')

    def build_market_metrics(self):
        frame = ttk.LabelFrame(self.panel, text=f'Metrics', padding=10)
        frame.pack(fill='x', pady=5)

        row = ttk.Frame(frame); row.pack(fill='x')
        ttk.Label(row, text='UP est:').pack(side='left')
        self.up_estimated_chance = ttk.Label(row, text='')
        self.up_estimated_chance.pack(side='left')
        ttk.Label(row, text='DOWN est:').pack(side='left')
        self.down_estimated_chance = ttk.Label(row, text='')
        self.down_estimated_chance.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.strike = ttk.Label(row, text='Strike: ')
        self.strike.pack(side='left')

        #row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Last 60s benchmark:').pack(side='left')
        self.last_60s_benchmark = ttk.Label(row, text='')
        self.last_60s_benchmark.pack(side='left')

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Current spot: ').pack(side='left')
        self.current_value = ttk.Label(row, text='')
        self.current_value.pack(side='left')
        self.value_difference = ttk.Label(row, text='')
        self.value_difference.pack(side='left')

       # ttk.Label(row, text='Pressure:').pack(side='left')
        #self.current_pressure = ttk.Label(row, text='')
       # self.current_pressure.pack(side='left')

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Current benchmark:').pack(side='left')
        self.current_benchmark = ttk.Label(row, text='')
        self.current_benchmark.pack(side='left')

       # row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
       # ttk.Label(row, text='OBI:').pack(side='left')
      #  self.current_cryp_obi = ttk.Label(row, text='')
       # self.current_cryp_obi.pack(side='left')

        #row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        

    def build_machine_text_box_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Machine', padding=10)
        frame.pack(fill='x', pady=7)
        row = ttk.Frame(frame); row.pack(fill='x')
        self.app_text = tk.Text(row, height=70)
        self.app_text.pack(fill='both', expand=True)

    def build_last_order_view_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Position', padding=10)
        frame.pack(fill='x', pady=5)
        row = ttk.Frame(frame); row.pack(fill='x')
        self.last_order_side_label = ttk.Label(row, text='Side: -')
        self.last_order_side_label.pack(side='left')
        self.last_order_count_label = ttk.Label(row, text='Count: -')
        self.last_order_count_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_price_label = ttk.Label(row, text='Contract price: -')
        self.last_order_price_label.pack(side='left')
        self.last_order_price_change = ttk.Label(row, text='Current: - ( - )')
        self.last_order_price_change.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.force_sell_button = ttk.Button(row, text='Attempt sell all', command=self.parent_app.force_attempt_sell_all)
        self.force_sell_button.pack(side='right')
        self.force_sell_button.configure(state='disabled')

    def clear_program_order_display(self):
        self.last_order_side_label.config(text=f"Side: -")
        self.last_order_price_label.config(text=f"Contract price: - Current: ( - )")
        self.last_order_price_change.config(text='')
        self.last_order_count_label.config(text=f"Count: -")
        self.force_sell_button.configure(state='disabled')

    def write_to_machine(self, text):
        self.app_text.configure(state='normal')
        self.app_text.insert(1.0, f'[{dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")}] {text}\n')