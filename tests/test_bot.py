import unittest
from unittest.mock import Mock, patch
from bot.client import BinanceClient, BinanceAPIError, BinanceNetworkError
from bot.validators import OrderValidator, ValidationError
from bot.orders import OrderManager

class TestOrderValidator(unittest.TestCase):
    def setUp(self):
        # Sample exchange info with 1 valid symbol: BTCUSDT
        self.mock_exchange_info = {
            "timezone": "UTC",
            "serverTime": 1622500000000,
            "symbols": [
                {
                    "symbol": "BTCUSDT",
                    "status": "TRADING",
                    "pricePrecision": 2,
                    "quantityPrecision": 3,
                    "filters": [
                        {
                            "filterType": "PRICE_FILTER",
                            "minPrice": "1000.00",
                            "maxPrice": "100000.00",
                            "tickSize": "0.01"
                        },
                        {
                            "filterType": "LOT_SIZE",
                            "minQty": "0.001",
                            "maxQty": "100.000",
                            "stepSize": "0.001"
                        },
                        {
                            "filterType": "MIN_NOTIONAL",
                            "notional": "5.0"
                        }
                    ]
                },
                {
                    "symbol": "ETHUSDT",
                    "status": "BREAK",  # Not trading
                    "pricePrecision": 2,
                    "quantityPrecision": 3,
                    "filters": []
                }
            ]
        }
        self.validator = OrderValidator(self.mock_exchange_info)

    def test_validate_symbol(self):
        # Valid active symbol
        rules = self.validator.validate_symbol("BTCUSDT")
        self.assertEqual(rules["pricePrecision"], 2)
        
        # Lowercase symbol should work
        rules_lc = self.validator.validate_symbol("btcusdt")
        self.assertEqual(rules_lc["pricePrecision"], 2)

        # Non-existent symbol
        with self.assertRaises(ValidationError):
            self.validator.validate_symbol("INVALID")

        # Non-trading symbol
        with self.assertRaises(ValidationError):
            self.validator.validate_symbol("ETHUSDT")

    def test_validate_order_side_and_type(self):
        # Invalid side
        with self.assertRaises(ValidationError):
            self.validator.validate_order("BTCUSDT", "HOLD", "MARKET", 0.01)

        # Invalid type
        with self.assertRaises(ValidationError):
            self.validator.validate_order("BTCUSDT", "BUY", "OCO", 0.01)

    def test_validate_order_quantity(self):
        # Valid quantity
        validated = self.validator.validate_order("BTCUSDT", "BUY", "MARKET", 0.01)
        self.assertEqual(validated["quantity"], 0.01)

        # Quantity too small
        with self.assertRaises(ValidationError):
            self.validator.validate_order("BTCUSDT", "BUY", "MARKET", 0.0005)

        # Quantity step size violation
        with self.assertRaises(ValidationError) as ctx:
            self.validator.validate_order("BTCUSDT", "BUY", "MARKET", 0.0015)
        self.assertIn("does not align with stepSize", str(ctx.exception))

    def test_validate_order_price(self):
        # Price missing for limit order
        with self.assertRaises(ValidationError):
            self.validator.validate_order("BTCUSDT", "BUY", "LIMIT", 0.01, price=None)

        # Price tick size violation
        with self.assertRaises(ValidationError) as ctx:
            self.validator.validate_order("BTCUSDT", "BUY", "LIMIT", 0.01, price=50000.005)
        self.assertIn("does not align with tickSize", str(ctx.exception))

        # Valid price
        validated = self.validator.validate_order("BTCUSDT", "BUY", "LIMIT", 0.01, price=50000.05)
        self.assertEqual(validated["price"], 50000.05)

    def test_validate_min_notional(self):
        # Qty * Price = 0.001 * 4000 = 4.0 USDT (below min notional 5.0)
        with self.assertRaises(ValidationError) as ctx:
            self.validator.validate_order("BTCUSDT", "BUY", "LIMIT", 0.001, price=4000.00)
        self.assertIn("below the minimum required", str(ctx.exception))

        # Qty * Price = 0.002 * 4000 = 8.0 USDT (above min notional 5.0)
        validated = self.validator.validate_order("BTCUSDT", "BUY", "LIMIT", 0.002, price=4000.00)
        self.assertEqual(validated["price"], 4000.00)


