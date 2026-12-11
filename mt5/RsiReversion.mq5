//+------------------------------------------------------------------+
//| RsiReversion.mq5                                                  |
//| Buys when RSI closes below InpOversold and leaves when it closes  |
//| above InpExit. With InpAllowShort it also sells when RSI closes   |
//| above InpOverbought and leaves below 100 - InpExit. The same rule |
//| as rsi_reversion in ~/.ibkr-mcp/strategies.py: the signal is read |
//| once a bar has closed and acted on at the open of the next one.   |
//|                                                                   |
//| This buys into falling prices and has no stop unless you set one: |
//| a position is held for as long as RSI stays below InpExit.        |
//|                                                                   |
//| Differences from that backtest, which matter for results:         |
//|  - it trades a fixed lot (InpLots), not the whole balance;        |
//|  - the real spread, slippage and overnight swap all apply;        |
//|  - MT5 seeds its averages differently, so the first bars after    |
//|    start can differ slightly.                                     |
//|                                                                   |
//| A daily bar opens before some markets do (gold opens an hour      |
//| later), so a refused order is retried each minute within the bar. |
//| In the Strategy Tester use "1 minute OHLC" or "Every tick", not   |
//| "Open prices only", or those retries have no ticks to run on.     |
//|                                                                   |
//| It places no stop loss or take profit unless InpStopLossPoints is |
//| set: the only exit is the rule's own exit signal.                 |
//+------------------------------------------------------------------+
#property copyright "For your own review and testing. Not investment advice."
#property version   "1.00"
#property strict

#include <Trade\Trade.mqh>

input int    InpRsiPeriod       = 14;      // RSI period
input double InpOversold        = 30;      // Buy when RSI closes below this
input double InpOverbought      = 70;      // Sell short when RSI closes above this (with InpAllowShort)
input double InpExit            = 50;      // Leave a long above this; a short below 100 minus this
input bool   InpAllowShort      = false;   // Also sell short when overbought
input double InpLots            = 0.01;    // Fixed volume per position, in lots
input int    InpStopLossPoints  = 0;       // Stop loss distance in points (0 = none)
input int    InpMaxSpreadPoints = 0;       // Skip a new entry when spread is wider (0 = no limit)
input int    InpSlippagePoints  = 20;      // Largest accepted price deviation, in points
input long   InpMagic           = 26121204;// Id of this EA's positions
input bool   InpAllowRealAccount = false;  // Must be true to trade on a real-money account

CTrade   trade;
int      rsiHandle  = INVALID_HANDLE;
datetime lastBar    = 0;
datetime retryAfter = 0;   // no new attempt before this time, after a refusal that may pass
datetime warnedBar  = 0;   // the bar a refusal was last reported for

//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpRsiPeriod < 2 || InpOversold <= 0 || InpOverbought >= 100 || InpOversold >= InpExit
      || InpOverbought <= 100 - InpExit)
     {
      Print("RsiReversion: need RSI period >= 2, 0 < InpOversold < InpExit, and 100 - InpExit < InpOverbought < 100.");
      return(INIT_PARAMETERS_INCORRECT);
     }
   if(InpLots <= 0)
     {
      Print("RsiReversion: InpLots must be above zero.");
      return(INIT_PARAMETERS_INCORRECT);
     }
   // A real-money account is refused unless the person attaching the EA says so.
   if(AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL && !InpAllowRealAccount
      && !MQLInfoInteger(MQL_TESTER))
     {
      Alert("RsiReversion: this is a REAL account and InpAllowRealAccount is false. The EA will not trade.");
      return(INIT_FAILED);
     }
   rsiHandle = iRSI(_Symbol, _Period, InpRsiPeriod, PRICE_CLOSE);
   if(rsiHandle == INVALID_HANDLE)
     {
      Print("RsiReversion: could not create the RSI indicator, error ", GetLastError());
      return(INIT_FAILED);
     }
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippagePoints);
   trade.SetTypeFillingBySymbol(_Symbol);
   return(INIT_SUCCEEDED);
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   if(rsiHandle != INVALID_HANDLE) IndicatorRelease(rsiHandle);
  }

//+------------------------------------------------------------------+
//| The position this EA should hold: +1 long, -1 short, 0 flat.      |
//| Read from the last CLOSED bar (shift 1) and from what is held     |
//| now: with no entry or exit signal the position stays as it is.    |
//| False when not ready.                                             |
//+------------------------------------------------------------------+
bool Target(int &target)
  {
   // Enough history for the smoothed RSI to have settled.
   // Counted on the chart, not with BarsCalculated: in the Strategy Tester an indicator
   // only advances when its values are read, so its own count can stand still.
   if(Bars(_Symbol, _Period) < InpRsiPeriod * 5 + 2)
      return(false);
   double rsi[1];
   if(CopyBuffer(rsiHandle, 0, 1, 1, rsi) != 1)
      return(false);
   int held = Held();
   target = held;
   if(held == 0 && rsi[0] < InpOversold)
      target = 1;
   else if(held == 1 && rsi[0] > InpExit)
      target = 0;
   else if(held == 0 && InpAllowShort && rsi[0] > InpOverbought)
      target = -1;
   else if(held == -1 && (rsi[0] < 100.0 - InpExit || !InpAllowShort))
      target = 0;
   return(true);
  }

