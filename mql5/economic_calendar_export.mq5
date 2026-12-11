//+------------------------------------------------------------------+
//|                          economic_calendar_export.mq5            |
//|  Nexus Trading System — P4/T4.1                                  |
//|  Exports the MQL5 built-in economic calendar to CSV for Python.  |
//|                                                                  |
//|  Design (per master engineering prompt):                          |
//|   - Initial deep import: CalendarValueHistory() over N days.     |
//|   - Incremental updates: CalendarValueLast() with a persisted    |
//|     Change ID — never re-downloads the whole history.            |
//|   - Handles ERR_CALENDAR_MORE_DATA / ERR_CALENDAR_TIMEOUT.       |
//|   - Economic values arrive as long integers usually multiplied   |
//|     by 1,000,000; LONG_MIN marks "value not available" (never    |
//|     treated as zero). Raw and normalized values are both kept.   |
//|   - Stores broker-server time AND UTC (TimeGMT) plus the         |
//|     measured server-vs-UTC offset at fetch time.                 |
//|   - Filtered by currency list + minimum importance.              |
//|   - CSV appended under MQL5\Files\ (see FILE_PREFIX).            |
//|     Python reads it from <project>/data/economic/ (copy/sync).   |
//+------------------------------------------------------------------+
#property copyright "Nexus Trading System"
#property version   "1.00"
#property strict

#property description "Exports MT5 economic calendar to CSV (incremental, Change-ID based)"

input int    InpDaysBack        = 90;    // Initial deep import window (days, past)
input int    InpDaysForward     = 21;    // Also import upcoming events (days, future)
input int    InpTimerSeconds    = 300;   // Incremental update period (seconds)
input int    InpMinImportance   = 1;     // 0=none 1=low 2=moderate 3=high
input string InpCurrencies      = "USD"; // Comma-separated currencies
input string InpOutputName      = "nexus_economic_events.csv"; // CSV file name (in MQL5\Files\)

const string STATE_FILE      = "nexus_calendar_state.txt"; // persisted Change ID
const long   LONG_UNAVAILABLE = LONG_MIN;                 // per MQL5 docs

string   g_currencies[];
datetime g_last_full_export = 0;
ulong    g_last_change_id   = 0;
int      g_rows_written     = 0;

//+------------------------------------------------------------------+
int OnInit()
  {
   //--- parse currency filter
   int n = 0;
   string parts[];
   n = StringSplit(InpCurrencies, ',', parts);
   ArrayResize(g_currencies, 0);
   for(int i = 0; i < n; i++)
     {
      string c = parts[i];
      StringTrimLeft(c);
      StringTrimRight(c);
      if(StringLen(c) > 0)
        {
         int sz = ArraySize(g_currencies);
         ArrayResize(g_currencies, sz + 1);
         g_currencies[sz] = c;
        }
     }
   if(ArraySize(g_currencies) == 0)
     {
      Print("ECONOMIC EXPORT: no currencies configured — stopping");
      return(INIT_PARAMETERS_INCORRECT);
     }

   //--- load persisted Change ID
   g_last_change_id = LoadChangeID();

   //--- deep import if we have no state yet
   if(g_last_change_id == 0)
     {
      datetime from = TimeCurrent() - (datetime)InpDaysBack * 86400;
      datetime to   = TimeCurrent() + (datetime)InpDaysForward * 86400;
      int added = ImportHistory(from, to);
      PrintFormat("ECONOMIC EXPORT: deep import done, rows=%d, window=%d days", added, InpDaysBack);
     }

   //--- incremental loop
   EventSetTimer(InpTimerSeconds);
   UpdateIncremental();

   Print("ECONOMIC EXPORT: initialized, currencies=", InpCurrencies, ", change_id=", g_last_change_id);
   return(INIT_SUCCEEDED);
  }
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();
   SaveChangeID(g_last_change_id);
   PrintFormat("ECONOMIC EXPORT: deinit, total rows written=%d", g_rows_written);
  }
//+------------------------------------------------------------------+
void OnTimer()
  {
   UpdateIncremental();
  }
//+------------------------------------------------------------------+
//| Core: initial deep import via CalendarValueHistory               |
//+------------------------------------------------------------------+
int ImportHistory(datetime from, datetime to)
  {
   int added = 0;
   MqlCalendarValue values[];

   ResetLastError();
   int total = CalendarValueHistory(values, from, to, NULL, NULL);
   int err = GetLastError();
   if(total <= 0 && err != 0)
     {
      PrintFormat("ECONOMIC EXPORT: CalendarValueHistory failed err=%d", err);
      return(0);
     }
   // ERR_CALENDAR_MORE_DATA (5401) is benign: more data pending → keep values anyway
   if(err == 5401)
      Print("ECONOMIC EXPORT: MORE_DATA flag — partial page accepted");

   added = WriteValues(values, from);

   g_last_full_export = to;
   return(added);
  }
//+------------------------------------------------------------------+
//| Core: incremental sync via CalendarValueLast (Change ID)          |
//+------------------------------------------------------------------+
void UpdateIncremental()
  {
   MqlCalendarValue values[];
   ulong change_id = g_last_change_id;

   ResetLastError();
   int total = CalendarValueLast(change_id, values, NULL, NULL);
   int err = GetLastError();
   if(err == 5402) // ERR_CALENDAR_TIMEOUT — retry next timer tick
     {
      Print("ECONOMIC EXPORT: calendar timeout — will retry");
      return;
     }
   if(total < 0 && err != 0)
     {
      PrintFormat("ECONOMIC EXPORT: CalendarValueLast failed err=%d", err);
      return;
     }

   if(total > 0)
     {
      int added = WriteValues(values, TimeCurrent() - (datetime)86400);
      if(added > 0)
         PrintFormat("ECONOMIC EXPORT: incremental rows=%d, change_id %I64d -> %I64d",
                     added, g_last_change_id, change_id);
     }

   // Persist even when empty — the ID advances on any calendar change
   g_last_change_id = change_id;
   SaveChangeID(g_last_change_id);
  }
