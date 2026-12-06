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
    FULL_KELLY,
    QUARTER_KELLY,
    HALF_KELLY,
    LOGONORMAL,
    EMPIRICAL,
    LOG_EMP,
    GOOD_TILL_CANCELED,
    ExecutionLoopParams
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
    def __init__(self, root, panel, parent_app, params, order_history_path, series_ticker):
        self.loop_thread = threading.Event()
        self.loop_index = 0
        self.loop_running = False

        self.last_order_market_ticker = ""
        self.last_order_side = ""
        self.last_order_count = 0
        self.last_order_price = 0

        self.panel = panel
        self.root = root
        self.parent_app = parent_app
        self.order_file = order_history_path
        self.series_ticker = series_ticker

        self.kelly_fraction = ""
        self.minimum_balance = 0
        self.maximum_balance = 0
        self.estimation_method = ""
        self.market_wait_time = 0
        self.edge_minimum = 0
        self.machine_interval = 5
        self.tp = 100
        self.sl = 100
        self.extension_a = False
        self.extension_b = False
        self.extension_c = False
        self.time_in_force = ""

        self.update_settings(params)
        self.build_ui()

    def update_settings(self, params):
        self.kelly_fraction = params.kelly_fraction
        if params.minimum_balance != "":
            self.minimum_balance = Decimal(params.minimum_balance)

        if params.maximum_balance != "":
            self.maximum_balance = Decimal(params.maximum_balance)

        if params.market_wait_time != "":
            self.market_wait_time = Decimal(params.market_wait_time)

        if params.edge_minimum != "":
            self.edge_minimum = Decimal(params.edge_minimum)

        if params.machine_interval != "":
            self.machine_interval = Decimal(params.machine_interval)

        if params.tp != "":
            self.tp = Decimal(params.tp)

        if params.sl != "":
            self.sl = Decimal(params.sl)

        self.estimation_method = params.estimation_method
        self.extension_a = params.extension_a
        self.extension_b = params.extension_b
        self.extension_c = params.extension_c
        self.time_in_force = params.time_in_force

    def build_ui(self):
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

    def toggle_execution_loop(self):   
        try:
            ticker, multiplier, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time, edge_minimum, interval, tp, sl, time_in_force = self.get_execution_loop_param()
        except Exception as exc:
            self.send_error('Error: ', exc)

        if self.loop_running == True:
            self.write_to_machine('Halting')
            self.loop_thread.set()
            self.loop_running = False
            return

        self.loop_thread.clear()
        self.loop_running = True

        def worker():
            try:
                self.execution_loop(interval=interval, series_ticker=ticker, multiplier=multiplier, api=api, constant_bankroll=bal_min, maximum_balance=bal_max, starting_intent=starting_intent, estimation_method=estimation_method, market_wait_time=market_wait_time,edge_minimum=edge_minimum, take_profit_percentage=tp,stop_loss_percentage=sl,time_in_force=time_in_force)
            except Exception as exc:
                self.send_error('Error: ', exc)          
            finally:
                self.loop_index = 0
                self.loop_thread.set()
                self.loop_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def get_execution_loop_param(self):
        if not self.parent_app.api:
            self.send_error('Error: ', 'Not connected to API.')
        api = self.parent_app.api
        ticker = self.series_ticker

        try:
            tp = self.tp / 100
            sl = self.sl / 100

            if not all(v.is_finite() for v in (tp, sl)) or tp <= 0 or not 0 < sl:
                raise ValueError('tp and sl invalid.')
        except (InvalidOperation, ValueError):
            raise ValueError('tp and sl invalid.')

        if not ticker:
            raise ValueError('Ticker not set.')

        kelly_fraction = self.kelly_fraction

        if kelly_fraction == FULL_KELLY:
            multiplier = 1.0

        elif kelly_fraction == HALF_KELLY:
            multiplier = 0.5

        elif kelly_fraction == QUARTER_KELLY:
            multiplier = 0.25

        balance = Decimal(self.parent_app.balance)

        try: 
            bal_min = self.minimum_balance
            bal_max = self.maximum_balance
        except (InvalidOperation, ValueError):
                raise ValueError('bal_min and bal_max invalid.')

        #if not all(v.is_finite() for v in (bal_min, bal_max)) or not bal_min < balance or not bal_max > balance:
        #    raise ValueError('bal_min and bal_max invalid.')

        estimation_method = self.estimation_method
        starting_intent = INTEND_BUY
        market_wait_time = self.market_wait_time
        edge_minimum = self.edge_minimum
        interval = self.machine_interval
        time_in_force = self.time_in_force

        return ticker, multiplier, api, bal_min, bal_max, estimation_method, starting_intent, market_wait_time, edge_minimum, interval, tp, sl, time_in_force

    def execution_loop(self, interval, series_ticker, 
                       multiplier, api, constant_bankroll, maximum_balance, starting_intent,
                       estimation_method, market_wait_time,edge_minimum,take_profit_percentage, stop_loss_percentage,time_in_force):
        intent = starting_intent

        self.write_to_machine(f"Began execution with {multiplier:.2f} kelly wager multiplier, {series_ticker} TICKER.")

        while not self.loop_thread.wait(interval):
            if Decimal(self.parent_app.balance) <= maximum_balance:
                raise Exception("Minimum balance exceeded.")

            self.write_to_machine(f'Intent: {intent}')

            if intent == INTEND_BUY:
                try:
                    market_data, market_ticker = self.get_market_data_and_market_ticker(api, series_ticker)
                    minutes_remaining = self.get_minutes_remaining(market_data)
                    self.check_wait_time(minutes_remaining, market_wait_time)                 
                    self.verify_market_positions(api,market_ticker,intent)
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method,series_ticker,INTEND_BUY)
                    up_price, down_price = self.get_contract_price_in_cents(market_data)
                    if self.extension_a == True:
                        balance = constant_bankroll
                    else:
                        balance = self.parent_app.balance
                    up_wager, down_wager = self.get_wagers_in_dollars(up_price,down_price,up_estimate,down_estimate,balance,multiplier)
                    wager, limit, side, estimate = self.select_preferred_side(up_wager,down_wager,up_price,down_price, up_estimate, down_estimate)
                    count, limit = self.get_contract_count(wager, limit)
                    self.check_edge(count,limit,estimate,edge_minimum)
                    self.under_x_minute_check(estimate,minutes_remaining,limit)
                    self.verify_index_balance(api, market_ticker, count * limit)
                    fill_count = self.attempt_order(api, side, limit, market_ticker, count, intent, False, time_in_force)
                    self.review_attempt(fill_count, side, limit, market_ticker, time_in_force, count)
                    continue
                except MonitorStateError as exc:
                    intent = INTEND_SELL
                    self.write_to_machine(f'{exc} Restarting on {intent}.')
                    continue
                except Exception as exc:
                    self.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.write_to_machine(f'{e} Restarting.')
                    continue
            else:
                try:
                    side, market_ticker = self.load_program_order_history()
                    market_data, current_ticker = self.get_market_data_and_market_ticker(api, series_ticker)
                    if (str(market_ticker) != str(current_ticker)):
                        intent = INTEND_BUY
                        self.write_to_machine(f'{str(market_ticker)} != {str(current_ticker)}. Restarting on {intent}.')
                        self.force_sell_button.configure(state='disabled')
                        self.clear_program_order_display()
                        continue
                    self.verify_market_positions(api, market_ticker,INTEND_SELL)
                    bid, count = self.get_current_bid_and_count(api, market_ticker, side)
                    self.force_sell_button.configure(state='normal')
                    up_estimate, down_estimate = self.get_win_estimates(estimation_method, series_ticker,INTEND_BUY)
                    estimate = up_estimate if side == SIDE_UP else down_estimate
                    self.get_all_win_estimates(side,series_ticker)
                    self.review_bid(take_profit_percentage, stop_loss_percentage, bid)
                    fill_count = self.attempt_order(api, side, bid, market_ticker, count, intent, True, IMMEDIATE_OR_CANCEL)
                    self.review_sell(fill_count, count)
                    self.write_to_machine(f'restarting on {intent}.')
                    intent = INTEND_BUY
                    self.force_sell_button.configure(state='disabled')
                    continue
                except MonitorStateError:
                    intent = INTEND_BUY
                    self.write_to_machine(f'Restarting on {intent}.')
                    self.force_sell_button.configure(state='disabled')
                    self.clear_program_order_display()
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

    def get_market_data_and_market_ticker(self, api, series_ticker):
        markets = api.markets(series_ticker)['markets']
        market_data = markets[0]
        market_ticker = market_data['ticker']
        self.write_to_machine(f'Market ticker: {market_ticker}')
        return market_data, market_ticker

    def verify_market_positions(self, api, market_ticker, intent):
        positions = api.get_pages('/portfolio/positions', 'market_positions', {'ticker': market_ticker})

        position_present = False
        for position in positions:
            position_present = True
            
        if position_present == False:
            if intent == INTEND_SELL:
                raise MonitorStateError("No valid order.")
            else:
                return
        else:
            position = positions[0]
            market_exposure = Decimal(str(position['market_exposure_dollars']))
            if intent == INTEND_BUY:
                if market_exposure > 0.0:
                    raise MonitorStateError('Found valid previous order.')
                else:
                    raise Exception("Order already exists.")
            else:
                if market_exposure > 0.0:
                    return
                else:
                    raise MonitorStateError("Invalid.")
                
    def get_all_win_estimates(self, side, series_ticker):
        estimator = WinEstimator(self.parent_app.api, series_ticker)
        log_up_win_estimate = estimator.prob_above_lognormal()
        estimator = WinEstimator(self.parent_app.api, series_ticker)
        emp_up_win_estimate = estimator.prob_above_empirical()

        if str(side) == str(SIDE_UP):
            self.win_estimate.config(text=f'{log_up_win_estimate * 100:.2f}%; {emp_up_win_estimate * 100:.2f}%')
            if (log_up_win_estimate >= 0.5) and (emp_up_win_estimate >= 0.5):
                self.win_estimate.config(foreground="green")
            else:
                self.win_estimate.config(foreground="red")
        else:
            down_a =1-log_up_win_estimate
            down_b =1-emp_up_win_estimate
            self.win_estimate.config(text=f'{down_a * 100:.2f}%; {down_b * 100:.2f}%')
            if (down_a >= 0.5) and (down_b >= 0.5):
                self.win_estimate.config(foreground="green")
            else:
                self.win_estimate.config(foreground="red")
    
    def get_win_estimates(self, estimation_method, series_ticker,intent):
        if (estimation_method == LOGONORMAL):
            estimator = WinEstimator(self.parent_app.api, series_ticker)
            up_win_estimate = estimator.prob_above_lognormal()
        elif (estimation_method == EMPIRICAL):
            estimator = WinEstimator(self.parent_app.api, series_ticker)
            up_win_estimate = estimator.prob_above_empirical()
        else:
            if (intent == INTEND_BUY):
                log_estimator = WinEstimator(self.parent_app.api, series_ticker)
                up_win_estimate = log_estimator.prob_above_lognormal()
            else:
                emp_estimator = WinEstimator(self.parent_app.api, series_ticker)
                up_win_estimate = emp_estimator.prob_above_empirical()

        down_win_estimate = 1 - up_win_estimate
        self.write_to_machine(f'UP win estimate: {(up_win_estimate*100):.2f}%; DOWN win estimate: {(down_win_estimate*100):.2f}%')
        return up_win_estimate, down_win_estimate

    def get_contract_price_in_cents(self, market_data):
        up_price_cents = market_price_cents(market_data, SIDE_UP)
        down_price_cents = market_price_cents(market_data, SIDE_DOWN)
        if any(price is None or not 0 < price < 100 for price in (up_price_cents, down_price_cents)):
            raise Exception("Waiting for valid quotes.")

        self.write_to_machine(f'UP price: ${(up_price_cents / 100):.2f}; DOWN price ${(down_price_cents / 100):.2f}')
        return up_price_cents, down_price_cents

    def get_wagers_in_dollars(self, up_price, down_price, up_estimate, down_estimate, balance, multiplier):
        kelly_calculator = KellyCalculator()
        kelly_up_wager = kelly_calculator.calculate(up_estimate, up_price, balance, multiplier)
        kelly_down_wager = kelly_calculator.calculate(down_estimate, down_price, balance, multiplier)

        self.write_to_machine(f'UP wager: ${kelly_up_wager:.2f}; DOWN wager: ${kelly_down_wager:.2f}')
        return kelly_up_wager, kelly_down_wager

    def check_edge(self, count, limit, estimate, edge_minimum):
        price = Decimal(limit)
        fair_price = Decimal(estimate)
        fees = self.calculate_fees(count, limit)
        fees = Decimal(fees)

        if self.extension_c == False:
            dec_count = Decimal(count)
            fees = Decimal(str(fees)).quantize(
                    Decimal('0.01'), rounding=ROUND_UP
                )
            fees = fees/dec_count

        edge = fair_price - (price + fees)
        edge = Decimal(edge)
        

        if not (edge >= edge_minimum):
            raise Exception(f"Edge {edge:.4f} < edge_minimum {edge_minimum:.4f}")

        self.write_to_machine(f"Edge {edge:.2f} >= edge_minimum {edge_minimum:.2f}")

    def select_preferred_side(self, kelly_up_wager, kelly_down_wager, up_price, down_price, up_estimate, down_estimate):
        up_price_cents = Decimal(up_price)/100
        down_price_cents = Decimal(down_price)/100

        up_edge = Decimal(up_estimate) - up_price_cents
        down_edge = Decimal(down_estimate) - down_price_cents

        if (up_edge >= down_edge) and (up_edge > 0):
                if up_price:
                    self.write_to_machine(f'Wager: ${kelly_up_wager:.2f}; Limit: ${(up_price/100):.2f}; Side: {SIDE_UP}')
                return kelly_up_wager, up_price, SIDE_UP, up_estimate
        elif (down_edge > up_edge) and (down_edge > 0):
                if down_price:
                    self.write_to_machine(f'Wager: ${kelly_down_wager:.2f}; Limit: ${(down_price/100):.2f}; Side: {SIDE_DOWN}')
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

        if count <= 0.01:
            raise ValueError("Contract count < 0.01.")

        self.write_to_machine(f'Count: {count:.2f}; Adjusted limit: ${limit}')

        return count, limit

    def under_x_minute_check(self, selected_estimate, minutes_remaining, selected_limit):

        if self.extension_b == False:
            return
        if minutes_remaining <= 5:
            min = Decimal(0.40)
            if (Decimal(selected_limit) < min):
                raise ValueError(f'Limit < ${min:.2f} under 5 minutes.')
    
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
            self.write_to_machine("Balance verified.")
        else:
            self.write_to_machine("Sufficient funds held. Proceeding...")
            self.write_to_machine("Balance verified.")
        return

    def calculate_fees(self, count, contract_price):
        fee = float(0.07) * float(count) * float(contract_price) * (float(1) - float(contract_price))
        return fee

    def attempt_order(self, api, selected_side, selected_limit, market_ticker, count, intent, reduce, time_in_force):
        client_order_id = str(uuid4()) 
        side = selected_side
        limit = selected_limit

        if self.last_order_market_ticker == market_ticker and time_in_force == GOOD_TILL_CANCELED:
            raise Exception("GOOD TILL CANCELLED order already made. Waiting.")
        
        if intent == INTEND_SELL:
            side = "down" if selected_side == "up" else "down"
            limit = Decimal("1") - limit
            if self.last_order_market_ticker != market_ticker:
                raise Exception("Invalid order.")

        order_result = api.make_order(market_ticker, side, count, limit, client_order_id, time_in_force, reduce)

        fill_count = Decimal(str(order_result['fill_count']))
        if str(time_in_force) != str(GOOD_TILL_CANCELED) and fill_count > 0:
            self.write_to_machine(f'Fill count: {fill_count}')
        return fill_count

    def review_attempt(self, fill_count, selected_side, selected_limit, market_ticker, time_in_force, count):
        if str(time_in_force) == str(GOOD_TILL_CANCELED):
            self.save_program_order_history(selected_side, selected_limit, count.quantize(Decimal("0.01")), market_ticker)
            self.load_program_order_history()
            return
        else:
            if not (fill_count > 0.0):
                raise Exception('Failed to buy.')

            self.save_program_order_history(selected_side, selected_limit, fill_count, market_ticker)
            raise MonitorStateError('Order successful.')

    def get_current_bid_and_count(self, api, market_ticker, side_to_sell):
        count = Decimal(str(self.last_order_count))
        bid, liquidity = api.executable_bid(market_ticker, side_to_sell)

        if bid is None:
            raise Exception("Monitoring: no executable bid.")

        sellable_qty = min(count, liquidity).quantize(Decimal('0.01'), rounding='ROUND_DOWN')

        if sellable_qty <= 0:
            raise Exception(f'Liquidity conflict in bid. Continuing. Count is {count} and liquidity is {liquidity}.')
    
        return bid, sellable_qty

    def review_bid(self, tp, sl, bid):
        original_price = Decimal(str(self.last_order_price))
        target = original_price * (1 + tp)
        stop = original_price * (1 - sl)
        percent_change = ((bid/original_price) - 1)
        self.write_to_machine(f'Current price: ${bid:.2f}; {percent_change * 100:.2f}%;')
        if percent_change < 0:
            self.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
            self.last_order_price_change.config(foreground="red")
        else:
            self.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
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
            self.last_order_price_label.config(text=f"Price: ${last_order_file.get("price", "")}")
            self.last_order_count_label.config(text=f"Count: {last_order_file.get("count", "")} (Total: ${(Decimal(self.last_order_count) * Decimal(self.last_order_price)):.2f})")
            self.last_order_market_label.config(text=f"Ticker: {last_order_file.get("market", "")}")

            return self.last_order_side, self.last_order_market_ticker
        except (OSError, ValueError) as exc:
            return None,None

    def clear_program_order_display(self):
        self.last_order_side_label.config(text=f"Side: -")
        self.last_order_price_label.config(text=f"Contract price: - Current: ( - )")
        self.last_order_count_label.config(text=f"Count: -")
        self.last_order_market_label.config(text=f"Ticker: -")
        self.win_estimate.config(text="")
        self.last_order_price_change.config(text="")


    def build_last_order_view_ui(self):
        frame = ttk.LabelFrame(self.panel, text=f'{self.series_ticker}', padding=10)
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
        self.win_estimate_label = ttk.Label(row, text='Estimated win chance: ')
        self.win_estimate_label.pack(side='left')
        self.win_estimate = ttk.Label(row, text='-')
        self.win_estimate.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_count_label = ttk.Label(row, text='Count: -')
        self.last_order_count_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.last_order_market_label = ttk.Label(row, text='Ticker: -')
        self.last_order_market_label.pack(side='left')
        row = ttk.Frame(frame); row.pack(fill='x', pady=(6, 2))
        self.force_sell_button = ttk.Button(row, text='Attempt sell all', command=self.force_attempt_sell_all)
        self.force_sell_button.pack(side='right')
        self.force_sell_button.configure(state='disabled')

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
                f"{self.last_order_market_ticker}\nSell {count} {side.upper()} at up to ${bid} each.\n"
                "All contracts must be sold, if not then will return.",
            )
            if not confirmed:
                return
            fill_count = self.attempt_order(api, side, bid, market_ticker, count, INTEND_SELL, True, IMMEDIATE_OR_CANCEL)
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
        frame = ttk.LabelFrame(self.panel, text='Machine', padding=10)
        frame.pack(fill='x', pady=7)
        row = ttk.Frame(frame); row.pack(fill='x')
        self.app_text = tk.Text(row, height=70)
        self.app_text.pack(fill='both', expand=True)

    def write_to_machine(self, text):
        self.app_text.configure(state='normal')
        self.app_text.insert(1.0, f'[{dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")}] {text}\n')

    def send_error(self, head, text):
        self.write_to_machine(text)
        messagebox.showinfo(head, text)
        raise ValueError(text)

    def check_wait_time(self, minutes_remaining, wait_time):
        self.write_to_machine(f'Minutes left: {minutes_remaining:.2f}')

        if (15 - wait_time < minutes_remaining):
            raise Exception("Waiting...")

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