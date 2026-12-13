class KellyCalculator:
    def calculate(self, estimate, price_cents, min_balance, multiplier, est_fees):
        e = float(estimate)
        balance = float(min_balance)
        f = float(est_fees)

        if not 0 <= e <= 1:
            raise ValueError('Win probability percentage must be between 0 and 100%.')
        if price_cents is None or not 0 < price_cents < 1:
            raise ValueError('No executable ask quote is available.')
        if balance < 0:
            raise ValueError('Bankroll cannot be negative.')

        effective_cost = float(price_cents) + f
        if effective_cost >= 1:
            raise ValueError('Cost including estimated fees must be below $1.')
        if effective_cost <= 0:
            raise ValueError('Cost must be positive.')

        #b = 1 - effective_cost
        #q = 1 - e
        #f = max(0,e - (q/b))
        #print(f)
        #print(estimate)
        #wager = balance * f * multiplier

        full_kelly = max(0, (e - effective_cost) / (1 - effective_cost))
        wager = balance * full_kelly * multiplier
        return wager

    def get_kelly_fraction(self, estimate, price_cents, est_fees):
        e = float(estimate)
        f = float(est_fees)

        if not 0 <= e <= 1:
            return 0
            #raise ValueError('Win probability percentage must be between 0 and 100%.')
        if price_cents is None or not 0 < price_cents < 100:
            return 0

        effective_cost = float(price_cents) + f
        if effective_cost >= 1:
            return 0
        if effective_cost <= 0:
            return 0
        full_kelly = max(0, (e - effective_cost) / (1 - effective_cost))
        return full_kelly