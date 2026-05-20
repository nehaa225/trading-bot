import decimal
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("trading_bot")

class ValidationError(Exception):
    """Exception raised for parameter validation errors."""
    pass

class OrderValidator:
    """
    Validates user trade inputs against local schemas and Binance Exchange rules.
    """
    def __init__(self, exchange_info: Optional[Dict[str, Any]] = None):
        self.symbols_rules: Dict[str, Dict[str, Any]] = {}
        if exchange_info:
            self._load_exchange_info(exchange_info)

    def _load_exchange_info(self, exchange_info: Dict[str, Any]):
        """Parses Binance exchange information and stores symbol rules."""
        symbols = exchange_info.get("symbols", [])
        for s in symbols:
            symbol_name = s.get("symbol")
            if not symbol_name:
                continue

            filters = s.get("filters", [])
            price_filter = {}
            lot_size = {}
            min_notional = {}

            for f in filters:
                filter_type = f.get("filterType")
                if filter_type == "PRICE_FILTER":
                    price_filter = {
                        "minPrice": float(f.get("minPrice", 0)),
                        "maxPrice": float(f.get("maxPrice", 0)),
                        "tickSize": float(f.get("tickSize", 0)),
                    }
                elif filter_type == "LOT_SIZE":
                    lot_size = {
                        "minQty": float(f.get("minQty", 0)),
                        "maxQty": float(f.get("maxQty", 0)),
                        "stepSize": float(f.get("stepSize", 0)),
                    }
                elif filter_type == "MIN_NOTIONAL":
                    min_notional = {
                        "notional": float(f.get("notional", 0))
                    }

            self.symbols_rules[symbol_name.upper()] = {
                "status": s.get("status"),
                "pricePrecision": int(s.get("pricePrecision", 8)),
                "quantityPrecision": int(s.get("quantityPrecision", 8)),
                "priceFilter": price_filter,
                "lotSize": lot_size,
                "minNotional": min_notional,
            }
        logger.debug("Loaded trading rules for %d symbols from exchangeInfo.", len(self.symbols_rules))

    def validate_symbol(self, symbol: str) -> Dict[str, Any]:
        """
        Validates if the symbol is traded on the exchange and returns its rules.
        """
        sym_upper = symbol.upper()
        if not self.symbols_rules:
            # If exchange rules failed to load, allow validation to proceed with warning
            logger.warning("Symbol rules are empty. Basic formatting checks will apply.")
            return {}
            
        if sym_upper not in self.symbols_rules:
            raise ValidationError(f"Symbol '{symbol}' is not a valid trading pair on Binance Futures Testnet.")
            
        rules = self.symbols_rules[sym_upper]
        if rules.get("status") != "TRADING":
            raise ValidationError(f"Symbol '{symbol}' is currently not trading (Status: {rules.get('status')}).")
            
        return rules

    @staticmethod
    def _is_valid_step(value: float, step: float, min_val: float) -> bool:
        """Helper using decimal arithmetic to check if value respects filter step sizes."""
        try:
            val_dec = decimal.Decimal(str(value))
            step_dec = decimal.Decimal(str(step))
            min_dec = decimal.Decimal(str(min_val))
            
            # (Value - MinValue) / Step must be an integer (no remainder)
            remainder = (val_dec - min_dec) % step_dec
            return remainder == 0 or abs(remainder - step_dec) < 1e-9 or remainder < 1e-9
        except Exception:
            return False

    def validate_order(self, symbol: str, side: str, order_type: str, quantity: float,
                       price: Optional[float] = None, stop_price: Optional[float] = None) -> Dict[str, Any]:
        """
        Validates order parameters against Exchange rules (lot sizes, tick sizes, min notional).
        Returns a dict of adjusted/formatted values to be submitted to the API.
        """
        # 1. Check side
        side_upper = side.upper()
        if side_upper not in ("BUY", "SELL"):
            raise ValidationError(f"Invalid side '{side}'. Must be BUY or SELL.")

        # 2. Check type
        type_upper = order_type.upper()
        allowed_types = ("MARKET", "LIMIT", "STOP_MARKET")
        if type_upper not in allowed_types:
            raise ValidationError(f"Invalid order type '{order_type}'. Supported: {', '.join(allowed_types)}")

        # 3. Check Symbol and Fetch Rules
        rules = self.validate_symbol(symbol)
        
        # If rules are empty (API fetch was skipped/failed), do basic validations
        if not rules:
            if quantity <= 0:
                raise ValidationError("Quantity must be greater than 0.")
            if type_upper == "LIMIT" and (price is None or price <= 0):
                raise ValidationError("Price must be greater than 0 for LIMIT orders.")
            if type_upper == "STOP_MARKET" and (stop_price is None or stop_price <= 0):
                raise ValidationError("Stop price must be greater than 0 for STOP_MARKET orders.")
                
            return {
                "symbol": symbol.upper(),
                "side": side_upper,
                "type": type_upper,
                "quantity": quantity,
                "price": price,
                "stop_price": stop_price,
            }

        # Validate Quantity against LOT_SIZE filter
        lot = rules.get("lotSize", {})
        qty_prec = rules.get("quantityPrecision", 8)
        
        if quantity <= 0:
            raise ValidationError(f"Quantity must be greater than 0. Provided: {quantity}")
            
        if lot:
            min_qty = lot.get("minQty", 0.0)
            max_qty = lot.get("maxQty", 0.0)
            step_size = lot.get("stepSize", 0.0)
            
            if quantity < min_qty:
                raise ValidationError(f"Quantity {quantity} is less than minimum required: {min_qty}")
            if quantity > max_qty:
                raise ValidationError(f"Quantity {quantity} exceeds maximum allowed: {max_qty}")
            if step_size > 0 and not self._is_valid_step(quantity, step_size, min_qty):
                # Suggest a valid rounded quantity
                suggested = round(quantity - (quantity - min_qty) % step_size, qty_prec)
                raise ValidationError(
                    f"Quantity {quantity} does not align with stepSize of {step_size}. "
                    f"Suggested valid quantity: {suggested}"
                )

        # Round quantity to correct precision
        adjusted_qty = round(quantity, qty_prec)

        # Validate Price / Stop Price
        price_filter = rules.get("priceFilter", {})
        price_prec = rules.get("pricePrecision", 8)
        
        adjusted_price = None
        adjusted_stop_price = None

        # Check Price for Limit orders
        if type_upper == "LIMIT":
            if price is None or price <= 0:
                raise ValidationError("Price is required and must be greater than 0 for LIMIT orders.")
                
            if price_filter:
                min_p = price_filter.get("minPrice", 0.0)
                max_p = price_filter.get("maxPrice", 0.0)
                tick = price_filter.get("tickSize", 0.0)
                
                if price < min_p:
                    raise ValidationError(f"Price {price} is below minimum price: {min_p}")
                if price > max_p:
                    raise ValidationError(f"Price {price} exceeds maximum price: {max_p}")
                if tick > 0 and not self._is_valid_step(price, tick, min_p):
                    suggested = round(price - (price - min_p) % tick, price_prec)
                    raise ValidationError(
                        f"Price {price} does not align with tickSize of {tick}. "
                        f"Suggested valid price: {suggested}"
                    )
            adjusted_price = round(price, price_prec)

            # Check Notional value (Qty * Price)
            notional = adjusted_qty * adjusted_price
            min_notional = rules.get("minNotional", {}).get("notional", 0.0)
            if min_notional > 0 and notional < min_notional:
                raise ValidationError(
                    f"Order notional ({notional:.4f} USDT) is below the minimum required ({min_notional} USDT). "
                    f"Increase quantity or price."
                )

        # Check Stop Price for Stop Market orders
        if type_upper == "STOP_MARKET":
            if stop_price is None or stop_price <= 0:
                raise ValidationError("Stop price is required and must be greater than 0 for STOP_MARKET orders.")
                
            if price_filter:
                min_p = price_filter.get("minPrice", 0.0)
                max_p = price_filter.get("maxPrice", 0.0)
                tick = price_filter.get("tickSize", 0.0)
                
                if stop_price < min_p:
                    raise ValidationError(f"Stop price {stop_price} is below minimum price: {min_p}")
                if stop_price > max_p:
                    raise ValidationError(f"Stop price {stop_price} exceeds maximum price: {max_p}")
                if tick > 0 and not self._is_valid_step(stop_price, tick, min_p):
                    suggested = round(stop_price - (stop_price - min_p) % tick, price_prec)
                    raise ValidationError(
                        f"Stop price {stop_price} does not align with tickSize of {tick}. "
                        f"Suggested valid stop price: {suggested}"
                    )
            adjusted_stop_price = round(stop_price, price_prec)

        return {
            "symbol": symbol.upper(),
            "side": side_upper,
            "type": type_upper,
            "quantity": adjusted_qty,
            "price": adjusted_price,
            "stop_price": adjusted_stop_price,
        }