//+------------------------------------------------------------------+
//| What this EA holds on this symbol now: +1, -1 or 0.               |
//+------------------------------------------------------------------+
int Held()
  {
   int held = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      held += (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
     }
   return(held > 0 ? 1 : (held < 0 ? -1 : 0));
  }

//+------------------------------------------------------------------+
//| Close every position of this EA on this symbol. True when none    |
//| is left.                                                          |
//+------------------------------------------------------------------+
bool CloseAll()
  {
   bool ok = true;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      if(!trade.PositionClose(ticket))
        {
         // One line per bar, not one per attempt: a close is retried every minute until it goes through.
         datetime bar = iTime(_Symbol, _Period, 0);
         if(warnedBar != bar)
            Print("RsiReversion: close of #", ticket, " failed: ", trade.ResultRetcode(), " ", trade.ResultRetcodeDescription(),
                  "; trying again later in this bar");
         warnedBar = bar;
         ok = false;
        }
     }
   return(ok);
  }

//+------------------------------------------------------------------+
//| The volume to send: InpLots fitted to the symbol's step and       |
//| limits. Zero when InpLots is below the symbol's minimum.          |
//+------------------------------------------------------------------+
double Volume()
  {
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double low  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double high = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double lots = InpLots;
   if(step > 0) lots = MathFloor(lots / step + 1e-9) * step;
   if(lots < low) return(0);
   if(lots > high) lots = high;
   return(NormalizeDouble(lots, 8));
  }

//+------------------------------------------------------------------+
//| Result of an entry attempt.                                       |
//+------------------------------------------------------------------+
enum ENTRY { ENTRY_DONE, ENTRY_RETRY, ENTRY_SKIP };

//+------------------------------------------------------------------+
//| Open a position. ENTRY_RETRY when the refusal may pass within the |
//| bar (the market has not opened yet, no prices, a requote).        |
//+------------------------------------------------------------------+
ENTRY Open(int direction, datetime bar)
  {
   double lots = Volume();
   if(lots <= 0)
     {
      Print("RsiReversion: InpLots is below this symbol's minimum of ", SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN));
      return(ENTRY_SKIP);
     }
   long spread = SymbolInfoInteger(_Symbol, SYMBOL_SPREAD);
   if(InpMaxSpreadPoints > 0 && spread > InpMaxSpreadPoints)
     {
      Print("RsiReversion: spread ", spread, " points is above the limit; no entry on this bar.");
      return(ENTRY_SKIP);
     }
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sl  = 0;
   if(InpStopLossPoints > 0)
     {
      // Never closer than the broker's minimum stop distance.
      long   stops    = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
      double distance = MathMax(InpStopLossPoints, (int)stops) * _Point;
      sl = NormalizeDouble(direction > 0 ? bid - distance : ask + distance, _Digits);
     }
   bool sent = direction > 0 ? trade.Buy(lots, _Symbol, 0, sl, 0, "RsiReversion")
                             : trade.Sell(lots, _Symbol, 0, sl, 0, "RsiReversion");
   if(!sent || (trade.ResultRetcode() != TRADE_RETCODE_DONE && trade.ResultRetcode() != TRADE_RETCODE_PLACED))
     {
      uint code  = trade.ResultRetcode();
      bool later = (code == TRADE_RETCODE_MARKET_CLOSED || code == TRADE_RETCODE_PRICE_OFF
                    || code == TRADE_RETCODE_REQUOTE || code == TRADE_RETCODE_PRICE_CHANGED
                    || code == TRADE_RETCODE_TIMEOUT || code == TRADE_RETCODE_CONNECTION);
      // One line per bar for a refusal that is retried, not one per attempt.
      if(!later || warnedBar != bar)
         Print("RsiReversion: ", (direction > 0 ? "buy" : "sell"), " failed: ", code, " ", trade.ResultRetcodeDescription(),
               later ? "; trying again later in this bar" : "");
      warnedBar = bar;
      return(later ? ENTRY_RETRY : ENTRY_SKIP);
     }
   return(ENTRY_DONE);
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   // Once per bar, at its first tick: the bar before it has just closed.
   datetime bar = iTime(_Symbol, _Period, 0);
   if(bar == 0 || bar == lastBar) return;
   if(TimeCurrent() < retryAfter) return;

   int target;
   if(!Target(target)) return;          // not ready: try again on the next tick

   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED))
     {
      lastBar = bar;                    // algo trading is off: nothing to do this bar
      return;
     }

   int held = Held();
   if(held == target)
     {
      lastBar = bar;
      return;
     }
   // Leave the old side first; open the new one only once nothing is left of it.
   if(held != 0 && !CloseAll())
     {
      retryAfter = TimeCurrent() + 60;  // a close failed (market closed, say): try again in a minute
      return;
     }
   if(target != 0)
     {
      ENTRY entry = Open(target, bar);
      if(entry == ENTRY_RETRY)
        {
         // The daily bar opens before some markets do: try again in a minute, within this bar.
         retryAfter = TimeCurrent() + 60;
         return;
        }
      // Done, or refused for a reason that will not pass: nothing more on this bar.
     }
   lastBar = bar;
  }
//+------------------------------------------------------------------+
