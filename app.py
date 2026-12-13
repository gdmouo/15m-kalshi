import threading
import datetime as dt
import tkinter as tk
import json
from tkinter import messagebox

from app_ui import (AppUI)
from kalshi_api import (KalshiAPI)
from kalshi_websocket import (KalshiWebSocket)
from machine import (Machine)
from coinbase_websocket import(CoinbaseWebSocket)
from coinbase_api import (CoinbaseAPI)

from config import(SERIES_TICKERS, SETTINGS_FILE, LOGONORMAL, EMPIRICAL, ABLITERATION_T, MIX, WHATEVERTHISIS, QUARTER_KELLY, FULL_KELLY, HALF_KELLY, DEMO,
                   PRODUCTION, IMMEDIATE_OR_CANCEL, FILL_OR_KILL, GOOD_TILL_CANCELED, ExecutionLoopParams, MACHINE_A_ORDER_HISTORY_FILE, 
                   MACHINE_B_ORDER_HISTORY_FILE, MACHINE_C_ORDER_HISTORY_FILE, MACHINE_D_ORDER_HISTORY_FILE)

REFRESH_BALANCE_INTERVAL = 5

class App:
    def __init__(self, root):
        self.root = root
        self.coinbase_api = CoinbaseAPI()
        self.ui = AppUI(root, self)
        self.api = None
        self.balance = 0
        self.refresh_thread = threading.Event()
        self.refresh_running = False
        self.portfolio = None
        self.machines_running = False
        self.kalshi_web_socket = None
        self.coinbase_web_socket = None
        self.machines = {}
        self.init_machines()

    def run_worker(self, job, success, error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.root.after(0, lambda e=str(exc):
                                (error(e) if error else messagebox.showinfo('Error:', e)))
            else:
                self.root.after(0, lambda result=result: success(result))
        threading.Thread(target=worker, daemon=True).start()

    def init_machines(self):
        params = self.load_settings()
        ui = self.ui
        self.machines.update({"KXBTC15M": Machine(self.root, ui.machine_panels[0], self, params, MACHINE_A_ORDER_HISTORY_FILE, "KXBTC15M")})
        self.machines.update({"KXETH15M": Machine(self.root, ui.machine_panels[1], self, params, MACHINE_B_ORDER_HISTORY_FILE, "KXETH15M")})
        self.machines.update({"KXSOL15M": Machine(self.root, ui.machine_panels[2], self, params, MACHINE_C_ORDER_HISTORY_FILE, "KXSOL15M")})
        self.machines.update({"KXXRP15M": Machine(self.root, ui.machine_panels[3], self, params, MACHINE_D_ORDER_HISTORY_FILE, "KXXRP15M")})

    def connect_to_api(self):
        ui = self.ui
        api_key = ui.api_key_entry.get().strip()
        private_path = ui.private_key_path_entry.get().strip()
        env = ui.environment.get()

        ui.api_connection_label.config(text='Connecting…')

        def job():
            api = KalshiAPI(api_key, private_path, env)
            self.refresh_balance(api)
            return api
        def success(result):
            self.api = result
            ui.api_connection_label.config(text='Connected')
            ui.connect_button.configure(state='disabled')
            self.save_settings()
            if self.refresh_running == False:
                self.start_refresh_balance()

            self.kalshi_web_socket = KalshiWebSocket(self.root, SERIES_TICKERS, api_key, private_path, env)
            self.coinbase_web_socket = CoinbaseWebSocket(self.root, SERIES_TICKERS)

            for machine in self.machines.values():
                machine.set_sockets(self.kalshi_web_socket, self.coinbase_web_socket)

        self.run_worker(job, success,
                        lambda error: (self.ui.api_connection_label.config(text='Not connected'),
                                        messagebox.showinfo('Error:', str(error))))

    def start_refresh_balance(self):
        api = self.api
        self.refresh_balance_running = True

        def worker():
            try:
                self.refresh_balance_loop(api, REFRESH_BALANCE_INTERVAL)
            except Exception as exc:
                messagebox.showinfo('Error:', str(exc))        
            finally:
                self.refresh_thread.set()
                self.refresh_balance_running = False
                self.root.after(0, lambda: None)

        threading.Thread(target=worker, daemon=True).start()

    def refresh_balance_loop(self, api, interval):
        while not self.refresh_thread.wait(interval):
            try:
                self.refresh_balance(api)
            except Exception:
                continue
            continue

    def refresh_balance(self, api):
        self.portfolio = api.get('/portfolio/balance')
        balance = self.portfolio['balance'] / 100
        if not balance:
            raise ValueError('Balance cannot be retrieved')
        self.ui.balance_label.config(text=f'Available balance: ${balance:.2f}')
        self.ui.last_updated_label.config(text=f'Last updated (UTC): {dt.datetime.now(dt.timezone.utc)}')
        self.balance = balance

    def save_settings(self):
        ui = self.ui

        settings = {
            "kalshi_api_key": ui.api_key_entry.get().strip(),
            "pem_path": ui.private_key_path_entry.get().strip(),
            "environment": ui.environment.get(),
            "kelly_fraction": ui.kelly_fraction.get(),
            "min_bal": str(ui.bal_min_entry.get().strip()),
            "max_bal": str(ui.bal_max_entry.get().strip()),
            "tp": str(ui.tp_entry.get().strip()),
            "sl": str(ui.sl_entry.get().strip()),
            "estimation_method": str(ui.estimation_method.get()),
            "market_wait_time": str(ui.market_wait_time.get()),
            "edge_minimum": str(ui.edge_min_entry.get()),
            "machine_interval": str(ui.sec_entry.get()),
            "extension_a": ui.extension_a_bool.get(),
            "extension_b": ui.extension_b_bool.get(),
            "extension_c": ui.extension_c_bool.get(),
            "extension_d": ui.extension_d_bool.get(),
            "extension_e": ui.extension_e_bool.get(),
            "extension_f": ui.extension_f_bool.get(),
            "extension_g": ui.extension_g_bool.get(),
            "extension_h": ui.extension_h_bool.get(),
            "time_in_force": ui.time_in_force.get(),
            "machine_a_enabled": ui.enable_m_a.get(),
            "machine_b_enabled": ui.enable_m_b.get(),
            "machine_c_enabled": ui.enable_m_c.get(),
            "machine_d_enabled": ui.enable_m_d.get(),
        }

        with open(SETTINGS_FILE, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)
    
            
    def load_settings(self):
        ui = self.ui

        if not SETTINGS_FILE.exists():
            return

        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as file:
                settings = json.load(file)

            market_wait_time=settings.get("market_wait_time","")
            ui.market_wait_time.delete(0, tk.END)
            ui.market_wait_time.insert(
                0, market_wait_time
            )

            min_balance=settings.get("min_bal", "")
            ui.bal_min_entry.delete(0, tk.END)
            ui.bal_min_entry.insert(
                0, min_balance
            )

            max_balance=settings.get("max_bal", "")
            ui.bal_max_entry.delete(0, tk.END)
            ui.bal_max_entry.insert(
                0, max_balance
            )

            edge_minimum=settings.get("edge_minimum", "")
            ui.edge_min_entry.delete(0, tk.END)
            ui.edge_min_entry.insert(
                0, edge_minimum
            )

            tp=settings.get("tp", "")
            ui.tp_entry.delete(0, tk.END)
            ui.tp_entry.insert(
                0, tp
            )

            sl=settings.get("sl", "")
            ui.sl_entry.delete(0, tk.END)
            ui.sl_entry.insert(
                0, sl
            )

            estimation_method = settings.get("estimation_method","")
            if estimation_method in (LOGONORMAL,EMPIRICAL,ABLITERATION_T,MIX,WHATEVERTHISIS):
                ui.estimation_method.set(estimation_method)

            kelly_fraction = settings.get("kelly_fraction","")
            if kelly_fraction in (QUARTER_KELLY,HALF_KELLY,FULL_KELLY):
                ui.kelly_fraction.set(kelly_fraction)

            environment = settings.get("environment","")
            if environment in (DEMO,PRODUCTION):
                ui.environment.set(environment)

            time_in_force = settings.get("time_in_force","")
            if time_in_force in (IMMEDIATE_OR_CANCEL,FILL_OR_KILL):
                ui.time_in_force.set(time_in_force)

            api_key=settings.get("kalshi_api_key", "")
            ui.api_key_entry.delete(0, tk.END)
            ui.api_key_entry.insert(
                0, api_key
            )

            private_key_path=settings.get("pem_path", "")
            ui.private_key_path_entry.delete(0, tk.END)
            ui.private_key_path_entry.insert(
                0, private_key_path
            )

            machine_interval=settings.get("machine_interval","")
            ui.sec_entry.delete(0, tk.END)
            ui.sec_entry.insert(
                0, machine_interval
            )

            extension_a=settings.get("extension_a", False)
            ui.extension_a_bool.set(extension_a)

            extension_b=settings.get("extension_b", False)
            ui.extension_b_bool.set(extension_b)

            extension_c=settings.get("extension_c", False)
            ui.extension_c_bool.set(extension_c)

            extension_d=settings.get("extension_d", False)
            ui.extension_d_bool.set(extension_d)

            extension_e=settings.get("extension_e", False)
            ui.extension_e_bool.set(extension_e)

            extension_f=settings.get("extension_f", False)
            ui.extension_f_bool.set(extension_f)

            extension_g=settings.get("extension_g", False)
            ui.extension_g_bool.set(extension_g)

            extension_h=settings.get("extension_h", False)
            ui.extension_h_bool.set(extension_h)

            ui.enable_m_a.set(settings.get("machine_a_enabled", False))
            ui.enable_m_b.set(settings.get("machine_b_enabled", False))
            ui.enable_m_c.set(settings.get("machine_c_enabled", False))
            ui.enable_m_d.set(settings.get("machine_d_enabled", False))
            
            
            return ExecutionLoopParams(
                kelly_fraction=kelly_fraction,
                minimum_balance=min_balance,
                maximum_balance=max_balance,
                estimation_method=estimation_method,
                market_wait_time=market_wait_time,
                edge_minimum=edge_minimum,
                machine_interval=machine_interval,
                tp=tp,
                sl=sl,
                extension_a=extension_a,
                extension_b=extension_b,
                extension_c=extension_c,
                extension_d=extension_d,
                extension_e=extension_e,
                extension_f=extension_f,
                extension_g=extension_g,
                extension_h=extension_h,
                time_in_force=time_in_force
            )    
        except (OSError, ValueError) as exc:
            self.send_error('Error: ',exc)

    def execute_machines(self):
        if self.machines_running:
            if self._next_machine_start is not None:
                self.root.after_cancel(self._next_machine_start)
                self._next_machine_start = None

            for machine in self._started_machines:
                machine.toggle_execution_loop()
            self._started_machines.clear()

            self.machines_running = False
            self.ui.execute_loop_button.config(text="Execute")
            self.ui.reenable_all_ui_buttons()
            return

        enabled_machines = [
            machine
            for enabled, machine in (
                (self.ui.enable_m_a, self.machines["KXBTC15M"]),
                (self.ui.enable_m_b, self.machines["KXETH15M"]),
                (self.ui.enable_m_c, self.machines["KXSOL15M"]),
                (self.ui.enable_m_d, self.machines["KXXRP15M"]),
            )
            if enabled.get()
        ]
        if not enabled_machines:
            return

        self.save_settings()
        params = self.load_settings()
        if params is not None:
            for machine in enabled_machines:
                machine.update_settings(params)

        stagger_ms = 1000
        self._next_machine_start = None
        self._started_machines = []
        self.machines_running = True
        self.ui.execute_loop_button.config(text="Halt")
        self.ui.disable_all_ui_buttons()

        def start_next(index):
            self._next_machine_start = None
            machine = enabled_machines[index]
            machine.toggle_execution_loop()
            self._started_machines.append(machine)

            if index + 1 < len(enabled_machines):
                self._next_machine_start = self.root.after(
                    stagger_ms, start_next, index + 1
                )

        start_next(0)