//+------------------------------------------------------------------+
//| Filtering + CSV writing                                          |
//+------------------------------------------------------------------+
bool CurrencyAllowed(const string currency)
  {
   for(int i = 0; i < ArraySize(g_currencies); i++)
      if(g_currencies[i] == currency)
         return(true);
   return(false);
  }

string ImportanceName(const ENUM_CALENDAR_EVENT_IMPORTANCE imp)
  {
   switch(imp)
     {
      case CALENDAR_IMPORTANCE_LOW:      return("LOW");
      case CALENDAR_IMPORTANCE_MODERATE: return("MODERATE");
      case CALENDAR_IMPORTANCE_HIGH:     return("HIGH");
      default:                           return("NONE");
     }
  }

// Normalize MQL5 long economic value: ×1,000,000 encoding, LONG_MIN = N/A
string NormalizeValue(const long raw, double &normalized)
  {
   if(raw == LONG_UNAVAILABLE || raw == 0)
      return("");
   normalized = (double)raw / 1000000.0;
   return(DoubleToString(normalized, 6));
  }

datetime ServerToUTC(const datetime server_time)
  {
   // TimeGMT measures the real offset; do NOT bake a constant offset
   int offset = (int)(TimeTradeServer() - TimeGMT());
   return(server_time - offset);
  }

int WriteValues(MqlCalendarValue &values[], datetime fetch_window_start)
  {
   int added = 0;
   datetime fetched_at = TimeGMT();
   int server_offset = (int)(TimeTradeServer() - TimeGMT());

   int flags = FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON;
   int fh = FileOpen(InpOutputName, flags, ',');
   if(fh == INVALID_HANDLE)
     {
      PrintFormat("ECONOMIC EXPORT: cannot open %s err=%d", InpOutputName, GetLastError());
      return(0);
     }
   FileSeek(fh, 0, SEEK_END);
   if(FileTell(fh) == 0)
     {
      FileWrite(fh,
                "event_id", "event_name", "country", "currency",
                "importance", "time_broker", "time_utc", "server_offset_sec",
                "actual_raw", "actual", "forecast_raw", "forecast",
                "previous_raw", "previous", "revised_previous_raw", "revised_previous",
                "change_id", "fetched_at_utc", "source");
      FileFlush(fh);
     }

   for(int i = 0; i < ArraySize(values); i++)
     {
      MqlCalendarEvent event;
      if(!CalendarEventById(values[i].event_id, event))
         continue;

      MqlCalendarCountry country;
      if(!CalendarCountryById(event.country_id, country))
         continue;

      if(!CurrencyAllowed(country.currency))
         continue;
      if((int)event.importance < InpMinImportance && event.importance != CALENDAR_IMPORTANCE_NONE)
         continue;

      double a = 0, f = 0, p = 0, r = 0;
      string a_s = NormalizeValue(values[i].actual_value, a);
      string f_s = NormalizeValue(values[i].forecast_value, f);
      string p_s = NormalizeValue(values[i].prev_value, p);
      string r_s = NormalizeValue(values[i].revised_prev_value, r);

      datetime t_utc = ServerToUTC(values[i].time);

      FileWrite(fh,
                (string)values[i].event_id,
                event.name,
                country.name,
                country.currency,
                ImportanceName(event.importance),
                TimeToString(values[i].time, TIME_DATE | TIME_MINUTES | TIME_SECONDS),
                TimeToString(t_utc, TIME_DATE | TIME_MINUTES | TIME_SECONDS),
                (string)server_offset,
                (string)values[i].actual_value, a_s,
                (string)values[i].forecast_value, f_s,
                (string)values[i].prev_value, p_s,
                (string)values[i].revised_prev_value, r_s,
                (string)values[i].id,          // value change id
                TimeToString(fetched_at, TIME_DATE | TIME_MINUTES | TIME_SECONDS),
                "MT5-CALENDAR-ONEROYAL"
               );
      added++;
      g_rows_written++;

      // 2026-12-10: on 2026-12-08 a terminal kill during this loop left the last
      // 2.2 MB of the 16 MB CSV zero-filled, which made csv.DictReader throw
      // "field larger than field limit (131072)" and killed the news blackout
      // gate in Python for two days. Flushing periodically bounds how much of
      // the file can be lost/unwritten when the terminal dies mid-export.
      if((added % 50) == 0)
         FileFlush(fh);
     }

   FileFlush(fh);
   FileClose(fh);
   return(added);
  }
//+------------------------------------------------------------------+
//| Change-ID persistence (survives EA reloads & terminal restarts)   |
//+------------------------------------------------------------------+
long LoadChangeID()
  {
   int flags = FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON;
   int fh = FileOpen(STATE_FILE, flags);
   if(fh == INVALID_HANDLE)
      return(0);
   string line = FileReadString(fh);
   FileClose(fh);
   return(StringToInteger(line));
  }

void SaveChangeID(const ulong id)
  {
   int flags = FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON;
   int fh = FileOpen(STATE_FILE, flags);
   if(fh == INVALID_HANDLE)
      return;
   FileWrite(fh, (string)id);
   FileClose(fh);
  }
//+------------------------------------------------------------------+
