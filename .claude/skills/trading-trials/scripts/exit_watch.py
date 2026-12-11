"""Close ONE demo position as soon as its profit exceeds its trading fees.

Usage:  python exit_watch.py DEMO_LOGIN TICKET LOGFILE

Acts only on ticket TICKET, only while the terminal is logged in to demo
account DEMO_LOGIN on a demo server. On any other account it does nothing.
Needs Algo Trading on in the terminal (the user's switch) to send the close.
Exits when the position no longer exists.
"""
import sys
import time
import datetime as dt
import MetaTrader5 as mt5

LOGIN = int(sys.argv[1])
TICKET = int(sys.argv[2])
LOG = sys.argv[3]


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def on_demo():
    a = mt5.account_info()
    return (a is not None and a.login == LOGIN
            and a.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO
            and "demo" in a.server.lower())


def fees(ticket):
    deals = mt5.history_deals_get(position=ticket) or ()
    paid = sum(d.commission + d.fee for d in deals)   # negative numbers
    return paid * 2  # assume the closing deal costs the same as the opening one


log(f"watching ticket {TICKET} on demo account {LOGIN}")
last = 0.0
while True:
    time.sleep(1)
    if not mt5.initialize():
        continue
    if not on_demo():
        if time.time() - last > 300:
            log("not on the demo account - doing nothing")
            last = time.time()
        continue
    pos = mt5.positions_get(ticket=TICKET)
    if pos is None:
        continue
    if len(pos) == 0:
        log("position is no longer open (stop, target or manual close) - exiting")
        break
    p = pos[0]
    net = p.profit + p.swap + fees(TICKET)
    if time.time() - last > 300:
        log(f"price {p.price_current} profit {p.profit:.2f} swap {p.swap:.2f} net {net:.2f}")
        last = time.time()
    if net <= 0:
        continue
    if not mt5.terminal_info().trade_allowed:
        log(f"net {net:.2f} > 0 but Algo Trading is off - cannot close")
        time.sleep(10)
        continue
    tick = mt5.symbol_info_tick(p.symbol)
    if not on_demo():
        continue
    r = mt5.order_send({
        "action": mt5.TRADE_ACTION_DEAL,
        "position": TICKET,
        "symbol": p.symbol,
        "volume": p.volume,
        "type": mt5.ORDER_TYPE_SELL if p.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY,
        "price": tick.bid if p.type == mt5.POSITION_TYPE_BUY else tick.ask,
        "deviation": 0,   # no slippage: only fill at a price that is still in profit
        "type_filling": mt5.ORDER_FILLING_FOK,
        "comment": "exit watch",
    })
    if r is not None and r.retcode == mt5.TRADE_RETCODE_DONE:
        log(f"CLOSED at {r.price}, net before close {net:.2f}")
        break
    log(f"close not accepted: {getattr(r, 'retcode', None)} {getattr(r, 'comment', mt5.last_error())}")
    time.sleep(2)
mt5.shutdown()
