import threading
from tkinter import ttk, messagebox
import tkinter as tk
import json
from decimal import Decimal, InvalidOperation, ROUND_UP
from uuid import uuid4
from datetime import datetime, timezone
import datetime as dt

from config import (
    INTEND_BUY,
    INTEND_SELL,
    SIDE_UP,
    SIDE_DOWN,
    IMMEDIATE_OR_CANCEL,
)

from market_data import (
    market_price_cents
)

from estimators import (
    WinEstimator
)

from kelly import (
    KellyCalculator
)

class LoopMachine:
    def __init__(self, root, panel, parent_app, settings_file_path, order_history_path):
        self.loop_thread = threading.Event()
        self.loop_index = 0
        self.loop_running = False
        self.last_order_ticker = ""
        self.last_order_side = ""
        self.last_order_count = 0
        self.last_order_price = 0
        self.panel = panel
        self.root = root
        self.last_order_percent_change = None
        self.parent_app = parent_app
        self.settings_file = settings_file_path
        self.order_file = order_history_path

        self.build_ui()

        self.load_settings()

    def build_ui(self):
        self.build_settings_ui()
        self.build_last_order_view_ui()
        self.build_machine_text_box_ui()

    def run_worker(self, job, success, error=None):
        def worker():
            try:
                result = job()
            except Exception as exc:
                self.root.after(0, lambda e=str(exc): (error(e)))
            else:
                self.root.after(0, lambda result=result: success(result))
        threading.Thread(target=worker, daemon=True).start()

    def build_ui(self):
        self.build_settings_ui()
        self.build_last_order_view_ui()
        self.build_machine_text_box_ui()

    def build_settings_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Execution settings', padding=10)
        frame.pack(fill='x', pady=5)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.execute_loop_button = ttk.Button(row, text='Execute', command=self.toggle_execution_loop)
        self.execute_loop_button.pack(side='left')
        ttk.Label(row, text='Run every: ').pack(side='left', padx=12)
        self.sec_entry = ttk.Entry(
                row,
                width=10,
            )
        self.sec_entry.pack(side='left', fill='x', expand=False)
        self.sec_entry.insert(0, '5')
        ttk.Label(row, text='seconds').pack(side='left', padx=12)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Balance minimum').pack(side='left')
        self.bal_min_entry = ttk.Entry(row, width=7)
        self.bal_min_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Balance maximum').pack(side='left')
        self.bal_max_entry = ttk.Entry(row, width=7)
        self.bal_max_entry.pack(side='left', padx=5)

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Start on: ').pack(side='left')
        self.monitor_side = tk.StringVar(value='buy')
        self.button_one = ttk.Radiobutton(row, text='BUY', variable=self.monitor_side, value=INTEND_BUY,
                        command=None)
        self.button_one.pack(side='left', padx=5)
        self.button_two = ttk.Radiobutton(row, text='SELL', variable=self.monitor_side, value=INTEND_SELL,
                        command=None)
        self.button_two.pack(side='left', padx=5)

        ttk.Label(row, text='Edge min:').pack(side='left')
        self.edge_min_entry = ttk.Entry(row, width=7)
        self.edge_min_entry.pack(side='left', padx=5)

        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Estimation method: ', width = 17).pack(side='left')
        
        self.estimation_method = tk.StringVar(value="Standard Logistical")

        self.estimation_method_combo = ttk.Combobox(
        row,
        textvariable=self.estimation_method,
        values=[
            "Logonormal", "Empirical"
        ],
        state="readonly",
        width=18
        )
        self.estimation_method_combo.pack(side="left")
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text="Kelly Fraction:", width=14).pack(side="left")
        self.kelly_fraction = tk.StringVar(value="Quarter (25%)")
        self.kelly_fraction_combo = ttk.Combobox(
        row,
        textvariable=self.kelly_fraction,
        values=[
            "Full (100%)",
            "Half (50%)",
            "Quarter (25%)",
        ],
        state="readonly",
        width=18
        )
        self.kelly_fraction_combo.pack(side="left")
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        ttk.Label(row, text='Series ticker:', width = 14).pack(side='left')
        self.series_ticker_entry = tk.StringVar(value="KXBTC15M")

        self.series_ticker_entry_combo = ttk.Combobox(
        row,
        textvariable=self.series_ticker_entry,
        values=[
            "KXBTC15M",
            "KXETH15M",
            "KXSOL15M",
            "KXXRP15M",
            "KXDOGE15M",
            "KXZEC15M",
            "KXNEAR15M",
            "KXHYPE15M"
        ],
        state="readonly",
        width=18
        )
        self.series_ticker_entry_combo.pack(side="left")

        row = ttk.Frame(frame); row.pack(fill='x')
        ttk.Label(row, text='Take profit %').pack(side='left')
        self.tp_entry = ttk.Entry(row, width=7)
        self.tp_entry.insert(0, '50')
        self.tp_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Stop loss %').pack(side='left')
        self.sl_entry = ttk.Entry(row, width=7)
        self.sl_entry.insert(0, '50')
        self.sl_entry.pack(side='left', padx=5)
        ttk.Label(row, text='Market wait time').pack(side='left')
        self.market_wait_time = ttk.Entry(row, width=7)
        self.market_wait_time.insert(0, '12')
        self.market_wait_time.pack(side='left', padx=5)

    def toggle_execution_loop(self):
        self.save_settings_to_file()
                
        try:
            ticker, multiplier, tp, sl, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time = self.get_execution_loop_param()
        except Exception as exc:
            self.send_error('Error: ', exc)

        if self.loop_running == True:
            self.write_to_machine('Halting')
            self.loop_thread.set()
            self.loop_running = False
            self.reenable_all_ui_buttons()
            self.execute_loop_button.config(text="Execute")
            return

        interval = Decimal(5.0)

        try: 
            interval = Decimal(self.sec_entry.get().strip())
        except:
            self.write_to_machine('Interval entered invalid, 5.0 automatically set.')

        self.loop_thread.clear()
        self.loop_running = True
        self.disable_all_ui_buttons()
        self.execute_loop_button.config(text="Halt")

        def worker():
            try:
                self.execution_loop(interval=interval, series_ticker=ticker, multiplier=multiplier, take_profit_percentage=tp, stop_loss_percentage=sl, api=api, minimum_balance=bal_min, maximum_balance=bal_max, starting_intent=starting_intent, estimation_method=estimation_method, market_wait_time=market_wait_time)
            except Exception as exc:
                self.send_error('Error: ', exc)          
            finally:
                self.loop_index = 0
                self.loop_thread.set()
                self.reenable_all_ui_buttons()
                self.execute_loop_button.config(text="Execute")
                self.exit_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def save_settings_to_file(self):
        settings = {
            "kelly_fraction": self.kelly_fraction.get(),
            "min_bal": str(self.bal_min_entry.get().strip()),
            "max_bal": str(self.bal_max_entry.get().strip()),
            "tp_entry": str(self.tp_entry.get().strip()),
            "sl_entry": str(self.sl_entry.get().strip()),
            "estimation_method": str(self.estimation_method.get()),
            "buy_or_sell": str(self.monitor_side.get()),
            "series_ticker": str(self.series_ticker_entry.get()),
            "market_wait_time": str(self.market_wait_time.get()),
            "edge_minimum": str(self.edge_min_entry.get())
        }

        with open(self.settings_file, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)

    def load_settings(self):
        if not self.settings_file.exists():
            return
        
        try:
            with open(self.settings_file, "r", encoding="utf-8") as file:
                settings = json.load(file)

            self.market_wait_time.delete(0, tk.END)
            self.market_wait_time.insert(
                0, settings.get("market_wait_time","")
            )

            self.bal_min_entry.delete(0, tk.END)
            self.bal_min_entry.insert(
                0, settings.get("min_bal", "")
            )

            self.bal_max_entry.delete(0, tk.END)
            self.bal_max_entry.insert(
                0, settings.get("max_bal", "")
            )

            self.edge_min_entry.delete(0, tk.END)
            self.edge_min_entry.insert(
                0, settings.get("edge_minimum", "")
            )

            self.tp_entry.delete(0, tk.END)
            self.tp_entry.insert(
                0, settings.get("tp_entry", "")
            )

            self.sl_entry.delete(0, tk.END)
            self.sl_entry.insert(
                0, settings.get("sl_entry", "")
            )

            series_ticker = settings.get("series_ticker")
            if series_ticker in ("KXBTC15M",
                                    "KXETH15M","KXSOL15M",
                                    "KXXRP15M","KXDOGE15M",
                                                "KXZEC15M",
                                                "KXNEAR15M",
                                                "KXHYPE15M"):
                self.series_ticker_entry.set(series_ticker)

            self.monitor_side.set(settings.get("buy_or_sell", 'buy'))

            estimation_method = settings.get("estimation_method")
            if estimation_method in ("Logonormal", "Empirical"):
                self.estimation_method.set(estimation_method)

            kelly_fraction = settings.get("kelly_fraction")
            if kelly_fraction in ("Quarter (25%)", "Half (50%)", "Full (100%)"):
                self.kelly_fraction.set(kelly_fraction)

        except (OSError, ValueError) as exc:
            self.send_error('Error: ',exc)

    def get_execution_loop_param(self):
        if not self.parent_app.api:
            self.send_error('Error: ', 'Not connected to API.')
        api = self.parent_app.api
        ticker = self.series_ticker_entry.get().strip()

        if not ticker:
            raise ValueError('Ticker not set.')

        kelly_fraction = self.kelly_fraction.get()
        if kelly_fraction == "Full (100%)":
            multiplier = 1.0

        elif kelly_fraction == "Half (50%)":
            multiplier = 0.5

        elif kelly_fraction == "Quarter (25%)":
            multiplier = 0.25

        try:
            tp = Decimal(self.tp_entry.get()) / 100
            sl = Decimal(self.sl_entry.get()) / 100

            if not all(v.is_finite() for v in (tp, sl)) or tp <= 0 or not 0 < sl:
                raise ValueError('tp and sl invalid.')
        except (InvalidOperation, ValueError):
            raise ValueError('tp and sl invalid.')

        balance = Decimal(self.parent_app.balance)

        try: 
            bal_min = Decimal(str(self.bal_min_entry.get().strip()))
            bal_max = Decimal(str(self.bal_max_entry.get().strip()))
        except (InvalidOperation, ValueError):
                raise ValueError('bal_min and bal_max invalid.')

        if not all(v.is_finite() for v in (bal_min, bal_max)) or not bal_min < balance or not bal_max > balance:
            raise ValueError('bal_min and bal_max invalid.')

        estimation_method = self.estimation_method.get()

        starting_intent = self.monitor_side.get()

        market_wait_time = Decimal(str(self.market_wait_time.get()))

        return ticker, multiplier, tp, sl, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time

    def reenable_all_ui_buttons(self):
        self.sec_entry.configure(state='normal')
        self.kelly_fraction_combo.configure(state='normal')
        self.series_ticker_entry_combo.configure(state='normal')
        self.tp_entry.configure(state='normal')
        self.sl_entry.configure(state='normal')
        self.bal_max_entry.configure(state='normal')
        self.bal_min_entry.configure(state='normal')
        self.button_one.configure(state='normal')
        self.button_two.configure(state='normal')
        self.estimation_method_combo.configure(state='normal')
        self.market_wait_time.configure(state='normal')
        self.edge_min_entry.configure(state='normal')

    def disable_all_ui_buttons(self):
        self.sec_entry.configure(state='disabled')
        self.kelly_fraction_combo.configure(state='disabled')
        self.series_ticker_entry_combo.configure(state='disabled')
        self.tp_entry.configure(state='disabled')
        self.sl_entry.configure(state='disabled')
        self.bal_max_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.bal_min_entry.configure(state='disabled')
        self.button_one.configure(state='disabled')
        self.button_two.configure(state='disabled')
        self.estimation_method_combo.configure(state='disabled')
        self.market_wait_time.configure(state='disabled')
        self.edge_min_entry.configure(state='disabled')

    def execution_loop(self, interval, series_ticker, 
                       multiplier, take_profit_percentage, stop_loss_percentage, 
                       api, minimum_balance, maximum_balance, starting_intent,
                       estimation_method, market_wait_time):
        intent = starting_intent

        self.write_to_machine(f"Began execution with {multiplier:.2f} kelly wager multiplier, {series_ticker} TICKER, {(take_profit_percentage*100):.2f}% take profit, {(stop_loss_percentage*100):.2f}% stop loss amount, ${minimum_balance:.2f} minimum, and ${maximum_balance:.2f} max.")

        while not self.loop_thread.wait(interval):
            if Decimal(self.parent_app.balance) <= minimum_balance or (Decimal(self.parent_app.balance) >= maximum_balance):
                return

            if intent == INTEND_BUY:
                try:
                    self.write_to_machine(f'Intent: {intent}')
                    market_data, market_ticker = self.get_market_data_and_market_ticker(api, series_ticker)
                    self.write_to_machine(f'Market ticker: {market_ticker}')
                    if not self.check_wait_time(market_data,15 - market_wait_time):
                        self.write_to_machine("Waiting...")
                        continue                  
                    self.verify_market_positions(api,market_ticker,intent)
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method,series_ticker)
                    self.write_to_machine(f'UP win estimate: {up_estimate:.2f}%; DOWN win estimate: {down_estimate:.2f}%')
                    up_price, down_price = self.get_contract_price_in_cents(market_data)
                    if any(price is None or not 0 < price < 100 for price in (up_price, down_price)):
                        self.write_to_machine("Waiting for valid YES and NO ask quotes.")
                        continue
                    self.write_to_machine(f'UP price: ${(up_price / 100):.2f}; DOWN price ${(down_price / 100):.2f}')
                    up_wager, down_wager = self.get_wagers_in_dollars(up_price,down_price,up_estimate,down_estimate,self.parent_app.balance,multiplier)
                    self.write_to_machine(f'UP wager: ${up_wager:.2f}; DOWN wager: ${down_wager:.2f}')
                    wager, limit, side, estimate = self.select_preferred_side(up_wager,down_wager,up_price,down_price, up_estimate, down_estimate)
                    if limit:
                        self.write_to_machine(f'Wager: ${wager:.2f}; Limit: ${(limit/100):.2f}; Side: {side}')
                    count, limit = self.get_contract_count(wager, limit)
                    self.write_to_machine(f'Count: {count:.2f}; Adjusted limit: ${limit}')
                    self.check_edge(count,limit,estimate)
                    side, limit, count = self.refresh_order(api,limit,series_ticker,estimation_method,multiplier,intent)
                    self.verify_index_balance(api, market_ticker, count * limit)
                    self.write_to_machine("Balance verified.")
                    self.check_min_balance(self.parent_app.balance,minimum_balance,count * limit)
                    fill_count = self.attempt_order(api, side, limit, market_ticker, count, intent, False, IMMEDIATE_OR_CANCEL)
                    self.write_to_machine(f'Fill count: {fill_count}')
                    self.review_attempt(fill_count, side, limit, market_ticker)
                    intent = INTEND_SELL
                    continue
                except Exception as exc:
                    self.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.write_to_machine(f'{e} Restarting.')
                    continue
            else:
                #enable force sell
                #enable button
                try:
                    self.write_to_machine(f'Intent: {intent}')
                    side, market_ticker = self.load_program_order_history()
                    self.write_to_machine(f'Market ticker: {market_ticker}')
                    market_data, _ = self.get_market_data_and_market_ticker(api, series_ticker)
                    self.verify_market_positions(api, market_ticker,INTEND_SELL)
                    bid, count = self.get_current_bid_and_count(api, market_ticker, side)
                    self.force_sell_button.configure(state='normal')
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method, series_ticker)
                    estimate = up_estimate if side == SIDE_UP else down_estimate
                    self.review_bid(take_profit_percentage, stop_loss_percentage, bid, estimate)
                    fill_count = self.attempt_order(api, side, bid, market_ticker, count, intent, True, IMMEDIATE_OR_CANCEL)
                    self.review_sell(fill_count, count)
                    self.write_to_machine(f'restarting on {intent}.')
                    intent = INTEND_BUY
                    self.force_sell_button.configure(state='disabled')
                    continue
                except MonitorStateError:
                #disable force sell
                    intent = INTEND_BUY
                    self.write_to_machine(f'Restarting on {intent}.')
                    self.force_sell_button.configure(state='disabled')
                    continue
                except Exception as exc:
                    self.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.write_to_machine(f'{e} Restarting.')
                    continue
        return

    def review_sell(self, fill_count, qty):
        if not (fill_count > 0.0):
            raise ValueError(f'Failed to sell, restarting loop.')
        else:
            new_count = qty - fill_count
            self.write_to_machine(f'Sold {fill_count} contracts. {new_count} left.')
            self.save_program_order_history(self.last_order_side, self.last_order_price, new_count, self.last_order_market_ticker)

            if (new_count <= 0.0):
                raise MonitorStateError("All contracts sold or unavailable.")
            else:
                raise ValueError("Unsettled contracts still available in position.")

    def refresh_order(self, api, limit, series_ticker, estimation_method, multiplier, intent):
        self.write_to_machine("Refreshing order.")
        refreshed_market_data,_=self.get_market_data_and_market_ticker(api, series_ticker)
        refreshed_up_price, refreshed_down_price = self.get_contract_price_in_cents(refreshed_market_data)
        refreshed_up_estimate, refreshed_down_estimate = self.get_win_estimates(estimation_method,series_ticker)
        refreshed_up_wager, refreshed_down_wager = self.get_wagers_in_dollars(refreshed_up_price,refreshed_down_price,refreshed_up_estimate,refreshed_down_estimate,self.parent_app.balance,multiplier)
        refreshed_selected_wager, refreshed_selected_limit, refreshed_selected_side, refreshed_selected_estimate = self.select_preferred_side(refreshed_up_wager,refreshed_down_wager,refreshed_up_price,refreshed_down_price, refreshed_up_estimate, refreshed_down_estimate)
        refreshed_count, refreshed_selected_limit = self.get_contract_count(refreshed_selected_wager, limit)
        self.check_edge(refreshed_count,refreshed_selected_limit,refreshed_selected_estimate)
        self.write_to_machine(f"Refreshed order: side: {refreshed_selected_side}; limit: ${refreshed_selected_limit:.2f}; side: {refreshed_count:.2f}.")
        return refreshed_selected_side, refreshed_selected_limit, refreshed_count

    def get_market_data_and_market_ticker(self, api, series_ticker):
        markets = api.markets(series_ticker)['markets']
        market_data = markets[0]
        market_ticker = market_data['ticker']
        return market_data, market_ticker

    def verify_market_positions(self, api, market_ticker, intent):
        positions = api.get_pages('/portfolio/positions', 'market_positions', {'ticker': market_ticker})

        position_present = False
        for position in positions:
            position_present = True
            
        if position_present == False:
            if intent == INTEND_SELL:
                raise MonitorStateError()
            else:
                return
        else:
            if intent == INTEND_BUY:
                raise Exception("Order already exists.")

        position = positions[0]
        market_exposure = Decimal(str(position['market_exposure_dollars']))
            
        if market_exposure > 0.0:
            if intent == INTEND_SELL:
                return
            else:
                raise Exception()
        else:
            if intent == INTEND_SELL:
                raise MonitorStateError()
            else:
                return

    def check_min_balance(self, balance, min_balance, estimated_total):
        et = Decimal(estimated_total)
        mb = Decimal(min_balance)
        b = Decimal(balance)

        if not all(value.is_finite() for value in (et, mb, b)):
            raise ValueError("Amounts must be finite")

        if et < 0:
            raise ValueError("Wager total cannot be negative")

        if b - et < mb:
            raise ValueError("Wager would leave balance below the minimum")

    def get_win_estimates(self, estimation_method, series_ticker):
        if (estimation_method == 'Logonormal'):
            estimator = WinEstimator(self.parent_app.api, series_ticker)
            up_win_estimate = estimator.prob_above_lognormal()
        else:
            estimator = WinEstimator(self.parent_app.api, series_ticker)
            up_win_estimate = estimator.prob_above_empirical()

        return up_win_estimate, 1 - up_win_estimate

    def get_contract_price_in_cents(self, market_data):
        up_price_cents = market_price_cents(market_data, SIDE_UP)
        down_price_cents = market_price_cents(market_data, SIDE_DOWN)
        return up_price_cents, down_price_cents

    def get_wagers_in_dollars(self, up_price, down_price, up_estimate, down_estimate, balance, multiplier):
        kelly_calculator = KellyCalculator()
        kelly_up_wager = kelly_calculator.calculate(up_estimate, up_price, balance, multiplier)
        kelly_down_wager = kelly_calculator.calculate(down_estimate, down_price, balance, multiplier)

        return kelly_up_wager, kelly_down_wager

    #todo: consistent params for edge minimum
    def check_edge(self, count, limit, estimate):
        price = Decimal(limit)
        fair_price = Decimal(estimate)
        fees = self.calculate_fees(count, limit)
        fees = Decimal(fees)
        dec_count = Decimal(count)
        fees = fees/dec_count
        edge = fair_price - (price + fees)
        edge = Decimal(edge)

        edge_minimum = Decimal(self.edge_min_entry.get().strip())

        if not (edge >= edge_minimum):
            raise Exception(f"Edge {edge:.2f} < edge_minimum {edge_minimum:.2f}")

        self.write_to_machine(f"Edge {edge:.2f} >= edge_minimum {edge_minimum:.2f}")

    def select_preferred_side(self, kelly_up_wager, kelly_down_wager, up_price, down_price, up_estimate, down_estimate):
        up_price_cents = Decimal(up_price)/100
        down_price_cents = Decimal(down_price)/100

        up_edge = Decimal(up_estimate) - up_price_cents
        down_edge = Decimal(down_estimate) - down_price_cents

        if (up_edge > down_edge) and (up_edge > 0):
                return kelly_up_wager, up_price, SIDE_UP, up_estimate
        elif (down_edge > up_edge) and (down_edge > 0):
                return kelly_down_wager, down_price, SIDE_DOWN, down_estimate
        else:
            raise Exception('No edge.')

    def get_contract_count(self, selected_wager, selected_price):
        wager = Decimal(selected_wager)
        limit = Decimal(selected_price)
        
        first_non_finite = next((value for value in (wager, limit) if not value.is_finite()), None)
        if first_non_finite is not None:
            raise ValueError(f"Invalid value given: {first_non_finite}.")
        if not (wager > 0 and 0 < limit < 100):
            raise ValueError("Invalid value given.")
        
        quantized_limit = limit.quantize(Decimal("0.01"))
        limit = quantized_limit / 100
        count = Decimal(wager / limit)

        if count <= 0.1:
            raise ValueError("Contract count < 0.1.")

        if (limit < 0.08) or (limit > 0.93):
            raise ValueError("Limit < 0.08.")

        return count, limit

    def verify_index_balance(self, api, market_ticker, estimated_total):
        self.write_to_machine("Checking for sufficient funds in index...")
        index = api.market(market_ticker)["exchange_index"] 
        balances_by_exchange = {
            entry["exchange_index"]: Decimal(entry["balance"])
            for entry in self.parent_app.portfolio.get("balance_breakdown", [])
        }
        index_balance = balances_by_exchange.get(index)
        required = estimated_total
        shortfall = (required - index_balance).quantize(Decimal("0.0001"), rounding=ROUND_UP)
        candidates = [(amount, source) for source, amount in balances_by_exchange.items() if source != index and amount >= shortfall]
        _, source = max(candidates)

        transfer_id = str(uuid4())

        if index_balance < estimated_total:
            self.write_to_machine("Initiating transfer...")
            api.transfer_between_indexes(source, index, shortfall, transfer_id)
            self.write_to_machine("Transferred.")
            self.write_to_machine("Sufficient funds held. Proceeding...")
        else:
            self.write_to_machine("Sufficient funds held. Proceeding...")
        return

    def calculate_fees(self, count, contract_price):
        fee = float(0.07) * float(count) * float(contract_price) * (float(1) - float(contract_price))
        fee = Decimal(str(fee)).quantize(
            Decimal('0.01'), rounding=ROUND_UP
        )
        return fee

    def attempt_order(self, api, selected_side, selected_limit, market_ticker, count, intent, reduce, time_in_force):
        client_order_id = str(uuid4()) 
        side = selected_side
        limit = selected_limit
        
        if intent == INTEND_SELL:
            side = "down" if selected_side == "up" else "down"
            limit = Decimal("1") - limit

        order_result = api.make_order(market_ticker, side, count, limit, client_order_id, time_in_force, reduce)

        return Decimal(str(order_result['fill_count']))

    def review_attempt(self, fill_count, selected_side, selected_limit, market_ticker):
        if not (fill_count > 0.0):
            raise Exception('Failed to buy.')

        self.save_program_order_history(selected_side, selected_limit, fill_count, market_ticker)
        return

    def get_current_bid_and_count(self, api, market_ticker, side_to_sell):
        count = Decimal(str(self.last_order_count))
        bid, liquidity = api.executable_bid(market_ticker, side_to_sell)

        if bid is None:
            raise Exception("Monitoring: no executable bid.")

        sellable_qty = min(count, liquidity).quantize(Decimal('0.01'), rounding='ROUND_DOWN')

        if sellable_qty <= 0:
            raise Exception(f'Liquidity conflict in bid. Continuing. Count is {count} and liquidity is {liquidity}.')
    
        return bid, sellable_qty

    def review_bid(self, tp, sl, bid, estimate):
        original_price = Decimal(str(self.last_order_price))
        target = original_price * (1 + tp)
        stop = original_price * (1 - sl)
        percent_change = ((bid/original_price) - 1)
        self.write_to_machine(f'Current price: ${bid:.2f}; {percent_change * 100:.2f}%;')
        self.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
        self.win_estimate.config(text=f'Estimated win chance: {estimate * 100:.2f}%')
        if percent_change < 0:
            self.last_order_price_change.config(foreground="red")
        else:
            self.last_order_price_change.config(foreground="green")
        if stop < bid < target:
            raise Exception(f'Holding.')

    def save_program_order_history(self, side, price, count, market):
        last_order = {
            "side": str(side),
            "price": str(price),
            "count": str(count),
            "market": str(market),
        }

        with open(self.order_file, "w", encoding="utf-8") as file:
            json.dump(last_order, file, indent=4)

    def load_program_order_history(self):
        if not self.order_file.exists(): 
            return None, None

        try:
            with open(self.order_file, "r", encoding="utf-8") as file:
                last_order_file = json.load(file)

            self.last_order_side = last_order_file.get("side", "")
            self.last_order_market_ticker = last_order_file.get("market", "")
            self.last_order_count = last_order_file.get("count", "")
            self.last_order_price = last_order_file.get("price", "")

            self.last_order_side_label.config(text=f"Side: {last_order_file.get("side", "")}")
            self.last_order_price_label.config(text=f"Price: {last_order_file.get("price", "")}")
            self.last_order_count_label.config(text=f"Count: {last_order_file.get("count", "")} (Total: ${(Decimal(self.last_order_count) * Decimal(self.last_order_price)):.2f})")
            self.last_order_market_label.config(text=f"Ticker: {last_order_file.get("market", "")}")

            return self.last_order_side, self.last_order_market_ticker
        except (OSError, ValueError) as exc:
            return None,None
    
    def build_last_order_view_ui(self):
        frame = ttk.LabelFrame(self.panel, text='View last order (Made in program)', padding=10)
        frame.pack(fill='x', pady=5)
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_side_label = ttk.Label(row, text='Side: -')
        self.last_order_side_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_price_label = ttk.Label(row, text='Contract price: -')
        self.last_order_price_label.pack(side='left')
        self.last_order_price_change = ttk.Label(row, text='Current: - ( - )')
        self.last_order_price_change.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.win_estimate = ttk.Label(row, text='Estimated win chance: -')
        self.win_estimate.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_count_label = ttk.Label(row, text='Count: -')
        self.last_order_count_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.force_sell_button = ttk.Button(row, text='Attempt sell all', command=self.force_attempt_sell_all)
        self.force_sell_button.pack(side='left')
        self.force_sell_button.configure(state='disabled')
        #set disabled
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_market_label = ttk.Label(row, text='Ticker: -')
        self.last_order_market_label.pack(side='left')

    def force_attempt_sell_all(self):
        self.force_sell_button.configure(state='disabled')
        try:
            api = self.parent_app.api
            self.write_to_machine(f'Attempting to force sell.')
            side, market_ticker = self.load_program_order_history()
            self.write_to_machine(f'Market ticker: {market_ticker}')
            self.verify_market_positions(api, market_ticker,INTEND_SELL)
            bid, count = self.get_current_bid_and_count(api, market_ticker, side)
            confirmed = messagebox.askyesno(
                "Confirm sell",
                f"{self.last_order_ticker}\nSell {count} {side.upper()} at up to ${bid} each.\n"
                "All contracts must be sold, if not then will return.",
            )
            if not confirmed:
                return
            fill_count = self.attempt_order(api, side, bid, market_ticker, count, INTEND_SELL, False, IMMEDIATE_OR_CANCEL)
            self.review_sell(fill_count, count)
        except Exception as exc:
            messagebox.showinfo(
                "Hi.",
                "Attempted. Check status.",
            )
            self.write_to_machine(str(exc))
            self.force_sell_button.configure(state='disabled')
            return

    def build_machine_text_box_ui(self):
        frame = ttk.LabelFrame(self.panel, text='Process text', padding=10)
        frame.pack(fill='x', pady=7)
        row = ttk.Frame(frame); row.pack(fill='x')
        self.app_text = tk.Text(row, height=70)
        self.app_text.pack(fill='both', expand=True)

    def write_to_machine(self, text):
        self.app_text.configure(state='normal')
        self.app_text.insert(1.0, f'[{dt.datetime.now(dt.timezone.utc)}] {text}\n')

    def send_error(self, head, text):
        self.write_to_machine(text)
        messagebox.showinfo(head, text)
        raise ValueError(text)

    def check_wait_time(self, market_data, wait_time):
        minutes_remaining = self.get_minutes_remaining(market_data)
        self.write_to_machine(f'Minutes left: {minutes_remaining:.2f}')
        if (wait_time > minutes_remaining):
            return True
        return False

    def get_minutes_remaining(self, market_data):
        close_time = datetime.fromisoformat(
            market_data["close_time"].replace("Z", "+00:00")
        )

        current_time = datetime.now(timezone.utc)

        return max(0, (close_time - current_time).total_seconds() / 60)


class MonitorStateError(Exception):
    """Raised when state 2 call results in an error indicating wrong state choice."""
    pass

class ChangeMarketError(Exception):
    pass