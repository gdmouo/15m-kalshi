class KellyCalculator:
    def calculate(self, estimate, price_cents, min_balance, multiplier):
        e = float(estimate)
        balance = float(min_balance)

        if not 0 <= e <= 1:
            raise ValueError('Win probability percentage must be between 0 and 100%.')
        if price_cents is None or not 0 < price_cents < 100:
            raise ValueError('No executable ask quote is available.')
        if balance < 0:
            raise ValueError('Bankroll cannot be negative.')

        effective_cost = float(price_cents)
        if effective_cost >= 1:
            raise ValueError('Cost including estimated fees must be below $1.')
        if effective_cost <= 0:
            raise ValueError('Cost must be positive.')
        full_kelly = max(0, (e - effective_cost) / (1 - effective_cost))
        wager = balance * full_kelly * multiplier
        return wager