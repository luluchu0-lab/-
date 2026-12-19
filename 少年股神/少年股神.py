import tkinter as tk
import tkinter.messagebox as messagebox
import pandas as pd
from PIL import Image, ImageTk, ImageSequence
import ttkbootstrap as ttk
from pathlib import Path
import csv
import random
import math


# 遊戲設定
FOLDER = Path(__file__).resolve().parent
CSV_FILE = FOLDER / "tsmc_stock.csv"
INITIAL_MONEY = 1000000
GAME_DAYS = 100
VISIBLE_CANDLES = 60
BG = "#121212"
GOLD = "#D4AF37"
COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume",
           "trading_value", "price_change", "transactions"]
STOCK_NAMES = {
    "1216": "統一",
    "1303": "南亞",
    "2002": "中鋼",
    "2303": "聯電",
    "2317": "鴻海",
    "2330": "台積電",
    "2357": "華碩",
    "2412": "中華電",
    "2603": "長榮",
    "2881": "富邦金",
}


class cat:
    def __init__(self, name, x, y, size):
        self.name = name
        self.x = x
        self.y = y
        self.size = size
        self.gif = Image.open(name)
        self.frames = []
        self.durations = []

        for frame in ImageSequence.Iterator(self.gif):
            self.durations.append(frame.info.get("duration", 100) or 100)
            frame = frame.convert("RGBA")
            frame.thumbnail((self.size, self.size))
            self.frames.append(ImageTk.PhotoImage(frame))

        self.sprite = canvas.create_image(
            self.x, self.y, image=self.frames[0], anchor="nw"
        )
        self.__play()

    def __play(self, index=0):
        canvas.itemconfig(self.sprite, image=self.frames[index])
        self.timer = window.after(
            self.durations[index], self.__play,
            (index + 1) % len(self.frames)
        )


# 讀取 CSV，有標題列和沒有標題列的格式都能處理
class StockData:
    def __init__(self, filename):
        with open(filename, "r", encoding="utf-8-sig", newline="") as file:
            first = next(csv.reader(file), [])
        has_header = [name.strip().lower() for name in first[:2]] == ["date", "symbol"]
        if has_header:
            df = pd.read_csv(filename, dtype=str, encoding="utf-8-sig")
            df.columns = df.columns.str.strip().str.lower()
        else:
            df = pd.read_csv(filename, header=None, dtype=str,
                             encoding="utf-8-sig")
            if len(df.columns) != len(COLUMNS):
                raise ValueError("CSV 必須有 10 個欄位，請檢查資料格式。")
            df.columns = COLUMNS

        if not set(COLUMNS).issubset(df.columns):
            raise ValueError("CSV 缺少必要欄位。")

        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
        df["symbol"] = df["symbol"].str.strip()
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = pd.to_numeric(df[col].str.replace(",", "", regex=False),
                                    errors="coerce")

        df = df.dropna(subset=["date", "symbol", "open", "high", "low", "close"])
        df = df[(df["symbol"] != "") &
                (df[["open", "high", "low", "close"]] > 0).all(axis=1) &
                (df["high"] >= df[["open", "close", "low"]].max(axis=1)) &
                (df["low"] <= df[["open", "close", "high"]].min(axis=1))]
        df = df[df[["open", "high", "low", "close"]].apply(
            lambda col: col.map(math.isfinite)).all(axis=1)]
        df = df.copy()
        df["volume"] = df["volume"].fillna(0).clip(lower=0)
        df.loc[~df["volume"].map(math.isfinite), "volume"] = 0

        self.stocks = {}
        for symbol, data in df.groupby("symbol"):
            data = data.sort_values("date").drop_duplicates("date", keep="last")
            self.stocks[symbol] = data.set_index("date")

        if "2330" not in self.stocks:
            raise ValueError("資料庫中沒有預設股票 2330。")

        # 以 2330 的有效交易日作為遊戲日曆，確保有完整 100 天
        dates = self.stocks["2330"].index
        choices = [i for i, day in enumerate(dates)
                   if 2000 <= day.year <= 2025 and i + GAME_DAYS <= len(dates)]
        if not choices:
            raise ValueError("2000 至 2025 年間沒有可供模擬 100 個交易日的起點。")

        index = random.choice(choices)
        self.dates = dates[index:index + GAME_DAYS]

    def price(self, symbol, date, exact=False):
        data = self.stocks[symbol]
        if exact:
            if date not in data.index:
                return None
            return float(data.loc[date, "close"])

        # 停牌或缺少當日資料時，持股以最近一次收盤價估值
        pos = data.index.searchsorted(date, side="right") - 1
        if pos < 0:
            return None
        return float(data.iloc[pos]["close"])

    def history(self, symbol, date):
        data = self.stocks[symbol]
        return data.iloc[:data.index.searchsorted(date, side="right")]


