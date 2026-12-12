from decimal import Decimal

def safe_listing_price(opportunity,settings):
    if opportunity.margin < settings.min_margin:
        raise ValueError('Margin below threshold')
    return opportunity.ask_rub

def simulated_sale_price(opportunity):
    # Демонстрация полного цикла, не прогноз фактической продажи.
    return opportunity.ask_rub
