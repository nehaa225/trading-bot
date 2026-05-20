import os
import sys
import argparse
from pathlib import Path
from dotenv import load_dotenv

# Add current directory to path just in case
sys.path.append(str(Path(__file__).resolve().parent))

from bot.client import BinanceClient, BinanceAPIError, BinanceNetworkError
from bot.orders import OrderManager
from bot.logging_config import setup_logging

# Load environment variables
load_dotenv()

# Initialize Logger
logger = setup_logging()

def print_banner():
    """Prints a beautiful startup banner using Rich."""
    try:
        from rich.console import Console
        from rich.panel import Panel
        from rich.text import Text
        
        console = Console()
        banner_text = Text()
        banner_text.append("⚡ BINANCE FUTURES TRADING BOT ⚡\n", style="bold yellow")
        banner_text.append("USDT-M Futures Testnet Client\n", style="cyan")
        banner_text.append("Created for Sonika & Primetrade.ai Hiring Team", style="dim italic green")
        
        console.print(Panel(banner_text, border_style="bold blue", expand=False, align="center"))
    except ImportError:
        print("="*60)
        print("⚡ BINANCE FUTURES TRADING BOT ⚡")
        print("USDT-M Futures Testnet Client")
        print("="*60)

def init_client(interactive: bool = False) -> BinanceClient:
    """
    Initializes the BinanceClient. Prompts for credentials if missing in interactive mode.
    """
    api_key = os.getenv("BINANCE_API_KEY")
    api_secret = os.getenv("BINANCE_API_SECRET")
    base_url = os.getenv("BINANCE_BASE_URL") or "https://testnet.binancefuture.com"

    # If keys are placeholders or empty
    has_keys = api_key and api_secret and "your_api" not in api_key and "your_api" not in api_secret

    if not has_keys:
        if not interactive:
            logger.error("Binance API credentials missing or invalid in environment.")
            print("\n[bold red]Error: Binance API Key and Secret are not set![/bold red]")
            print("Please configure them in a [yellow].env[/yellow] file in the project root:")
            print("BINANCE_API_KEY=your_key")
            print("BINANCE_API_SECRET=your_secret")
            print("Or export them as environment variables.")
            sys.exit(1)
        else:
            # Interactive prompts for keys
            import questionary
            from rich.console import Console
            console = Console()
            
            console.print("\n[yellow]⚠️ Binance Futures Testnet credentials not found in environment.[/yellow]")
            console.print("Please enter your Testnet credentials (they will be saved to [cyan].env[/cyan]):")
            
            api_key = questionary.text("Enter Binance Testnet API Key:").ask()
            api_secret = questionary.password("Enter Binance Testnet API Secret:").ask()
            
            if not api_key or not api_secret:
                console.print("[red]API Credentials cannot be empty. Exiting.[/red]")
                sys.exit(1)
                
            # Write to .env file
            with open(".env", "w", encoding="utf-8") as f:
                f.write(f"BINANCE_API_KEY={api_key}\n")
                f.write(f"BINANCE_API_SECRET={api_secret}\n")
                f.write(f"BINANCE_BASE_URL={base_url}\n")
            
            console.print("[green]✓ Credentials saved to .env file.[/green]")
            # Reload env
            load_dotenv(override=True)

    try:
        return BinanceClient(api_key=api_key, api_secret=api_secret, base_url=base_url)
    except Exception as e:
        logger.error("Failed to initialize Binance Client: %s", e)
        print(f"Error initializing client: {e}")
        sys.exit(1)