# 管理資金、持股和遊戲日期
class Account:
    def __init__(self, market):
        self.market = market
        self.cash = float(INITIAL_MONEY)
        self.holdings = {}  # 股票代號: 股數
        self.day = 0

    @property
    def date(self):
        return self.market.dates[self.day]

    def stock_value(self):
        value = 0.0
        for symbol, shares in self.holdings.items():
            price = self.market.price(symbol, self.date)
            if price is not None:
                value += shares * price
        return value

    def profit(self):
        profit = self.cash + self.stock_value() - INITIAL_MONEY
        return profit, profit / INITIAL_MONEY * 100

    def trade(self, symbol, action, mode, amount):
        price = self.market.price(symbol, self.date, exact=True)
        if price is None:
            raise ValueError("這檔股票當天沒有交易資料，無法交易。")

        held = self.holdings.get(symbol, 0)
        available = self.cash if action == "buy" else held * price
        if available <= 0:
            raise ValueError("沒錢啦。" if action == "buy" else "毫無股票可言")

        if mode == "自訂金額":
            if amount <= 0:
                raise ValueError("不花錢還想買股票?")
            if amount > available + 0.000001:
                raise ValueError("沒錢啦。" if action == "buy" else
                                 "沒那麼多股票")
            shares = math.floor((amount + 0.000001) / price)
        else:
            ratio = {"ALL IN": 1, "75%": 0.75, "50%": 0.5, "25%": 0.25}[mode]
            # 買入：比例乘上現金；賣出：比例乘上現有股數
            shares = (math.floor((self.cash * ratio + 0.000001) / price)
                      if action == "buy" else math.floor(held * ratio))

        if shares < 1:
            raise ValueError("沒錢啦。")

        total = shares * price
        if action == "buy":
            if total > self.cash + 0.000001:
                raise ValueError("沒錢啦。")
            self.cash = max(0.0, self.cash - total)
            self.holdings[symbol] = held + shares
        else:
            if shares > held:
                raise ValueError("沒那麼多股票")
            self.cash += total
            if shares == held:
                self.holdings.pop(symbol, None)
            else:
                self.holdings[symbol] = held - shares

        return shares, total


