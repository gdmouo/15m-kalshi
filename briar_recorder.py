import json
from decimal import Decimal
from config import (BRIAR_FILE)

class BriarRecorder:
    def __init__(self, parent_app):
        self.parent_app = parent_app
        self.prediction_entries = []
        self.current_market = ""
        self.file = BRIAR_FILE

    def append_to_list(self, prediction, market_ticker, estimation_method):
        if self.current_market != "" and market_ticker != self.current_market:
            if self.calculate_result(estimation_method):
                self.current_market = market_ticker
        else:
            self.current_market = market_ticker
            self.prediction_entries.append(prediction)
            print(market_ticker)
            print(prediction)

    def calculate_result(self, estimation_method):
        if not self.parent_app.api:
            return False
        
        result = self.parent_app.api.market(self.current_market).get("result")
        if result == 'yes' or result == 'no':
            print(result)
            value = 1 if result == 'yes' else 0
        else:
            return False
            
        value = Decimal(value)
        total = sum((Decimal(prediction) - value)**2 for prediction in self.prediction_entries)
        entry = Decimal(total)/Decimal(len(self.prediction_entries))
        print(entry)
        self.prediction_entries.clear()
        self.save_result(entry, self.current_market, estimation_method)
        return True

    def save_result(self, value, market_ticker, estimation_method):
        result = {
            "estimation_method": str(estimation_method),
            "briar_value": str(value),
            "market": str(market_ticker)
        }

        if self.file.exists() and self.file.stat().st_size > 0:
            with open(self.file, "r", encoding="utf-8") as file:
                data = json.load(file)
        else:
            data = []  # Start with an empty list if missing or empty

        data.append(result)

        with open(self.file, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)