def handle_args_mode(args):
    """Executes order placement using arguments passed directly from CLI."""
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    
    console = Console()
    client = init_client(interactive=False)
    manager = OrderManager(client)
    
    # 1. Handle Balance query if requested
    if args.balance:
        show_balance(client)
        return
        
    # 2. Handle Leverage adjustment if requested
    if args.leverage:
        if not args.symbol:
            console.print("[red]Error: Symbol (--symbol) is required to adjust leverage.[/red]")
            return
        try:
            res = client.change_leverage(args.symbol, args.leverage)
            console.print(Panel(
                f"[green]✓ Successfully adjusted leverage for [bold]{args.symbol.upper()}[/bold] to [bold]{args.leverage}x[/bold].[/green]",
                title="Leverage Set", border_style="green"
            ))
        except Exception as e:
            console.print(f"[red]Failed to change leverage: {e}[/red]")
        return

    # 3. Handle Order placement
    if not args.symbol or not args.side or not args.type or args.quantity is None:
        console.print("[red]Error: Missing order arguments. Try --help or run without arguments for interactive mode.[/red]")
        return

    # Print Order Request Summary
    req_table = Table(title="Order Request Summary", title_style="bold cyan", border_style="cyan")
    req_table.add_column("Parameter", style="dim")
    req_table.add_column("Value", style="bold")
    req_table.add_row("Symbol", args.symbol.upper())
    req_table.add_row("Side", args.side.upper())
    req_table.add_row("Order Type", args.type.upper())
    req_table.add_row("Quantity", str(args.quantity))
    if args.price is not None:
        req_table.add_row("Price", str(args.price))
    if args.stop_price is not None:
        req_table.add_row("Stop Price", str(args.stop_price))
        
    console.print(req_table)
    console.print("[dim]Submitting order to Binance Futures Testnet...[/dim]")

    result = manager.place_order(
        symbol=args.symbol,
        side=args.side,
        order_type=args.type,
        quantity=args.quantity,
        price=args.price,
        stop_price=args.stop_price
    )

    if result["success"]:
        # Print Order Response Details
        res_table = Table(title="Order Response Details", title_style="bold green", border_style="green")
        res_table.add_column("Field", style="dim")
        res_table.add_column("Value", style="bold")
        res_table.add_row("Status", f"[green]{result['status']}[/green]")
        res_table.add_row("Order ID", str(result["order_id"]))
        res_table.add_row("Client Order ID", str(result["client_order_id"]))
        res_table.add_row("Executed Qty", str(result["executed_quantity"]))
        res_table.add_row("Avg Execution Price", f"{float(result['average_price']):.4f} USDT")
        res_table.add_row("Time in Force", str(result["time_in_force"]))
        
        console.print(res_table)
        console.print(Panel("[bold green]SUCCESS: Order executed successfully on Testnet![/bold green]", border_style="green"))
    else:
        # Failure message
        console.print(Panel(
            f"[bold red]FAILURE: Order submission failed.[/bold red]\n"
            f"[dim]Error Type:[/dim] {result.get('error_type')}\n"
            f"[dim]Details:[/dim] {result.get('message')}",
            title="Order Failed", border_style="red"
        ))