# 股票操作畫面（按開始後才建立）
class StockGame:
    def __init__(self, market):
        self.market = market
        self.account = Account(market)
        self.finished = False
        self.history = pd.DataFrame()
        self.chart_offset = 0

        self.panel = ttk.Frame(window, padding=10)
        self.panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.panel.columnconfigure(0, weight=1)
        self.panel.rowconfigure(3, weight=1)

        # 上方：股票選單、日期及資產資料
        info = ttk.Frame(self.panel)
        info.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(info, text="股票：", font=("Arial", 14)).pack(side="left")
        self.symbol_names = {
            f"{symbol} {STOCK_NAMES.get(symbol, '')}".strip(): symbol
            for symbol in sorted(market.stocks)
        }
        self.stock_choice = ttk.Combobox(
            info, values=list(self.symbol_names), width=18, state="readonly",
            font=("Arial", 14)
        )
        self.stock_choice.set(f"2330 {STOCK_NAMES['2330']}")
        self.stock_choice.pack(side="left", padx=(0, 20))
        self.stock_choice.bind("<<ComboboxSelected>>", self.change_stock)

        self.date_label = ttk.Label(info, font=("Arial", 14, "bold"))
        self.date_label.pack(side="left", padx=12)
        self.profit_label = ttk.Label(info, font=("Arial", 14, "bold"))
        self.profit_label.pack(side="right", padx=12)

        assets = ttk.Frame(self.panel)
        assets.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        self.cash_label = ttk.Label(assets, font=("Arial", 14))
        self.cash_label.pack(side="left", padx=(0, 30))
        self.value_label = ttk.Label(assets, font=("Arial", 14))
        self.value_label.pack(side="left", padx=(0, 30))
        self.total_label = ttk.Label(assets, font=("Arial", 14))
        self.total_label.pack(side="left", padx=(0, 30))
        self.stock_label = ttk.Label(assets, font=("Arial", 14))
        self.stock_label.pack(side="left")

        self.holdings_button = ttk.Button(
            assets, text="查看持股", style="Trade.TButton",
            command=self.show_holdings
        )
        self.holdings_button.pack(side="right", padx=10)


        # 上方：交易金額、比例、買入、賣出、下一天
        trade = ttk.Frame(self.panel)
        trade.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        ttk.Label(trade, text="交易比例：", font=("Arial", 13)).pack(side="left")
        self.mode = ttk.Combobox(trade, state="readonly", width=11,
                                  values=["ALL IN", "75%", "50%", "25%", "自訂金額"])
        self.mode.set("自訂金額")
        self.mode.pack(side="left", padx=(0, 12))

        self.amount = tk.IntVar(value=0)
        self.amount_scale = tk.Scale(
            trade, variable=self.amount, from_=0, to=INITIAL_MONEY,
            resolution=1, orient="horizontal", length=300,
            bg="#222222", fg="white", troughcolor="#444444",
            activebackground=GOLD, highlightthickness=0, label="自訂金額（元）"
        )
        self.amount_scale.pack(side="left", padx=10)
        # 操作金額拉桿時自動切換成自訂金額
        self.amount_scale.bind("<ButtonPress-1>", self.custom_mode)
        self.amount_scale.bind("<B1-Motion>", self.custom_mode)
        self.amount_scale.bind("<KeyPress>", self.custom_mode)

        self.buy_button = ttk.Button(trade, text="買入", style="Trade.TButton",
                                     command=lambda: self.trade("buy"))
        self.buy_button.pack(side="left", padx=6)
        self.sell_button = ttk.Button(trade, text="賣出", style="Trade.TButton",
                                      command=lambda: self.trade("sell"))
        self.sell_button.pack(side="left", padx=6)
        self.next_button = ttk.Button(trade, text="下一天", style="Trade.TButton",
                                      command=self.next_day)
        self.next_button.pack(side="right", padx=6)
        self.status = ttk.Label(trade, text="", font=("Arial", 11))
        self.status.pack(side="left", padx=15, fill="x", expand=True)

        # 下方整塊畫布：K 線圖 + 成交量
        self.chart = tk.Canvas(self.panel, bg=BG, highlightthickness=0)
        self.chart.grid(row=3, column=0, sticky="nsew")
        self.chart.bind("<Configure>", lambda event: self.draw_chart())

        # 橫向拉桿，固定顯示 60 根 K 棒，可往前查看歷史資料
        self.scroll = tk.Scale(
            self.panel, from_=0, to=0, orient="horizontal", showvalue=False,
            bg="#222222", troughcolor="#444444", activebackground=GOLD,
            highlightthickness=0, command=self.scroll_chart
        )
        self.scroll.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        self.refresh()

    def selected_symbol(self):
        return self.symbol_names[self.stock_choice.get()]

    def custom_mode(self, event=None):
        self.mode.set("自訂金額")

    def change_stock(self, event=None):
        self.status.config(text="")
        self.refresh()

    def show_holdings(self):
        if not self.account.holdings:
            messagebox.showinfo("查看持股", "毫無股票可言", parent=window)
            return

        text = "目前持有的股票：\n\n"
        for symbol, shares in sorted(self.account.holdings.items()):
            name = STOCK_NAMES.get(symbol, "")
            text += f"{symbol} {name}：{shares:,} 股\n"

        messagebox.showinfo("查看持股", text, parent=window)

    def update_assets(self):
        cash = self.account.cash
        stock_value = self.account.stock_value()
        profit, percentage = self.account.profit()
        symbol = self.selected_symbol()
        held = self.account.holdings.get(symbol, 0)
        price = self.market.price(symbol, self.account.date, exact=True)
        self.date_label.config(text=f"{self.account.date:%Y-%m-%d}   第 {self.account.day + 1}/{GAME_DAYS} 天")
        self.cash_label.config(text=f"現金：{cash:,.2f} 元")
        self.value_label.config(text=f"股票市值：{stock_value:,.2f} 元")
        self.total_label.config(text=f"總資產：{cash + stock_value:,.2f} 元")
        self.profit_label.config(text=f"總損益：{profit:+,.2f} 元 ({percentage:+.2f}%)",
                                 foreground="#EF5350" if profit > 0 else
                                 "#26A69A" if profit < 0 else "white")
        price_text = f"{price:,.2f}" if price is not None else "無交易資料"
        self.stock_label.config(text=f"收盤價：{price_text}    持股：{held:,} 股")

        # 拉桿可選現金或該檔持股價值的較大值，過高交易金額會報錯
        latest_price = self.market.price(symbol, self.account.date) or 0
        limit = max(1, math.ceil(cash), math.ceil(held * latest_price))
        self.amount_scale.config(to=limit)
        if self.amount.get() > limit:
            self.amount.set(limit)

    def refresh(self):
        self.update_assets()
        self.history = self.market.history(self.selected_symbol(), self.account.date)
        self.chart_offset = max(0, len(self.history) - VISIBLE_CANDLES)
        self.scroll.config(state="normal", to=self.chart_offset)
        self.scroll.set(self.chart_offset)
        if self.chart_offset == 0:
            self.scroll.config(state="disabled")
        self.draw_chart()

    def trade(self, action):
        if self.finished:
            return
        try:
            shares, total = self.account.trade(
                self.selected_symbol(), action, self.mode.get(), self.amount.get()
            )
        except ValueError as error:
            messagebox.showerror("交易失敗", str(error), parent=window)
            return
        verb = "買入" if action == "buy" else "賣出"
        self.status.config(text=f"{verb} {shares:,} 股，共 {total:,.2f} 元")
        self.update_assets()

    def next_day(self):
        if self.finished:
            return
        if self.account.day == GAME_DAYS - 1:
            self.settlement()
            return
        self.account.day += 1
        self.status.config(text="")
        self.refresh()
        if self.account.day == GAME_DAYS - 1:
            self.next_button.config(text="結算")

    def settlement(self):
        self.finished = True
        self.buy_button.config(state="disabled")
        self.sell_button.config(state="disabled")
        self.next_button.config(state="disabled")
        profit, percentage = self.account.profit()
        result = "獲利" if profit > 0 else "虧損" if profit < 0 else "持平"
        total = self.account.cash + self.account.stock_value()
        messagebox.showinfo(
            "100 天模擬結算",
            f"模擬結束！\n\n初始資金：{INITIAL_MONEY:,} 元\n"
            f"剩餘現金：{self.account.cash:,.2f} 元\n"
            f"股票市值：{self.account.stock_value():,.2f} 元\n"
            f"最終總資產：{total:,.2f} 元\n\n"
            f"總損益：{profit:+,.2f} 元\n報酬率：{percentage:+.2f}%\n結果：{result}",
            parent=window
        )

    def scroll_chart(self, value):
        self.chart_offset = min(max(0, int(float(value))),
                                max(0, len(self.history) - VISIBLE_CANDLES))
        self.draw_chart()

    def draw_chart(self):
        chart = self.chart
        chart.delete("all")
        w = chart.winfo_width()
        h = chart.winfo_height()
        if w < 150 or h < 150:
            return
        data = self.history.iloc[self.chart_offset:self.chart_offset + VISIBLE_CANDLES]
        if data.empty:
            chart.create_text(w / 2, h / 2, text="目前沒有股票資料",
                              font=("Arial", 18), fill="white")
            return

        # 價格圖和成交量共用 X 軸，固定每根 K 棒的寬度
        left, right = 75, w - 20
        top, price_bottom = 35, int(h * 0.71)
        volume_top, bottom = price_bottom + 30, h - 35
        if bottom <= volume_top or price_bottom <= top:
            return
        step = (right - left) / VISIBLE_CANDLES
        body_width = max(1, step * 0.65)
        low = float(data["low"].min())
        high = float(data["high"].max())
        margin = max((high - low) * 0.07, high * 0.005, 0.01)
        low = max(0, low - margin)
        high += margin

        def price_y(price):
            return price_bottom - (price - low) / (high - low) * (price_bottom - top)

        chart.create_text(left, 15, anchor="w", fill="white", font=("Arial", 13),
                          text=f"{self.stock_choice.get()} 日K線   {data.index[0]:%Y-%m-%d} ~ {data.index[-1]:%Y-%m-%d}")
        for i in range(6):
            value = low + (high - low) * i / 5
            y = price_y(value)
            chart.create_line(left, y, right, y, fill="#333333")
            chart.create_text(left - 8, y, text=f"{value:,.2f}",
                              anchor="e", fill="#BBBBBB", font=("Arial", 10))

        max_volume = max(float(data["volume"].max()), 1)
        chart.create_text(left, volume_top - 6, text="成交量", anchor="sw",
                          fill="#BBBBBB", font=("Arial", 10))
        chart.create_text(left - 8, volume_top, text=f"{max_volume / 1000:,.0f}K",
                          anchor="e", fill="#BBBBBB", font=("Arial", 10))
        chart.create_line(left, volume_top, right, volume_top, fill="#333333")
        chart.create_line(left, bottom, right, bottom, fill="#555555")

        # 逐筆用開高低收畫出上下影線和 K 棒，紅漲綠跌
        for i, (date, row) in enumerate(data.iterrows()):
            x = left + (i + 0.5) * step
            color = "#EF5350" if row["close"] > row["open"] else (
                "#26A69A" if row["close"] < row["open"] else "#BBBBBB")
            chart.create_line(x, price_y(row["high"]), x, price_y(row["low"]),
                              fill=color, width=1)
            y1 = price_y(max(row["open"], row["close"]))
            y2 = max(y1 + 1, price_y(min(row["open"], row["close"])))
            chart.create_rectangle(x - body_width / 2, y1,
                                   x + body_width / 2, y2,
                                   fill=color, outline=color)
            volume_height = row["volume"] / max_volume * (bottom - volume_top)
            if volume_height > 0:
                chart.create_rectangle(x - body_width / 2, bottom - volume_height,
                                       x + body_width / 2, bottom,
                                       fill=color, outline="")
            if i % max(1, math.ceil(90 / step)) == 0:
                chart.create_line(x, price_bottom, x, bottom, fill="#333333", dash=(2, 5))
                chart.create_text(x, bottom + 15, text=date.strftime("%m/%d"),
                                  fill="#BBBBBB", font=("Arial", 10))


