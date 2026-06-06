from binance.client import Client
import pandas as pd
import ta
import time
from datetime import datetime, timedelta
import requests
import os

API_KEY = "KoGzs99ESuACUAOZeP7X5euSEXDS0WVohqgJMIw4fo5e37nOIrsHalMkEWEdM8xv"
API_SECRET = "S7gN40dsnyupDHxP4MMoJlPSf1vgjdwcZnjy1ZfGWZ2g598pHYKwTqwiPsHxZXjZ"

TELEGRAM_TOKEN = "8673789677:AAHp4mkikEdCHD1u8ucbH2YZGZWIWEpfsQQ"
TELEGRAM_CHAT_ID = "868569958"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT", "POLUSDT"]

INTERVAL = Client.KLINE_INTERVAL_5MINUTE
STOP_LOSS_PCT = 3.0
TAKE_PROFIT_PCT = 3.0
RISK_PER_TRADE = 1.5
MAX_DAILY_LOSS_PCT = 5.0
MAX_CONSECUTIVE_LOSSES = 3
EMA_SHORT = 50
EMA_LONG = 200
TRAILING_ACTIVATE_PCT = 1.5
TRAILING_DISTANCE_PCT = 1.0
MIN_SIGNALS = 2
MAX_OPEN_POSITIONS = 5

RSI_OVERSOLD = 25
RSI_OVERBOUGHT = 75

EXCEL_FILE = "sardor_tarix.xlsx"

client = Client(API_KEY, API_SECRET, testnet=True)

NL = chr(10)

bot_active = True
last_update_id = 0

def send_telegram(message):
    try:
        url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage"
        data = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
        requests.post(url, data=data, timeout=10)
    except Exception as e:
        print("  Telegram xato: " + str(e))

def check_telegram_commands():
    global bot_active, last_update_id
    try:
        url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/getUpdates"
        params = {"offset": last_update_id + 1, "timeout": 5}
        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if not data.get("ok"):
            return

        for update in data.get("result", []):
            last_update_id = update["update_id"]
            message = update.get("message", {})
            text = message.get("text", "")
            chat_id = str(message.get("chat", {}).get("id", ""))

            if chat_id != TELEGRAM_CHAT_ID:
                continue

            if text == "/start":
                bot_active = True
                send_telegram("BOT YOQILDI! Savdo boshlandi.")
                print("  >>> TELEGRAM: Bot YOQILDI")

            elif text == "/stop":
                bot_active = False
                send_telegram("BOT TO'XTATILDI! Ochiq pozitsiyalar kuzatilmoqda.")
                print("  >>> TELEGRAM: Bot TO'XTATILDI")

            elif text == "/status":
                status = "YOQILGAN" if bot_active else "TO'XTATILGAN"
                send_telegram("Bot holati: " + status)

            elif text == "/balance":
                try:
                    bal = get_balance("USDT")
                    send_telegram("Balans: $" + str(round(bal, 2)) + " USDT")
                except:
                    send_telegram("Balansni olishda xato")

            elif text == "/positions":
                if len(open_positions) == 0:
                    send_telegram("Ochiq pozitsiyalar yo'q")
                else:
                    msg = "Ochiq pozitsiyalar:" + NL
                    for sym, pos in open_positions.items():
                        msg = msg + sym + " " + pos["type"] + " @ $" + str(round(pos["entry_price"], 2)) + " (" + pos["strategy"] + ")" + NL
                    send_telegram(msg)

            elif text == "/help":
                msg = "Buyruqlar:" + NL + NL
                msg = msg + "/start - Savdoni yoqish" + NL
                msg = msg + "/stop - Savdoni to'xtatish" + NL
                msg = msg + "/status - Bot holati" + NL
                msg = msg + "/balance - Balans" + NL
                msg = msg + "/positions - Ochiq pozitsiyalar" + NL
                msg = msg + "/help - Yordam"
                send_telegram(msg)

    except Exception as e:
        pass