class TestBinanceClient(unittest.TestCase):
    @patch("requests.get")
    def setUp(self, mock_get):
        # Mock the server time sync call in __init__
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"serverTime": 1622500000000}
        mock_get.return_value = mock_response

        self.client = BinanceClient(api_key="mock_key", api_secret="mock_secret")

    def test_signature_generation(self):
        params = {"symbol": "BTCUSDT", "side": "BUY", "timestamp": 1622500000000}
        # Expected query string alphabetical sort:
        # side=BUY&symbol=BTCUSDT&timestamp=1622500000000
        # HMAC SHA256 of above using "mock_secret":
        # 16b063519184df24a357ebf0ad775df54b7cbfbe041c2a0bfcfccb67362a98f1 (or similar hex digest)
        signed_qs = self.client._sign_query(params)
        self.assertIn("signature=", signed_qs)
        self.assertTrue(signed_qs.startswith("side=BUY&symbol=BTCUSDT&timestamp=1622500000000"))

    @patch("requests.post")
    def test_place_order_api_error(self, mock_post):
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = '{"code": -2019, "msg": "Margin is insufficient."}'
        mock_response.json.return_value = {"code": -2019, "msg": "Margin is insufficient."}
        mock_post.return_value = mock_response

        with self.assertRaises(BinanceAPIError) as ctx:
            self.client.place_order(symbol="BTCUSDT", side="BUY", order_type="MARKET", quantity=0.1)
        
        self.assertEqual(ctx.exception.code, -2019)
        self.assertEqual(ctx.exception.message, "Margin is insufficient.")


class TestOrderManager(unittest.TestCase):
    def setUp(self):
        self.mock_client = Mock(spec=BinanceClient)
        self.mock_client.get_exchange_info.return_value = {
            "symbols": [
                {
                    "symbol": "BTCUSDT",
                    "status": "TRADING",
                    "pricePrecision": 2,
                    "quantityPrecision": 3,
                    "filters": [
                        {"filterType": "PRICE_FILTER", "minPrice": "1000", "maxPrice": "100000", "tickSize": "0.01"},
                        {"filterType": "LOT_SIZE", "minQty": "0.001", "maxQty": "10", "stepSize": "0.001"},
                        {"filterType": "MIN_NOTIONAL", "notional": "5.0"}
                    ]
                }
            ]
        }
        self.manager = OrderManager(self.mock_client)

    def test_place_order_success(self):
        self.mock_client.place_order.return_value = {
            "orderId": 123456,
            "clientOrderId": "test_client_id",
            "symbol": "BTCUSDT",
            "side": "BUY",
            "type": "LIMIT",
            "status": "NEW",
            "origQty": "0.01",
            "executedQty": "0.0",
            "avgPrice": "0.0",
            "price": "50000.00",
            "timeInForce": "GTC"
        }

        result = self.manager.place_order(
            symbol="BTCUSDT",
            side="BUY",
            order_type="LIMIT",
            quantity=0.01,
            price=50000.00
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["order_id"], 123456)
        self.assertEqual(result["average_price"], "50000.00")
        self.mock_client.place_order.assert_called_once()

    def test_place_order_validation_failure(self):
        # Quantity too small, should fail validation before calling client
        result = self.manager.place_order(
            symbol="BTCUSDT",
            side="BUY",
            order_type="MARKET",
            quantity=0.0001
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["error_type"], "ValidationError")
        self.mock_client.place_order.assert_not_called()

if __name__ == "__main__":
    unittest.main()