def show_balance(client: BinanceClient):
    """Fetches and displays accounts balances and active positions using Rich."""
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    
    console = Console()
    console.print("[dim]Fetching balance & positions from testnet...[/dim]")
    
    try:
        acct_info = client.get_account_info()
        
        # Display Account Balances
        bal_table = Table(title="💰 Account Balance Summary (USDT-M)", title_style="bold magenta", border_style="magenta")
        bal_table.add_column("Asset", style="bold")
        bal_table.add_column("Wallet Balance", justify="right")
        bal_table.add_column("Unrealized PnL", justify="right")
        bal_table.add_column("Margin Balance", justify="right")
        bal_table.add_column("Available Balance", justify="right")

        # Extract assets with non-zero balances
        assets = acct_info.get("assets", [])
        for asset in assets:
            wallet_bal = float(asset.get("walletBalance", 0))
            unrealized = float(asset.get("unrealizedProfit", 0))
            margin_bal = float(asset.get("marginBalance", 0))
            avail_bal = float(asset.get("availableBalance", 0))
            
            if wallet_bal > 0 or margin_bal > 0 or avail_bal > 0:
                pnl_str = f"[green]+{unrealized:.2f}[/green]" if unrealized >= 0 else f"[red]{unrealized:.2f}[/red]"
                bal_table.add_row(
                    asset.get("asset"),
                    f"{wallet_bal:.2f} USDT",
                    pnl_str,
                    f"{margin_bal:.2f} USDT",
                    f"{avail_bal:.2f} USDT"
                )
                
        console.print(bal_table)

        # Display Active Positions
        pos_table = Table(title="📊 Active Positions", title_style="bold cyan", border_style="cyan")
        pos_table.add_column("Symbol", style="bold")
        pos_table.add_column("Leverage", justify="center")
        pos_table.add_column("Side", justify="center")
        pos_table.add_column("Position Amt", justify="right")
        pos_table.add_column("Entry Price", justify="right")
        pos_table.add_column("Unrealized PnL", justify="right")
        
        positions = acct_info.get("positions", [])
        active_positions = 0
        for pos in positions:
            pos_amt = float(pos.get("positionAmt", 0))
            if pos_amt != 0:
                active_positions += 1
                leverage = pos.get("leverage")
                side = "[bold green]BUY (LONG)[/bold green]" if pos_amt > 0 else "[bold red]SELL (SHORT)[/bold red]"
                unrealized_pnl = float(pos.get("unrealizedProfit", 0))
                pnl_str = f"[green]+{unrealized_pnl:.4f}[/green]" if unrealized_pnl >= 0 else f"[red]{unrealized_pnl:.4f}[/red]"
                
                pos_table.add_row(
                    pos.get("symbol"),
                    f"{leverage}x",
                    side,
                    f"{abs(pos_amt):.4f}",
                    f"{float(pos.get('entryPrice', 0)):.4f}",
                    pnl_str
                )
                
        if active_positions > 0:
            console.print(pos_table)
        else:
            console.print(Panel("[dim]No active open positions on this account.[/dim]", border_style="cyan", expand=False))
            
    except Exception as e:
        logger.error("Failed to query account details: %s", e)
        console.print(f"[red]Error fetching account details: {e}[/red]")