def save_to_excel(trade_data):
    try:
        if os.path.exists(EXCEL_FILE):
            df = pd.read_excel(EXCEL_FILE)
            df = pd.concat([df, pd.DataFrame([trade_data])], ignore_index=True)
        else:
            df = pd.DataFrame([trade_data])
        df.to_excel(EXCEL_FILE, index=False)
    except Exception as e:
        print("  Excel xato: " + str(e))

def get_balance(asset="USDT"):
    balance = client.get_asset_balance(asset=asset)
    return float(balance["free"])

def get_klines(symbol):
    klines = client.get_klines(symbol=symbol, interval=INTERVAL, limit=250)
    df = pd.DataFrame(klines, columns=["time","open","high","low","close","volume","close_time","qav","trades","taker_base","taker_quote","ignore"])
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    df["open"] = df["open"].astype(float)
    df["volume"] = df["volume"].astype(float)
    return df

def calculate_indicators(df):
    df["rsi"] = ta.momentum.RSIIndicator(df["close"], window=14).rsi()
    macd = ta.trend.MACD(df["close"])
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()
    df["macd_diff"] = macd.macd_diff()
    bb = ta.volatility.BollingerBands(df["close"], window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["ema_short"] = ta.trend.EMAIndicator(df["close"], window=EMA_SHORT).ema_indicator()
    df["ema_long"] = ta.trend.EMAIndicator(df["close"], window=EMA_LONG).ema_indicator()
    df["volume_sma"] = df["volume"].rolling(window=20).mean()
    df["volume_now"] = df["volume"]
    df["high_24h"] = df["high"].rolling(window=288).max()
    df["low_24h"] = df["low"].rolling(window=288).min()
    return df

def get_trend(row):
    if row["ema_short"] > row["ema_long"]:
        return "UP"
    elif row["ema_short"] < row["ema_long"]:
        return "DOWN"
    return "FLAT"

def check_trend_buy(row, prev):
    b = 0
    if row["rsi"] < 35:
        b += 1
    if prev["macd_diff"] < 0 and row["macd_diff"] > 0:
        b += 1
    if row["close"] <= row["bb_lower"]:
        b += 1
    if row["volume_now"] > row["volume_sma"] * 1.2:
        b += 1
    return b

def check_trend_sell(row, prev):
    s = 0
    if row["rsi"] > 65:
        s += 1
    if prev["macd_diff"] > 0 and row["macd_diff"] < 0:
        s += 1
    if row["close"] >= row["bb_upper"]:
        s += 1
    if row["volume_now"] > row["volume_sma"] * 1.2:
        s += 1
    return s

def check_mean_reversion(row, prev):
    if row["rsi"] < RSI_OVERSOLD and row["close"] <= row["bb_lower"]:
        return "BUY"
    if row["rsi"] > RSI_OVERBOUGHT and row["close"] >= row["bb_upper"]:
        return "SELL"
    return None

class RiskManager:
    def __init__(self, initial_balance):
        self.initial_balance = initial_balance
        self.daily_start_balance = initial_balance
        self.daily_loss = 0.0
        self.consecutive_losses = 0
        self.cooldown_until = None
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.day_start = datetime.now().date()

    def new_day_check(self, current_balance):
        today = datetime.now().date()
        if today != self.day_start:
            self.day_start = today
            self.daily_start_balance = current_balance
            self.daily_loss = 0.0
            self.consecutive_losses = 0
            self.cooldown_until = None
            send_telegram("Yangi kun boshlandi! Balans: $" + str(round(current_balance, 2)))

    def can_trade(self):
        if self.cooldown_until and datetime.now() < self.cooldown_until:
            return False
        daily_loss_pct = (self.daily_loss / self.daily_start_balance) * 100 if self.daily_start_balance > 0 else 0
        if daily_loss_pct >= MAX_DAILY_LOSS_PCT:
            return False
        if self.consecutive_losses >= MAX_CONSECUTIVE_LOSSES:
            self.cooldown_until = datetime.now() + timedelta(minutes=60)
            send_telegram("3 ketma-ket zarar! 60 daqiqa kutish...")
            return False
        return True

    def record_trade(self, profit_loss):
        self.total_trades += 1
        if profit_loss >= 0:
            self.winning_trades += 1
            self.consecutive_losses = 0
        else:
            self.losing_trades += 1
            self.consecutive_losses += 1
            self.daily_loss += abs(profit_loss)

    def get_win_rate(self):
        if self.total_trades == 0:
            return 0
        return (self.winning_trades / self.total_trades) * 100

open_positions = {}

def run_bot():
    global bot_active, open_positions

    balance = get_balance("USDT")
    risk_manager = RiskManager(balance)

    print("")
    print("=" * 60)
    print("  SARDOR TRADING BOT v8 ishga tushdi!")
    print("  Juftliklar: " + ", ".join(SYMBOLS))
    print("  Strategiya 1: Trend Following (RSI+MACD+BB+EMA)")
    print("  Strategiya 2: Mean Reversion (RSI<25 / RSI>75)")
    print("  Timeframe: 5 daqiqa")
    print("  SL: " + str(STOP_LOSS_PCT) + "% | TP: " + str(TAKE_PROFIT_PCT) + "%")
    print("  Trailing: " + str(TRAILING_ACTIVATE_PCT) + "%/" + str(TRAILING_DISTANCE_PCT) + "%")
    print("  Risk/savdo: " + str(RISK_PER_TRADE) + "%")
    print("  Max pozitsiya: " + str(MAX_OPEN_POSITIONS))
    print("  Min signal: " + str(MIN_SIGNALS))
    print("  Telegram: /start /stop /status /balance /positions")
    print("=" * 60)
    print("  Boshlangich balans: $" + str(round(balance, 2)))
    print("")

    msg = "<b>Sardor Trading Bot v8</b> ishga tushdi!" + NL + NL
    msg = msg + "Juftliklar: " + str(len(SYMBOLS)) + " ta" + NL
    msg = msg + "Strategiya: Trend + Mean Reversion" + NL
    msg = msg + "Timeframe: 5 daqiqa" + NL
    msg = msg + "Balans: $" + str(round(balance, 2)) + NL
    msg = msg + "SL: " + str(STOP_LOSS_PCT) + "% | TP: " + str(TAKE_PROFIT_PCT) + "%" + NL
    msg = msg + "Min signal: " + str(MIN_SIGNALS) + NL
    msg = msg + "/help - buyruqlar"
    send_telegram(msg)

    while True:
        try:
            check_telegram_commands()

            current_balance = get_balance("USDT")
            risk_manager.new_day_check(current_balance)

            status_text = "YOQILGAN" if bot_active else "TO'XTATILGAN"
            print("")
            print("[" + datetime.now().strftime("%H:%M:%S") + "] Balans: $" + str(round(current_balance, 2)) + " | Ochiq: " + str(len(open_positions)) + "/" + str(MAX_OPEN_POSITIONS) + " | " + status_text)

            for symbol in SYMBOLS:
                try:
                    df = get_klines(symbol)
                    df = calculate_indicators(df)
                    df = df.dropna().reset_index(drop=True)

                    if len(df) < 2:
                        continue

                    row = df.iloc[-1]
                    prev = df.iloc[-2]
                    current_price = row["close"]
                    trend = get_trend(row)

                    if symbol in open_positions:
                        pos = open_positions[symbol]
                        position_type = pos["type"]
                        entry_price = pos["entry_price"]

                        if position_type == "LONG":
                            profit_pct = ((current_price - entry_price) / entry_price) * 100
                            if current_price > pos["max_profit_price"]:
                                pos["max_profit_price"] = current_price
                            if profit_pct >= TRAILING_ACTIVATE_PCT:
                                pos["trailing_active"] = True
                                new_sl = pos["max_profit_price"] * (1 - TRAILING_DISTANCE_PCT / 100)
                                if new_sl > pos["trailing_sl"]:
                                    pos["trailing_sl"] = new_sl
                        else:
                            profit_pct = ((entry_price - current_price) / entry_price) * 100
                            if current_price < pos["max_profit_price"]:
                                pos["max_profit_price"] = current_price
                            if profit_pct >= TRAILING_ACTIVATE_PCT:
                                pos["trailing_active"] = True
                                new_sl = pos["max_profit_price"] * (1 + TRAILING_DISTANCE_PCT / 100)
                                if pos["trailing_sl"] == 0 or new_sl < pos["trailing_sl"]:
                                    pos["trailing_sl"] = new_sl

                        close_reason = ""
                        if pos["trailing_active"]:
                            if position_type == "LONG" and current_price <= pos["trailing_sl"]:
                                close_reason = "Trailing SL"
                            elif position_type == "SHORT" and current_price >= pos["trailing_sl"]:
                                close_reason = "Trailing SL"

                        if not close_reason and profit_pct <= -STOP_LOSS_PCT:
                            close_reason = "Stop-Loss"
                        elif not close_reason and profit_pct >= TAKE_PROFIT_PCT:
                            close_reason = "Take-Profit"
                        elif not close_reason:
                            if position_type == "LONG" and check_trend_sell(row, prev) >= 2:
                                close_reason = "Signal"
                            elif position_type == "SHORT" and check_trend_buy(row, prev) >= 2:
                                close_reason = "Signal"
                        if not close_reason and pos["strategy"] == "MeanRev":
                            if position_type == "LONG" and row["rsi"] > 50:
                                close_reason = "MR Exit"
                            elif position_type == "SHORT" and row["rsi"] < 50:
                                close_reason = "MR Exit"

                        if close_reason:
                            profit_loss = current_balance * (RISK_PER_TRADE / 100) * (profit_pct / STOP_LOSS_PCT)
                            risk_manager.record_trade(profit_loss)
                            emoji = "[+]" if profit_loss >= 0 else "[-]"
                            print("  " + emoji + " " + symbol + " " + position_type + " YOPILDI (" + close_reason + ") " + str(round(profit_pct, 2)) + "% $" + str(round(profit_loss, 2)))
                            msg2 = "<b>" + symbol + " " + position_type + " YOPILDI</b>" + NL + NL
                            msg2 = msg2 + "Sabab: " + close_reason + NL
                            msg2 = msg2 + "Strategiya: " + pos["strategy"] + NL
                            msg2 = msg2 + "Kirish: $" + str(round(entry_price, 2)) + NL
                            msg2 = msg2 + "Chiqish: $" + str(round(current_price, 2)) + NL
                            msg2 = msg2 + "Foyda: " + str(round(profit_pct, 2)) + "% ($" + str(round(profit_loss, 2)) + ")" + NL
                            msg2 = msg2 + "Win rate: " + str(round(risk_manager.get_win_rate(), 1)) + "%"
                            send_telegram(msg2)
                            save_to_excel({"Sana": datetime.now().strftime("%Y-%m-%d %H:%M"), "Juftlik": symbol, "Tur": position_type + " (" + close_reason + ")", "Strategiya": pos["strategy"], "Kirish": entry_price, "Chiqish": current_price, "Foyda_pct": round(profit_pct, 2), "Foyda_usd": round(profit_loss, 2), "Balans": round(current_balance + profit_loss, 2)})
                            del open_positions[symbol]

                        else:
                            trail_text = " [TRAIL]" if pos["trailing_active"] else ""
                            print("  " + symbol + " " + position_type + " " + pos["strategy"] + ": " + str(round(profit_pct, 2)) + "%" + trail_text)

                    elif bot_active:
                        if len(open_positions) >= MAX_OPEN_POSITIONS:
                            continue
                        if not risk_manager.can_trade():
                            continue

                        signal_type = None
                        signal_dir = None
                        strategy_name = ""

                        if trend == "UP" and check_trend_buy(row, prev) >= MIN_SIGNALS:
                            signal_type = "LONG"
                            signal_dir = "UP"
                            strategy_name = "Trend"
                        elif trend == "DOWN" and check_trend_sell(row, prev) >= MIN_SIGNALS:
                            signal_type = "SHORT"
                            signal_dir = "DOWN"
                            strategy_name = "Trend"

                        if signal_type is None:
                            mr_signal = check_mean_reversion(row, prev)
                            if mr_signal == "BUY":
                                signal_type = "LONG"
                                signal_dir = "MR"
                                strategy_name = "MeanRev"
                            elif mr_signal == "SELL":
                                signal_type = "SHORT"
                                signal_dir = "MR"
                                strategy_name = "MeanRev"

                        if signal_type == "LONG":
                            open_positions[symbol] = {"type": "LONG", "entry_price": current_price, "max_profit_price": current_price, "trailing_sl": 0, "trailing_active": False, "strategy": strategy_name}
                            print("  [BUY] " + symbol + " LONG @ $" + str(round(current_price, 2)) + " | " + strategy_name + " | " + signal_dir)
                            msg3 = "<b>" + symbol + " LONG OCHILDI</b>" + NL + NL
                            msg3 = msg3 + "Strategiya: " + strategy_name + NL
                            msg3 = msg3 + "Narx: $" + str(round(current_price, 2)) + NL
                            msg3 = msg3 + "SL: $" + str(round(current_price * (1 - STOP_LOSS_PCT / 100), 2)) + NL
                            msg3 = msg3 + "TP: $" + str(round(current_price * (1 + TAKE_PROFIT_PCT / 100), 2)) + NL
                            msg3 = msg3 + "RSI: " + str(round(row["rsi"], 1))
                            send_telegram(msg3)
                            save_to_excel({"Sana": datetime.now().strftime("%Y-%m-%d %H:%M"), "Juftlik": symbol, "Tur": "LONG BUY", "Strategiya": strategy_name, "Kirish": current_price, "Chiqish": "-", "Foyda_pct": 0, "Foyda_usd": 0, "Balans": current_balance})

                        elif signal_type == "SHORT":
                            open_positions[symbol] = {"type": "SHORT", "entry_price": current_price, "max_profit_price": current_price, "trailing_sl": 0, "trailing_active": False, "strategy": strategy_name}
                            print("  [SELL] " + symbol + " SHORT @ $" + str(round(current_price, 2)) + " | " + strategy_name + " | " + signal_dir)
                            msg4 = "<b>" + symbol + " SHORT OCHILDI</b>" + NL + NL
                            msg4 = msg4 + "Strategiya: " + strategy_name + NL
                            msg4 = msg4 + "Narx: $" + str(round(current_price, 2)) + NL
                            msg4 = msg4 + "SL: $" + str(round(current_price * (1 + STOP_LOSS_PCT / 100), 2)) + NL
                            msg4 = msg4 + "TP: $" + str(round(current_price * (1 - TAKE_PROFIT_PCT / 100), 2)) + NL
                            msg4 = msg4 + "RSI: " + str(round(row["rsi"], 1))
                            send_telegram(msg4)
                            save_to_excel({"Sana": datetime.now().strftime("%Y-%m-%d %H:%M"), "Juftlik": symbol, "Tur": "SHORT SELL", "Strategiya": strategy_name, "Kirish": current_price, "Chiqish": "-", "Foyda_pct": 0, "Foyda_usd": 0, "Balans": current_balance})

                except Exception as e:
                    print("  " + symbol + " xato: " + str(e))

            time.sleep(30)

        except KeyboardInterrupt:
            print("")
            print("=" * 60)
            print("  BOT TO'XTATILDI")
            print("  Jami savdolar: " + str(risk_manager.total_trades))
            print("  Foydali: " + str(risk_manager.winning_trades))
            print("  Zarali: " + str(risk_manager.losing_trades))
            print("  Win rate: " + str(round(risk_manager.get_win_rate(), 1)) + "%")
            print("  Balans: $" + str(round(get_balance("USDT"), 2)))
            print("=" * 60)
            msg5 = "<b>Bot to'xtatildi</b>" + NL + NL
            msg5 = msg5 + "Jami: " + str(risk_manager.total_trades) + " savdo" + NL
            msg5 = msg5 + "Win rate: " + str(round(risk_manager.get_win_rate(), 1)) + "%" + NL
            msg5 = msg5 + "Balans: $" + str(round(get_balance("USDT"), 2))
            send_telegram(msg5)
            break

        except Exception as e:
            print("  XATO: " + str(e))
            send_telegram("XATO: " + str(e))
            time.sleep(30)

if __name__ == "__main__":
    run_bot()
