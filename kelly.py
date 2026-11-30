import math

class KellyCalculator:
    def calculate(self, estimate, price_cents, fee_cents, balance, multiplier):
        e = float(estimate)
        f = float(fee_cents)

        if not 0 <= e <= 1:
            raise ValueError('Win probability percentage must be between 0 and 100%.')
        if price_cents is None or not 0 < price_cents < 100:
            raise ValueError('No executable ask quote is available.')
        if f < 0 or not math.isfinite(f):
            raise ValueError('Fee must be a nonnegative finite number.')
        if balance < 0:
            raise ValueError('Bankroll cannot be negative.')

        effective_cost = (price_cents + f) / 100
        if effective_cost >= 1:
            print('zz')
            raise ValueError('Cost including estimated fees must be below $1.')
        full_kelly = max(0, (e - effective_cost) / (1 - effective_cost))
        wager = balance * full_kelly * multiplier
        return wager