def view_recent_logs():
    """Reads and displays the last 25 lines of the trading bot log file."""
    from rich.console import Console
    from rich.panel import Panel
    
    console = Console()
    log_file = Path(__file__).resolve().parent / "logs" / "trading_bot.log"
    
    if not log_file.exists():
        console.print("[yellow]Log file does not exist yet. Run some operations first.[/yellow]")
        return
        
    try:
        with open(log_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
        recent = lines[-25:]
        log_content = "".join(recent)
        
        console.print(Panel(
            log_content,
            title=f"Recent Logs (Last {len(recent)} entries)",
            border_style="yellow",
            expand=False
        ))
    except Exception as e:
        console.print(f"[red]Error reading log file: {e}[/red]")

def handle_interactive_mode():
    """Launches the interactive questionary-driven menu loop."""
    import questionary
    from rich.console import Console
    from rich.panel import Panel
    
    console = Console()
    print_banner()
    
    client = init_client(interactive=True)
    manager = OrderManager(client)
    
    while True:
        choice = questionary.select(
            "What would you like to do?",
            choices=[
                "📊 Check Account Balance & Positions",
                "➕ Place a New Order",
                "⚙️ Change Leverage",
                "📄 View Recent Logs",
                "❌ Exit"
            ]
        ).ask()
        
        if choice is None or "Exit" in choice:
            console.print("[cyan]Goodbye! Keep trading smart.[/cyan]")
            break
            
        elif "Balance" in choice:
            show_balance(client)
            
        elif "Leverage" in choice:
            symbol = questionary.text("Enter Symbol (e.g. BTCUSDT):", default="BTCUSDT").ask()
            if not symbol:
                continue
            leverage_str = questionary.text("Enter Leverage (1 - 125):", default="20").ask()
            if not leverage_str:
                continue
            try:
                leverage = int(leverage_str)
                if leverage < 1 or leverage > 125:
                    console.print("[red]Leverage must be between 1 and 125.[/red]")
                    continue
                
                client.change_leverage(symbol, leverage)
                console.print(Panel(
                    f"[green]✓ Adjusted leverage for [bold]{symbol.upper()}[/bold] to [bold]{leverage}x[/bold].[/green]",
                    title="Leverage Set", border_style="green"
                ))
            except ValueError:
                console.print("[red]Invalid leverage. Must be an integer.[/red]")
            except Exception as e:
                console.print(f"[red]Failed to adjust leverage: {e}[/red]")
                
        elif "Logs" in choice:
            view_recent_logs()
            
        elif "Order" in choice:
            # Gather Order inputs
            symbol = questionary.text("Enter Symbol (e.g., BTCUSDT):", default="BTCUSDT").ask()
            if not symbol:
                continue
                
            side = questionary.select(
                "Select Side:",
                choices=["BUY", "SELL"]
            ).ask()
            if not side:
                continue
                
            order_type = questionary.select(
                "Select Order Type:",
                choices=["MARKET", "LIMIT", "STOP_MARKET"]
            ).ask()
            if not order_type:
                continue
                
            qty_str = questionary.text("Enter Quantity:").ask()
            if not qty_str:
                continue
            try:
                quantity = float(qty_str)
            except ValueError:
                console.print("[red]Quantity must be a valid number.[/red]")
                continue
                
            price = None
            if order_type == "LIMIT":
                price_str = questionary.text("Enter Limit Price:").ask()
                if not price_str:
                    continue
                try:
                    price = float(price_str)
                except ValueError:
                    console.print("[red]Price must be a valid number.[/red]")
                    continue
                    
            stop_price = None
            if order_type == "STOP_MARKET":
                stop_str = questionary.text("Enter Stop Activation Price:").ask()
                if not stop_str:
                    continue
                try:
                    stop_price = float(stop_str)
                except ValueError:
                    console.print("[red]Stop Price must be a valid number.[/red]")
                    continue

            # Execute Order
            console.print(f"[dim]Submitting {side} {order_type} order for {symbol}...[/dim]")
            result = manager.place_order(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price
            )
            
            if result["success"]:
                from rich.table import Table
                res_table = Table(title="Order Execution Successful", title_style="bold green", border_style="green")
                res_table.add_column("Field", style="dim")
                res_table.add_column("Value", style="bold")
                res_table.add_row("Status", f"[green]{result['status']}[/green]")
                res_table.add_row("Order ID", str(result["order_id"]))
                res_table.add_row("Executed Qty", str(result["executed_quantity"]))
                res_table.add_row("Avg Price", f"{float(result['average_price']):.4f} USDT")
                
                console.print(res_table)
            else:
                console.print(Panel(
                    f"[bold red]Order Failed![/bold red]\n"
                    f"[dim]Error:[/dim] {result.get('message')}",
                    title="Error Info", border_style="red"
                ))
        
        console.print("\n" + "-"*40 + "\n")

def main():
    parser = argparse.ArgumentParser(
        description="Binance Futures Testnet (USDT-M) Trading Bot.",
        epilog="If no arguments are provided, the bot will launch in interactive console mode."
    )
    parser.add_argument("-s", "--symbol", type=str, help="Trading pair symbol (e.g., BTCUSDT)")
    parser.add_argument("-d", "--side", type=str, choices=["BUY", "SELL", "buy", "sell"], help="Order direction (BUY/SELL)")
    parser.add_argument("-t", "--type", type=str, choices=["MARKET", "LIMIT", "STOP_MARKET", "market", "limit", "stop_market"], help="Order execution type")
    parser.add_argument("-q", "--quantity", type=float, help="Trade quantity")
    parser.add_argument("-p", "--price", type=float, help="Limit price (required for LIMIT orders)")
    parser.add_argument("--stop-price", type=float, help="Stop price (required for STOP_MARKET orders)")
    parser.add_argument("-l", "--leverage", type=int, help="Adjust leverage for symbol")
    parser.add_argument("-b", "--balance", action="store_true", help="Fetch and print wallet balance and active positions")
    
    args = parser.parse_args()

    # Determine mode based on whether CLI arguments were supplied
    is_args_mode = any(v is not None and v is not False for k, v in vars(args).items())
    
    if is_args_mode:
        handle_args_mode(args)
    else:
        handle_interactive_mode()

if __name__ == "__main__":
    main()
