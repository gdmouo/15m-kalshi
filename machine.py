import threading
from tkinter import messagebox
import json
from decimal import Decimal, InvalidOperation, ROUND_UP
from uuid import uuid4
from datetime import datetime, timezone
import datetime as dt

from briar_recorder import (BriarRecorder)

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
    ABLITERATION_T,
    WHATEVERTHISIS,
    MIX,
    GOOD_TILL_CANCELED,
)

from win_estimator import (
    WinEstimator
)

from wager_calculator import (
    KellyCalculator
)

from crappenis import (
    CrapVagina
)

from historical_estimator import (HistoricalCoinbaseEstimatorVAGINA)

from machine_ui import (MachineUI)

class Machine:
    def __init__(self, root, panel, parent_app, params, order_history_path, series_ticker):
        self.loop_thread = threading.Event()
        self.loop_index = 0
        self.loop_running = False

        self.last_order_market_ticker = ""
        self.last_order_side = ""
        self.last_order_count = 0
        self.last_order_price = 0
        self.last_edge = 0
        self.current_strike = None

        self.current_kalshi_obi = 0

        self.current_market_ticker = ""

        self.current_up_estimate = None
        self.current_down_estimate = None

        self.last_market_strike_updated = None

        self.current_estimated_fees = 0

        self.last_close_time_updated = None
        self.current_close_time = None

        self.last_percent_change = -1

        self.refresh_api_data_thread = threading.Event()
        self.refresh_api_data_running = False

        self.current_yes_ask = 0
        self.current_no_ask = 0
        self.current_yes_edge = 0
        self.current_no_edge = 0

        self.current_spread = 0

        self.panel = panel
        self.root = root
        self.parent_app = parent_app
        self.order_file = order_history_path
        self.series_ticker = series_ticker
        self.win_estimator = WinEstimator(series_ticker, parent_app)
        self.win_yas_estimator = CrapVagina(series_ticker, parent_app)
        self.vagina_estimator = HistoricalCoinbaseEstimatorVAGINA(series_ticker)

        self.refresh_socket_data_thread = threading.Event()
        self.refresh_socket_data_running = False

        self.briar_recorder = BriarRecorder(self.parent_app)

        self.briar_recorder_2 = BriarRecorder(self.parent_app)
        self.briar_recorder_3 = BriarRecorder(self.parent_app)
        self.briar_recorder_4 = BriarRecorder(self.parent_app)
        self.briar_recorder_5 = BriarRecorder(self.parent_app)
        self.briar_recorder_6 = BriarRecorder(self.parent_app)
        self.briar_recorder_7 = BriarRecorder(self.parent_app)
        self.briar_recorder_8 = BriarRecorder(self.parent_app)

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
        self.extension_d = False
        self.extension_e = False
        self.extension_f = False
        self.extension_g = False 
        self.extension_h = False
        self.time_in_force = ""
        self.kalshi_socket = None
        self.coinbase_socket = None

        self.ui = MachineUI(root,panel,series_ticker,self)

        if params is not None:
            self.update_settings(params)

    def refresh_socket_data_loop(self, interval):
        while not self.refresh_socket_data_thread.wait(interval):
            try:
                self.refresh_socket_data()
            except Exception:
                continue
            continue

    def refresh_socket_data(self):
        data = self.kalshi_socket.market_tickers[self.series_ticker]
        data2 = self.kalshi_socket.crypto_benchmarks[self.series_ticker]
        market_ticker = data["market_ticker"]
        self.current_market_ticker = market_ticker
        self.ui.ticker_label.config(text=f'{market_ticker}')

        yes_bid = data["yes_bid_dollars"]
        yes_ask = data["yes_ask_dollars"]

        if yes_bid:
            yes_bid = Decimal(yes_bid)
            no_ask = 1 - yes_bid 
            self.current_no_ask = no_ask
            self.ui.no_ask_label.config(text=f'${Decimal(no_ask):.2f}')

            lowest_no_ask = 1 - yes_bid
            if yes_ask:
                spread = lowest_no_ask - (1 - Decimal(yes_ask))
                self.current_spread = spread
            self.ui.spread_label.config(text=f'+ {spread} spr')
            
        if yes_ask:
            yes_ask = Decimal(yes_ask)

            self.ui.yes_ask_label.config(text=f'${Decimal(yes_ask):.2f}')
            self.current_yes_ask = yes_ask
            self.current_estimated_fees = self.estimate_fees_per_single_contract(yes_ask)
            self.ui.fee_label.config(text=f'+ {self.current_estimated_fees:.2f} fee')
            no_bid = 1 - yes_ask
            lowest_yes_ask = 1 - no_bid
            if yes_bid:
                spread = lowest_yes_ask - (yes_bid)
                self.current_spread = spread
            self.ui.spread_label.config(text=f'+ {spread:.2f} spr')

        if no_ask and yes_ask:
            diff = yes_ask - no_ask
            if (diff >= 0):
                self.ui.yes_ask_label.config(foreground="green")
                self.ui.no_ask_label.config(foreground="red")
            else:
                self.ui.yes_ask_label.config(foreground="red")
                self.ui.no_ask_label.config(foreground="green")

        avg_60s = data2["avg_60s_data"]['value']

        if avg_60s:
            self.ui.current_benchmark.config(text=f'{avg_60s}')
            avg_60s = Decimal(data2["avg_60s_data"]['value'])

            if self.current_strike is not None:
                diff = avg_60s - self.current_strike
            
            if (diff >= 0):
                self.ui.current_benchmark.config(foreground="green")
            else:
                self.ui.current_benchmark.config(foreground="red")

        try:
            self.ui.last_60s_benchmark.config(text=f'{data2["last_60s_windowed_average_15min"]['value']}')
            final_benchmark = Decimal(data2["last_60s_windowed_average_15min"]['value'])
            if self.current_strike is not None:
                diff = final_benchmark - self.current_strike
            
            if (diff >= 0):
                self.ui.last_60s_benchmark.config(foreground="green")
            else:
                self.ui.last_60s_benchmark.config(foreground="red")
        except Exception:
            self.ui.last_60s_benchmark.config(text=f'')

        data3 = self.coinbase_socket.market_tickers[self.series_ticker]
        spot = data3['price']

        if spot:
            self.ui.current_value.config(text=f'{spot}')
            spot = Decimal(spot)
            if self.current_strike is not None:
                diff = spot - self.current_strike
            
            if (diff >= 0):
                self.ui.current_value.config(foreground="green")
            else:
                self.ui.current_value.config(foreground="red")

    def start_refresh_socket_data(self):
        self.refresh_socket_data_running = True

        def worker():
            try:
                self.refresh_socket_data_loop(0.1)
            except Exception as exc:
                messagebox.showinfo('Error:', str(exc))          
            finally:
                self.refresh_socket_data_thread.set()
                self.refresh_socket_data_running = False
                self.root.after(0, lambda: None)

        threading.Thread(target=worker, daemon=True).start()

    def start_refresh_api_data(self):
        self.refresh_api_data_running = True

        def worker():
            try:
                self.refresh_api_data_loop(0.1)
            except Exception as exc:
                messagebox.showinfo('Error:', str(exc))        
            finally:
                self.refresh_api_data_thread.set()
                self.refresh_api_data_running = False
                self.root.after(0.1, lambda: None)

        threading.Thread(target=worker, daemon=True).start()

    def refresh_api_data_loop(self, interval):
        while not self.refresh_api_data_thread.wait(interval):
            try:
                self.refresh_api_data()
            except Exception:
                continue
            continue

    def refresh_api_data(self):
        #data = self.kalshi_socket.market_tickers[self.series_ticker]
        market_ticker = self.current_market_ticker
        #data["market_ticker"]

        if self.last_market_strike_updated is not None:
            if market_ticker != self.last_market_strike_updated:
                try:
                    strike = self.parent_app.api.market(market_ticker).get("floor_strike")
                    if strike is not None:
                        self.ui.strike.config(text=f'Strike: {strike}')
                        self.current_strike = Decimal(str(strike))
                        self.last_market_strike_updated = market_ticker
                    else:
                        self.ui.strike.config(text='Strike:')
                        self.current_strike = None
                except Exception as exc:
                    print(str(exc))
        else:
            try:
                strike = self.parent_app.api.market(market_ticker).get("floor_strike")
                if strike is not None:
                    self.ui.strike.config(text=f'Strike: {strike}')
                    self.current_strike = Decimal(str(strike))
                    self.last_market_strike_updated = market_ticker
                else:
                    self.ui.strike.config(text='Strike:')
                    self.current_strike = None
            except Exception as exc:
                    print(str(exc))


        if self.last_close_time_updated is not None:
            if market_ticker != self.last_close_time_updated:
                try:
                    market_data = self.parent_app.api.market(market_ticker)
                    close_time = datetime.fromisoformat(
                        market_data["close_time"].replace("Z", "+00:00")
                    )
                    if close_time is not None:
                        self.current_close_time = close_time
                        self.last_close_time_updated = market_ticker
                    else:
                        self.current_close_time = None
                except Exception as exc:
                    print(str(exc))
        else:
            try:
                market_data = self.parent_app.api.market(market_ticker)
                close_time = datetime.fromisoformat(
                    market_data["close_time"].replace("Z", "+00:00")
                )
                if close_time is not None:
                    self.current_close_time = close_time
                    self.last_close_time_updated = market_ticker
                else:
                    self.current_close_time = None
            except Exception as exc:
                    print(str(exc))

        if self.current_close_time is not None:
            current_time = datetime.now(timezone.utc)
            minutes_remaining = max(0, (self.current_close_time - current_time).total_seconds() / 60)
            #
            self.ui.minutes_remaining.config(text=f'{minutes_remaining:.2f}')
        try:
            up_estimate, down_estimate = self.get_win_estimates(self.estimation_method,self.series_ticker,minutes_remaining)
            self.current_up_estimate = up_estimate
            self.current_down_estimate = down_estimate
            self.ui.up_estimated_chance.config(text=f'{up_estimate*100:.2f}%')
            self.ui.down_estimated_chance.config(text=f'{down_estimate*100:.2f}%')
    
            diff = up_estimate - down_estimate
    
            if (diff > 0):
                self.ui.up_estimated_chance.config(foreground="green")
                self.ui.down_estimated_chance.config(foreground="red")
            else:
                self.ui.up_estimated_chance.config(foreground="red")
                self.ui.down_estimated_chance.config(foreground="green")

           # print("wa")
            up_edge, down_edge = self.get_edges(up_estimate, down_estimate, self.current_yes_ask, self.current_no_ask)
          #  print("fjj")
            self.current_yes_edge = up_edge
            self.current_no_edge = down_edge
            self.ui.yes_edge_label.config(text=f'{up_edge:.2f}')
            self.ui.no_edge_label.config(text=f'{down_edge:.2f}')

            up_frac, down_frac = self.get_kelly_fractions(self.current_yes_ask, self.current_no_ask, up_estimate, down_estimate)
            self.ui.kelly_up_fraction.config(text=f'{up_frac*100:.2f}%')
            self.ui.kelly_down_fraction.config(text=f'{down_frac*100:.2f}%')
        except Exception as exc:
            print(str(exc))

        try:
            obi = self.parent_app.api.get_obi(market_ticker)
            self.current_kalshi_obi = Decimal(obi)
            self.ui.obi_label.config(text=f'{obi:.4f}')
        except Exception as exc:
            print(str(exc))
        #try:
           #print("fjke")
           #cryp_obi = self.parent_app.coinbase_api.get_imbalance(self.series_ticker)
           # cryp_obi = cryp_obi['imbalance']
            #print("f")
           # self.ui.current_cryp_obi.config(text=f'{cryp_obi:.4f}')
        #except Exception:
        #    return

    def set_sockets(self, kalshi, coinbase):
        self.kalshi_socket = kalshi
        self.coinbase_socket = coinbase
        self.start_refresh_socket_data()
        self.start_refresh_api_data()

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
        self.extension_d = params.extension_d
        self.extension_e = params.extension_e
        self.extension_f = params.extension_f
        self.extension_g = params.extension_g
        self.extension_h = params.extension_h
        self.time_in_force = params.time_in_force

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
            ticker, multiplier, api, bal_min, bal_max, market_wait_time, edge_minimum, interval, tp, sl, time_in_force = self.get_execution_loop_param()
        except Exception as exc:
            messagebox.showinfo('Error:', str(exc))

        if self.loop_running == True:
            self.ui.write_to_machine('Halting')
            self.loop_thread.set()
            self.loop_running = False
            return

        self.loop_thread.clear()
        self.loop_running = True

        def worker():
            try:
                self.execution_loop(interval=interval, series_ticker=ticker, multiplier=multiplier, api=api, constant_bankroll=bal_min, maximum_balance=bal_max, market_wait_time=market_wait_time,edge_minimum=edge_minimum, take_profit_percentage=tp,stop_loss_percentage=sl,time_in_force=time_in_force)
            except Exception as exc:
                messagebox.showinfo('Error:', str(exc))          
            finally:
                self.loop_index = 0
                self.loop_thread.set()
                self.loop_running = False
                self.root.after(0, lambda: None)
        threading.Thread(target=worker, daemon=True).start()

    def get_execution_loop_param(self):
        if not self.parent_app.api:
            messagebox.showinfo('Error:', 'Not connected to API')     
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

        try: 
            bal_min = self.minimum_balance
            bal_max = self.maximum_balance
        except (InvalidOperation, ValueError):
                raise ValueError('bal_min and bal_max invalid.')

        market_wait_time = self.market_wait_time
        edge_minimum = self.edge_minimum
        interval = self.machine_interval
        time_in_force = self.time_in_force

        return ticker, multiplier, api, bal_min, bal_max, market_wait_time, edge_minimum, interval, tp, sl, time_in_force

    def execution_loop(self, interval, series_ticker, 
                       multiplier, api, constant_bankroll, maximum_balance,
                       market_wait_time,edge_minimum,take_profit_percentage, stop_loss_percentage,time_in_force):
        intent = INTEND_BUY

        self.ui.write_to_machine(f"Began execution with {multiplier:.2f} kelly wager multiplier, {series_ticker} TICKER.")

        close_time = None

        while not self.loop_thread.wait(interval):
            if Decimal(self.parent_app.balance) <= maximum_balance:
                raise Exception("Minimum balance exceeded.")

            self.ui.write_to_machine(f'Intent: {intent}')

            if intent == INTEND_BUY:
                try:
                    data = self.kalshi_socket.market_tickers[self.series_ticker]
                    market_ticker = self.current_market_ticker

                    self.verify_market_positions(api,market_ticker,intent)
                    close_time = self.current_close_time

                    current_time = datetime.now(timezone.utc)
                    if close_time is not None:
                        minutes_remaining = max(0, (close_time - current_time).total_seconds() / 60)
                        self.check_wait_time(minutes_remaining, market_wait_time) 

                    if self.extension_a == True:
                        balance = constant_bankroll
                    else:
                        balance = float(self.parent_app.balance)
   
                    up_estimate, down_estimate = self.current_up_estimate, self.current_down_estimate
                    self.ui.write_to_machine(f'UP estimate: {(up_estimate*100):.2f}%; DOWN estimate {(down_estimate*100):.2f}%')

                    yes_ask = Decimal(str(data["yes_ask_dollars"]))
                    no_ask = 1 - Decimal(str(data["yes_bid_dollars"]))

                    #up_edge, down_edge = self.get_edges(up_estimate, down_estimate, yes_ask, no_ask)
                    up_edge = self.current_yes_edge
                    down_edge = self.current_no_edge
                    self.ui.write_to_machine(f'UP edge: {(up_edge):.2f}; DOWN edge {(down_edge):.2f}')

                    up_wager, down_wager = self.get_wagers_in_dollars(yes_ask,no_ask,up_estimate,down_estimate,balance,multiplier,minutes_remaining)

                    self.ui.write_to_machine(f'UP price: ${(yes_ask):.2f}; DOWN price ${(no_ask):.2f}')

                    wager, limit, side, estimate, edge = self.select_preferred_side(up_wager,down_wager,yes_ask,no_ask, up_estimate, down_estimate)
                    count, limit = self.get_contract_count(wager, limit)
                    limit = limit.quantize(Decimal("0.01"))

                    if limit < 0.01 or limit > 0.98:
                       # self.ui.write_to_machin
                        continue

                    self.check_edge(count,limit,estimate,edge_minimum)
                    #self.extension_b_func(minutes_remaining,limit)
                    self.extension_d_func(limit)
                    self.verify_index_balance(api, market_ticker, count * limit)
                    fill_count = self.attempt_order(api, side, limit, market_ticker, count, intent, False, time_in_force)
                    self.review_attempt(fill_count, side, limit, market_ticker, time_in_force, count, edge)
                    continue
                except MonitorStateError as exc:
                    intent = INTEND_SELL
                    self.ui.write_to_machine(f'{exc} Restarting on {intent}.')
                    continue
                except Exception as exc:
                    self.ui.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.ui.write_to_machine(f'{e} Restarting.')
                    continue
            else:
                try:
                    side, market_ticker = self.load_program_order_history()
                    data = self.kalshi_socket.market_tickers[self.series_ticker]
                    #market_ticker = data["market_ticker"]
                    market_ticker = self.current_market_ticker
                    self.verify_market_positions(api,market_ticker,intent)
                    market_data = self.parent_app.api.market(market_ticker)
                    close_time = datetime.fromisoformat(
                        market_data["close_time"].replace("Z", "+00:00")
                    )
                    current_time = datetime.now(timezone.utc)
                    minutes_remaining = max(0, (close_time - current_time).total_seconds() / 60)
                    up_estimate, down_estimate = self.current_up_estimate, self.current_down_estimate
                    yes_bid = Decimal(str(data["yes_bid_dollars"]))
                    no_bid = 1 - Decimal(str(data["yes_ask_dollars"]))
                    self.ui.write_to_machine(f'UP price: ${(yes_bid):.2f}; DOWN price ${(no_bid):.2f}')
                    count = Decimal(str(self.last_order_count))
                    self.ui.force_sell_button.configure(state='normal')
                    estimate = up_estimate if side == SIDE_UP else down_estimate
                    bid = yes_bid if side == SIDE_UP else no_bid
                    if self.extension_e == True:
                        self.extension_e_func(bid)
                    else:
                        self.review_bid(take_profit_percentage, stop_loss_percentage, bid)
                    fill_count = self.attempt_order(api, side, bid, market_ticker, count, intent, True, IMMEDIATE_OR_CANCEL)
                    self.review_sell(fill_count, count)
                    self.ui.write_to_machine(f'restarting on {intent}.')
                    intent = INTEND_BUY
                    self.ui.force_sell_button.configure(state='disabled')
                    #self.ui.clear_program_order_display()
                    continue
                except MonitorStateError:
                    intent = INTEND_BUY
                    self.ui.write_to_machine(f'Restarting on {intent}.')
                    self.ui.force_sell_button.configure(state='disabled')
                    self.ui.clear_program_order_display()
                    continue
                except Exception as exc:
                    self.ui.write_to_machine(f'{exc} Restarting.')
                    continue
                except ValueError as e:
                    self.ui.write_to_machine(f'{e} Restarting.')
                    continue
        return
    
    def review_sell(self, fill_count, qty):
        if not (fill_count > 0.0):
            raise ValueError(f'Failed to sell, restarting loop.')
        else:
            new_count = qty - fill_count
            self.ui.write_to_machine(f'Sold {fill_count} contracts. {new_count} left.')
            self.save_program_order_history(self.last_order_side, self.last_order_price, new_count, self.last_order_market_ticker, self.last_edge)

            if (new_count <= 0.0):
                raise MonitorStateError("All contracts sold or unavailable.")
            else:
                raise ValueError("Unsettled contracts still available in position.")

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
                    if self.extension_f == False:
                        raise Exception("Order already exists.")
            else:
                if market_exposure > 0.0:
                    return
                else:
                    raise MonitorStateError("Invalid.")
                
    def get_win_estimates(self, estimation_method, series_ticker,minutes_to_close):
        if self.current_strike is not None:
            strike = self.current_strike
        else:
            raise ValueError("Strike unavailable.")

        data = self.coinbase_socket.market_tickers[series_ticker]
        current_price = Decimal(str(data['price']))

        if (estimation_method == LOGONORMAL):
            estimator = self.win_estimator
            up_log = estimator.prob_above_lognormal(minutes_to_close,strike,current_price)
            up_win_estimate = up_log
        elif (estimation_method == EMPIRICAL):
            estimator = self.win_estimator
            up_emp =  estimator.prob_above_empirical(minutes_to_close,strike,current_price)
            up_win_estimate = up_emp
        elif (estimation_method == ABLITERATION_T):
            estimator = self.win_estimator
            up_t = estimator.prob_above_t_mc(strike,current_price,minutes_to_close)
            up_win_estimate = up_t
        elif (estimation_method == MIX):
            estimator = self.win_estimator
            estimator2 = self.win_yas_estimator
            #CrapVagina(series_ticker)
            up_log = estimator.prob_above_lognormal(minutes_to_close,strike,current_price)
            up_emp =  estimator.prob_above_empirical(minutes_to_close,strike,current_price)
            up_t = estimator.prob_above_t_mc(strike,current_price,minutes_to_close)
            up_wha = estimator2.prob_above_settlement(
                strike=self.current_strike,
                close_time=self.current_close_time.timestamp(),
                benchmark=self.kalshi_socket.crypto_benchmarks[series_ticker],
            )
            up_vag = self.vagina_estimator.get_probability(series_ticker, current_price, strike, minutes_to_close)
            print(up_vag)
            up_vag = float(up_vag)
            up_meow = estimator.prob_above_t_mc_v2(strike,current_price,minutes_to_close)
            jump = estimator.prob_above_jump_diffusion(minutes_to_close, strike, current_price)
            up_meow = float(up_meow)
            up_vag = float(up_vag)
            up_mix = 0.1428 * (up_log) + 0.1428 * (up_emp) + 0.1428 * (up_t) + 0.1428 * (up_wha) + 0.1428 * (up_meow) + 0.1428 * (up_vag) + 0.1428 * (jump)
            
            
            data = self.kalshi_socket.market_tickers[self.series_ticker]
            #market_ticker = data["market_ticker"]
            market_ticker = self.current_market_ticker

            
            if up_log:
                self.briar_recorder.append_to_list(up_log, market_ticker, LOGONORMAL)
            if up_emp:
                self.briar_recorder_2.append_to_list(up_emp, market_ticker, EMPIRICAL)
            if up_t:
                self.briar_recorder_3.append_to_list(up_t, market_ticker, ABLITERATION_T)
            if up_wha:
                self.briar_recorder_4.append_to_list(up_wha, market_ticker, WHATEVERTHISIS)
            if up_mix:
                self.briar_recorder_5.append_to_list(up_mix, market_ticker, MIX)
            if up_vag:
                self.briar_recorder_6.append_to_list(up_vag, market_ticker, "VAGINA")
            if up_meow:
                self.briar_recorder_7.append_to_list(up_meow, market_ticker, "ALBTV2")
            if jump:
                self.briar_recorder_8.append_to_list(jump, market_ticker, "JUMP")

            up_win_estimate = up_mix
        else:
            estimator = self.win_yas_estimator
            up_win_estimate = estimator.prob_above_settlement(
                strike=self.current_strike,
                close_time=self.current_close_time.timestamp(),
                benchmark=self.kalshi_socket.crypto_benchmarks[series_ticker],
            )

        down_win_estimate = 1 - up_win_estimate
        return up_win_estimate, down_win_estimate

    def get_kelly_fractions(self, up_price, down_price, up_estimate, down_estimate):
        kelly_calculator = KellyCalculator()
        kelly_up_frac = kelly_calculator.get_kelly_fraction(up_estimate, up_price, self.current_estimated_fees+ self.current_spread)
        kelly_down_frac = kelly_calculator.get_kelly_fraction(down_estimate, down_price, self.current_estimated_fees+ self.current_spread)
        return kelly_up_frac, kelly_down_frac
        
    def get_wagers_in_dollars(self, up_price, down_price, up_estimate, down_estimate, balance, multiplier,minutes_remaining):
        kelly_calculator = KellyCalculator()
        
        if minutes_remaining <= 5 and self.extension_g == True:
            bankroll = balance / float(4)
        else: 
            bankroll = balance
        kelly_up_wager = kelly_calculator.calculate(up_estimate, up_price, bankroll, multiplier, self.current_estimated_fees)
        kelly_down_wager = kelly_calculator.calculate(down_estimate, down_price, bankroll, multiplier, self.current_estimated_fees)

        self.ui.write_to_machine(f'UP wager: ${kelly_up_wager:.2f}; DOWN wager: ${kelly_down_wager:.2f}')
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

        self.ui.write_to_machine(f"Edge {edge:.2f} >= edge_minimum {edge_minimum:.2f}")

    def get_edges(self, up_estimate, down_estimate, yes_ask, no_ask):
        up_edge = Decimal(up_estimate) - (Decimal(yes_ask) + Decimal(self.current_estimated_fees + self.current_spread))
        down_edge = Decimal(down_estimate) - (Decimal(no_ask) + Decimal(self.current_estimated_fees + self.current_spread))

        return up_edge, down_edge

    def select_preferred_side(self, kelly_up_wager, kelly_down_wager, up_price, down_price, up_estimate, down_estimate):
        if self.extension_b == True:
            if (Decimal(up_estimate) > Decimal(down_estimate)):
                up_edge = Decimal(up_estimate) - up_price
                if self.current_kalshi_obi < 0.1 and self.extension_h == True:
                    raise ValueError("Unaligned OBI")
                if up_price:
                    self.ui.write_to_machine(f'Wager: ${kelly_up_wager:.2f}; Limit: ${(up_price):.2f}; Side: {SIDE_UP}')
                return Decimal(self.minimum_balance), up_price, SIDE_UP, up_estimate, up_edge
            else:
                down_edge = Decimal(down_estimate) - down_price
                if self.current_kalshi_obi > -0.1 and self.extension_h == True:
                    raise ValueError("Unaligned OBI")
                if down_price:
                    self.ui.write_to_machine(f'Wager: ${kelly_down_wager:.2f}; Limit: ${(down_price):.2f}; Side: {SIDE_DOWN}')
                return Decimal(self.minimum_balance), down_price, SIDE_DOWN, down_estimate, down_edge
        else:
            up_edge = Decimal(up_estimate) - up_price
            down_edge = Decimal(down_estimate) - down_price

            if (up_edge >= down_edge) and (up_edge > 0):
                if (Decimal(up_estimate) > Decimal(down_estimate)):
                    if self.current_kalshi_obi < 0.1 and self.extension_h == True:
                        raise ValueError("Unaligned OBI")
                else:
                    if (Decimal(down_estimate) > Decimal(up_estimate)):
                        if self.current_kalshi_obi > -0.1 and self.extension_h == True:
                            raise ValueError("Unaligned OBI")
                if up_price:
                    self.ui.write_to_machine(f'Wager: ${kelly_up_wager:.2f}; Limit: ${(up_price):.2f}; Side: {SIDE_UP}')
                return kelly_up_wager, up_price, SIDE_UP, up_estimate, up_edge
            elif (down_edge > up_edge) and (down_edge > 0):
                if (Decimal(up_estimate) > Decimal(down_estimate)):
                    if self.current_kalshi_obi < 0 and self.extension_h == True:
                        raise ValueError("Unaligned OBI")
                else:
                    if (Decimal(down_estimate) > Decimal(up_estimate)):
                        if self.current_kalshi_obi > 0 and self.extension_h == True:
                            raise ValueError("Unaligned OBI")
                if down_price:
                    self.ui.write_to_machine(f'Wager: ${kelly_down_wager:.2f}; Limit: ${(down_price):.2f}; Side: {SIDE_DOWN}')
                return kelly_down_wager, down_price, SIDE_DOWN, down_estimate, down_edge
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
        limit = quantized_limit
        count = Decimal(wager / limit)

        if count <= 0.01:
            raise ValueError("Contract count < 0.01.")

        self.ui.write_to_machine(f'Count: {count:.2f}; Adjusted limit: ${limit}')

        return count, limit

    def extension_d_func(self, selected_limit):
        if self.extension_d == False:
            return

        if (Decimal(selected_limit) < Decimal(0.50)):
            raise ValueError(f'Limit < $0.50.')

    def extension_b_func(self, minutes_remaining, selected_limit):
        if self.extension_b == False:
            return
        if minutes_remaining <= 5:
            min = Decimal(0.40)
            if (Decimal(selected_limit) < min):
                raise ValueError(f'Limit < ${min:.2f} under 5 minutes.')
    
    def verify_index_balance(self, api, market_ticker, estimated_total):
        self.ui.write_to_machine("Checking for sufficient funds in index...")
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
            self.ui.write_to_machine("Initiating transfer...")
            api.transfer_between_indexes(source, index, shortfall, transfer_id)
            self.ui.write_to_machine("Transferred.")
            self.ui.write_to_machine("Sufficient funds held. Proceeding...")
            self.ui.write_to_machine("Balance verified.")
        else:
            self.ui.write_to_machine("Sufficient funds held. Proceeding...")
            self.ui.write_to_machine("Balance verified.")
        return

    def estimate_fees_per_single_contract(self, up_price):
        fees = float(0.07) * float(up_price) * (float(1) - float(up_price))
        fees = Decimal(str(fees)).quantize(
                    Decimal('0.01'), rounding=ROUND_UP
                )

        return fees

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
            side = "down" if selected_side == "up" else "up"
            limit = Decimal("1") - limit
            if self.last_order_market_ticker != market_ticker:
                raise Exception("Invalid order.")

        order_result = api.make_order(market_ticker, side, count, limit, client_order_id, time_in_force, reduce)

        fill_count = Decimal(str(order_result['fill_count']))
        if str(time_in_force) != str(GOOD_TILL_CANCELED) and fill_count > 0:
            self.ui.write_to_machine(f'Fill count: {fill_count}')
        return fill_count

    def review_attempt(self, fill_count, selected_side, selected_limit, market_ticker, time_in_force, count, edge):
        if str(time_in_force) == str(GOOD_TILL_CANCELED):
            self.save_program_order_history(selected_side, selected_limit, count.quantize(Decimal("0.01")), market_ticker, edge)
            self.load_program_order_history()
            return
        else:
            if not (fill_count > 0.0):
                raise Exception('Failed to buy.')

            self.save_program_order_history(selected_side, selected_limit, fill_count, market_ticker, edge)
            raise MonitorStateError('Order successful.')

    def extension_e_func(self, bid):
        original_price = Decimal(str(self.last_order_price))

        percent_change = ((bid/original_price) - 1)
        last_percent_change = self.last_percent_change

        if percent_change > 0:
            if (percent_change > last_percent_change):
                self.last_percent_change = percent_change

            tp = self.last_percent_change
            sl = self.last_percent_change * Decimal(2/3)

            target = original_price * Decimal(1 + tp) + Decimal(0.01)
            stop = original_price * Decimal(1 + sl)

        print(target)
        print(stop)
        print(bid)

        self.ui.write_to_machine(f'Current price: ${bid:.2f}; {percent_change * 100:.2f}%;')

        if percent_change < 0:
            self.ui.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
            self.ui.last_order_price_change.config(foreground="red")
        else:
            self.ui.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
            self.ui.last_order_price_change.config(foreground="green")

        if stop < bid <= target:
            raise Exception(f'Holding.')

    def review_bid(self, tp, sl, bid):
        original_price = Decimal(str(self.last_order_price))
        target = original_price * (1 + tp)
        stop = original_price * (1 - sl)
        percent_change = ((bid/original_price) - 1)
        self.ui.write_to_machine(f'Current price: ${bid:.2f}; {percent_change * 100:.2f}%;')
        if percent_change < 0:
            self.ui.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
            self.ui.last_order_price_change.config(foreground="red")
        else:
            self.ui.last_order_price_change.config(text=f'${bid:.2f} ({percent_change * 100:.2f}%)')
            self.ui.last_order_price_change.config(foreground="green")
        if stop < bid < target:
            raise Exception(f'Holding.')

    def save_program_order_history(self, side, price, count, market, edge):
        last_order = {
            "side": str(side),
            "price": str(price),
            "count": str(count),
            "market": str(market),
            "edge": str(edge),
        }

        self.last_percent_change = -1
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
            self.last_edge = last_order_file.get("edge","")

            self.ui.last_order_side_label.config(text=f"Side: {last_order_file.get("side", "")}")
            self.ui.last_order_price_label.config(text=f"Contract price: ${last_order_file.get("price", "")}")
            self.ui.last_order_count_label.config(text=f"Count: {last_order_file.get("count", "")} (Total: ${(Decimal(self.last_order_count) * Decimal(self.last_order_price)):.2f})")
            return self.last_order_side, self.last_order_market_ticker
        except (OSError, ValueError) as exc:
            return None,None

    def force_attempt_sell_all(self):
        self.ui.force_sell_button.configure(state='disabled')
        try:
            api = self.parent_app.api
            self.ui.write_to_machine(f'Attempting to force sell.')
            side, market_ticker = self.load_program_order_history()
            self.ui.write_to_machine(f'Market ticker: {market_ticker}')
            self.verify_market_positions(api, market_ticker,INTEND_SELL)
            data = self.kalshi_socket.market_tickers[self.series_ticker]

            count = Decimal(str(self.last_order_count))
            yes_bid = Decimal(str(data["yes_bid_dollars"]))
            no_bid = 1 - Decimal(str(data["yes_ask_dollars"]))
            bid = yes_bid if side == SIDE_UP else no_bid
            bid = bid.quantize(Decimal("0.01"))
            if bid < 0.01 or bid > 0.98:
                return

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
            self.ui.write_to_machine(str(exc))
            self.ui.force_sell_button.configure(state='disabled')
            return

    def check_wait_time(self, minutes_remaining, wait_time):
        self.ui.write_to_machine(f'Minutes left: {minutes_remaining:.2f}')

        if (15 - wait_time < minutes_remaining):
            raise Exception("Waiting...")

class MonitorStateError(Exception):
    """Raised when state 2 call results in an error indicating wrong state choice."""
    pass

class ChangeMarketError(Exception):
    pass