# 按下開始按鈕後才載入資料庫及建立交易介面

def start():
    global game
    try:
        market = StockData(CSV_FILE)
    except Exception as error:
        messagebox.showerror("資料載入失敗", str(error), parent=window)
        return
    if cat1 is not None:
        window.after_cancel(cat1.timer)
        cat1.gif.close()
    button1.destroy()
    canvas.delete("all")
    canvas.place_forget()
    game = StockGame(market)


def main():
    global window, canvas, cat1, style, button1
    window = ttk.Window(themename="darkly")
    window.title("少年股神模擬器")
    window.geometry("1600x900")
    window.minsize(1100, 650)

    canvas = tk.Canvas(window, bg=BG, highlightthickness=0)
    canvas.place(x=0, y=0, relwidth=1, relheight=1)

    gif_file = FOLDER / "cat_dancing.gif"
    cat1 = cat(gif_file, 620, 350, 700) if gif_file.exists() else None
    canvas.create_text(800, 180, text="少年，你有夢想嗎?",
                       font=("DFKai-SB", 80, "bold"), fill=GOLD)

    style = ttk.Style()
    style.configure("Game.TButton", font=("Arial", 20), padding=(30, 15),
                    background=GOLD, foreground=BG)
    style.map("Game.TButton",
              background=[("pressed", "#997A20"), ("active", "#F1D76A")],
              foreground=[("pressed", BG), ("active", BG)])
    style.configure("Trade.TButton", font=("Arial", 14), padding=(12, 8),
                    background=GOLD, foreground=BG)
    style.map("Trade.TButton",
              background=[("disabled", "#555555"), ("pressed", "#997A20"), ("active", "#F1D76A")],
              foreground=[("disabled", "#AAAAAA"), ("pressed", BG), ("active", BG)])

    button1 = ttk.Button(window, text="開始", width=10,
                         style="Game.TButton", command=start)
    button1.place(x=700, y=800)

    kobe_image = Image.open("louda.png")
    kobe_image.thumbnail((200, 200))
    kobe_image = ImageTk.PhotoImage(kobe_image)

    kobe = canvas.create_image(
    100, 800,
    image=kobe_image,
    anchor="nw"
    )
    window.mainloop()


if __name__ == "__main__":
    main()
