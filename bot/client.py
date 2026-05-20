import time
import hmac
import hashlib
import urllib.parse
import requests
from bot.logging_config import setup_logging, add_keys_to_mask

logger = setup_logging()

class BinanceError(Exception):
    """Base exception for Binance bot."""
    pass

class BinanceNetworkError(BinanceError):
    """Network connection or timeout issue."""
    pass

class BinanceAPIError(BinanceError):
    """Error response from Binance API."""
    def __init__(self, code, message, response_text=""):
        self.code = code
        self.message = message
        self.response_text = response_text
        super().__init__(f"Binance API Error {code}: {message}")

class BinanceClient:
    """
    Direct REST API client for Binance Futures (USDT-M) Testnet.
    """
    def __init__(self, api_key: str, api_secret: str, base_url: str = None):
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url or "https://testnet.binancefuture.com"
        
        # Mask keys in logging
        add_keys_to_mask([api_key, api_secret])
        
        # Synchronize local time with Binance server time
        self.time_offset = 0
        self.sync_time()

    def sync_time(self):
        """
        Synchronizes local clock offset with Binance server clock to prevent
        timestamp validation errors.
        """
        url = f"{self.base_url}/fapi/v1/time"
        logger.debug("Synchronizing time with Binance server: %s", url)
        try:
            start_time = int(time.time() * 1000)
            response = requests.get(url, timeout=5)
            end_time = int(time.time() * 1000)
            
            if response.status_code == 200:
                server_time = response.json()["serverTime"]
                # Approximate network latency (rtt/2)
                rtt = (end_time - start_time) // 2
                local_time = start_time + rtt
                self.time_offset = server_time - local_time
                logger.info("Time synchronized. Offset: %d ms", self.time_offset)
            else:
                logger.warning("Failed to sync time, status code: %d. Using local clock.", response.status_code)
        except Exception as e:
            logger.warning("Could not sync time with Binance server (%s). Using local clock.", e)

    def _get_timestamp(self) -> int:
        """Get the current timestamp in milliseconds, synchronized with server time."""
        return int(time.time() * 1000) + self.time_offset

    def _sign_query(self, query_params: dict) -> str:
        """
        Generates HMAC SHA256 signature for parameters and returns query string.
        """
        query_string = urllib.parse.urlencode(sorted(query_params.items()))
        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()
        return f"{query_string}&signature={signature}"

    def _request(self, method: str, path: str, params: dict = None, signed: bool = False) -> dict:
        """
        Helper method to dispatch HTTP requests to Binance REST API.
        """
        url = f"{self.base_url}{path}"
        params = params.copy() if params else {}
        
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
        }
        
        # Include API key for all private requests, and optionally public requests
        if self.api_key:
            headers["X-MBX-APIKEY"] = self.api_key
            
        if signed:
            if not self.api_key or not self.api_secret:
                raise BinanceError("API Key and Secret must be provided for signed requests.")
            # Inject mandatory fields for signing
            params["timestamp"] = self._get_timestamp()
            params["recvWindow"] = 10000  # Generous recvWindow for reliability
            
            query_string = self._sign_query(params)
        else:
            query_string = urllib.parse.urlencode(sorted(params.items()))

        # Log outgoing request
        # Mask api key and secret in logs via filter
        if method.upper() == "GET":
            request_url = f"{url}?{query_string}" if query_string else url
            logger.debug("REST Request: GET %s", request_url)
            try:
                response = requests.get(url, params=query_string, headers=headers, timeout=15)
            except requests.RequestException as e:
                logger.error("Network Error: GET %s failed: %s", url, e)
                raise BinanceNetworkError(f"Network error making request: {e}")
        elif method.upper() == "POST":
            logger.debug("REST Request: POST %s with body: %s", url, query_string)
            try:
                response = requests.post(url, data=query_string, headers=headers, timeout=15)
            except requests.RequestException as e:
                logger.error("Network Error: POST %s failed: %s", url, e)
                raise BinanceNetworkError(f"Network error making request: {e}")
        elif method.upper() == "DELETE":
            logger.debug("REST Request: DELETE %s with body: %s", url, query_string)
            try:
                response = requests.delete(url, data=query_string, headers=headers, timeout=15)
            except requests.RequestException as e:
                logger.error("Network Error: DELETE %s failed: %s", url, e)
                raise BinanceNetworkError(f"Network error making request: {e}")
        else:
            raise BinanceError(f"Unsupported HTTP method: {method}")

        # Log incoming response
        logger.debug("REST Response [%d]: %s", response.status_code, response.text)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                raise BinanceError(f"Failed to parse response JSON: {response.text}")
        else:
            # Parse Binance error response
            try:
                err_data = response.json()
                code = err_data.get("code")
                msg = err_data.get("msg", "Unknown error")
                raise BinanceAPIError(code, msg, response.text)
            except (ValueError, KeyError):
                raise BinanceAPIError(
                    response.status_code, 
                    f"HTTP Error {response.status_code}: {response.text}", 
                    response.text
                )

    # Public Endpoints
    def get_exchange_info(self) -> dict:
        """Fetch Exchange Rules, Trading Pairs, Filter Limits."""
        return self._request("GET", "/fapi/v1/exchangeInfo")

    # Private Endpoints
    def get_account_info(self) -> dict:
        """Fetch Account Information including Balance, Margin, and Positions."""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def change_leverage(self, symbol: str, leverage: int) -> dict:
        """Adjust initial leverage for specific trading pair."""
        params = {
            "symbol": symbol.upper(),
            "leverage": leverage
        }
        return self._request("POST", "/fapi/v1/leverage", params=params, signed=True)

    def place_order(self, symbol: str, side: str, order_type: str, quantity: float,
                    price: float = None, stop_price: float = None, time_in_force: str = None) -> dict:
        """
        Submits a new order to Binance Futures.
        """
        params = {
            "symbol": symbol.upper(),
            "side": side.upper(),
            "type": order_type.upper(),
            "quantity": str(quantity),
        }

        # Handle Limit orders
        if order_type.upper() == "LIMIT":
            if price is None:
                raise BinanceError("Price is required for LIMIT orders.")
            params["price"] = str(price)
            # Default to Good-Til-Cancelled if not specified
            params["timeInForce"] = time_in_force or "GTC"

        # Handle Stop orders
        elif order_type.upper() in ("STOP", "STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET"):
            if stop_price is None:
                raise BinanceError(f"stopPrice is required for {order_type} orders.")
            params["stopPrice"] = str(stop_price)
            
            # Stop limit requires price and timeInForce
            if order_type.upper() in ("STOP", "TAKE_PROFIT"):
                if price is None:
                    raise BinanceError(f"Price is required for limit-trigger {order_type} orders.")
                params["price"] = str(price)
                params["timeInForce"] = time_in_force or "GTC"

        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def query_order(self, symbol: str, order_id: int = None, orig_client_order_id: str = None) -> dict:
        """Queries the details of an existing order."""
        params = {"symbol": symbol.upper()}
        if order_id is not None:
            params["orderId"] = order_id
        if orig_client_order_id is not None:
            params["origClientOrderId"] = orig_client_order_id
            
        return self._request("GET", "/fapi/v1/order", params=params, signed=True)
