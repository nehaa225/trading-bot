import logging
from typing import Optional, Dict, Any
from bot.client import BinanceClient, BinanceAPIError, BinanceNetworkError
from bot.validators import OrderValidator, ValidationError

logger = logging.getLogger("trading_bot")

class OrderManager:
    """
    Coordinates order validation and submission using the BinanceClient.
    """
    def __init__(self, client: BinanceClient):
        self.client = client
        self.validator: Optional[OrderValidator] = None

    def initialize_validator(self):
        """Fetches exchange information and initializes the validator."""
        if self.validator is None:
            logger.info("Fetching exchange info from Binance Futures Testnet...")
            try:
                exchange_info = self.client.get_exchange_info()
                self.validator = OrderValidator(exchange_info)
            except Exception as e:
                logger.error("Failed to load exchange information: %s. Using basic validations.", e)
                self.validator = OrderValidator(None)

    def place_order(self, symbol: str, side: str, order_type: str, quantity: float,
                    price: Optional[float] = None, stop_price: Optional[float] = None) -> Dict[str, Any]:
        """
        Validates, logs, and executes an order. Returns a structured result summary.
        """
        # Ensure validator is initialized
        self.initialize_validator()

        try:
            # 1. Perform validation and get cleaned/adjusted parameters
            logger.info(
                "Validating order: %s %s quantity=%s price=%s stop_price=%s for %s",
                side.upper(), order_type.upper(), quantity, price, stop_price, symbol.upper()
            )
            validated = self.validator.validate_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price
            )
            
            logger.info(
                "Validation success. Adjusted parameters: Qty=%s, Price=%s, StopPrice=%s",
                validated["quantity"], validated["price"], validated["stop_price"]
            )
            
            # 2. Execute order via client
            response = self.client.place_order(
                symbol=validated["symbol"],
                side=validated["side"],
                order_type=validated["type"],
                quantity=validated["quantity"],
                price=validated["price"],
                stop_price=validated["stop_price"]
            )
            
            # 3. Formulate success summary
            executed_qty = response.get("executedQty", "0.0")
            avg_price = response.get("avgPrice", "0.0")
            if float(avg_price) == 0.0 and response.get("price") is not None:
                # Fallback to order price if avgPrice is not returned (often 0.0 for unfilled limit orders)
                avg_price = response.get("price")
                
            summary = {
                "success": True,
                "order_id": response.get("orderId"),
                "client_order_id": response.get("clientOrderId"),
                "symbol": response.get("symbol"),
                "side": response.get("side"),
                "type": response.get("type"),
                "status": response.get("status"),
                "quantity": response.get("origQty"),
                "executed_quantity": executed_qty,
                "average_price": avg_price,
                "time_in_force": response.get("timeInForce"),
                "raw_response": response
            }
            
            logger.info(
                "Order placed successfully! ID: %s, Status: %s, Executed Qty: %s, Avg Price: %s",
                summary["order_id"], summary["status"], summary["executed_quantity"], summary["average_price"]
            )
            return summary

        except ValidationError as ve:
            logger.error("Order Validation Failed: %s", ve)
            return {
                "success": False,
                "error_type": "ValidationError",
                "message": str(ve)
            }
        except BinanceAPIError as bae:
            logger.error("Binance API Refused Order: Code=%d, Message=%s", bae.code, bae.message)
            return {
                "success": False,
                "error_type": "BinanceAPIError",
                "code": bae.code,
                "message": bae.message
            }
        except BinanceNetworkError as bne:
            logger.error("Network Error Placing Order: %s", bne)
            return {
                "success": False,
                "error_type": "BinanceNetworkError",
                "message": str(bne)
            }
        except Exception as e:
            logger.exception("Unexpected error placing order: %s", e)
            return {
                "success": False,
                "error_type": "UnexpectedError",
                "message": str(e)
            }
