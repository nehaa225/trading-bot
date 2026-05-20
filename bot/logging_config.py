import logging
import os
import re
from pathlib import Path

# Create logs directory if it doesn't exist
LOGS_DIR = Path(__file__).resolve().parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)
LOG_FILE = LOGS_DIR / "trading_bot.log"

class SensitiveDataFilter(logging.Filter):
    """
    Filter to mask sensitive information like Binance API Key and API Secret in the logs.
    """
    def __init__(self):
        super().__init__()
        # We will dynamically update keys to mask when client is initialized
        self.keys_to_mask = []

    def filter(self, record):
        if not isinstance(record.msg, str):
            record.msg = str(record.msg)
            
        for key in self.keys_to_mask:
            if len(key) > 6:
                # Mask key, e.g., "abcdefgh" -> "abc...fgh" or just a generic string
                masked = f"{key[:3]}...{key[-3:]}"
                record.msg = record.msg.replace(key, masked)
            else:
                record.msg = record.msg.replace(key, "******")
                
        # Also clean up headers or URL params that contain api keys
        # Replace signature=... with signature=***
        record.msg = re.sub(r'signature=[a-fA-F0-9]+', 'signature=******', record.msg)
        return True

sensitive_filter = SensitiveDataFilter()

def setup_logging():
    """
    Configures standard python logger to output to both console (WARNING level and above)
    and a file (DEBUG level and above).
    """
    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)
    
    # Avoid adding duplicate handlers if setup_logging is called multiple times
    if logger.handlers:
        return logger

    # File Handler - captures everything
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "[%(asctime)s] %(levelname)s [%(name)s:%(filename)s:%(lineno)d] - %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    file_handler.addFilter(sensitive_filter)
    logger.addHandler(file_handler)

    # Console Handler - standard output (clean and simple messages)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        "[%(asctime)s] %(levelname)s - %(message)s",
        datefmt="%H:%M:%S"
    )
    console_handler.setFormatter(console_formatter)
    console_handler.addFilter(sensitive_filter)
    logger.addHandler(console_handler)

    logger.debug("Logging initialized. File: %s", LOG_FILE)
    return logger

def add_keys_to_mask(keys):
    """
    Register API Keys / Secrets to be masked in log files.
    """
    for key in keys:
        if key and key not in sensitive_filter.keys_to_mask:
            sensitive_filter.keys_to_mask.append(key)
