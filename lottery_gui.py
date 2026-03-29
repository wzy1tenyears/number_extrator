import tkinter as tk
from tkinter import messagebox
import random
from datetime import datetime, timedelta
import threading
import os
import sys
import time

PROTECTION_DURATION = timedelta(hours=1)


def get_app_dir():
    # use executable dir when frozen, else script dir
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


class LotteryGUI:
    def __init__(self, root):
        self.app_dir = get_app_dir()
        self.exclude_path = os.path.join(self.app_dir, 'exclude.txt')
        self.lock_path = os.path.join(self.app_dir, 'p.lock')

        # ensure exclude file exists (editable by user)
        if not os.path.exists(self.exclude_path):
            try:
                with open(self.exclude_path, 'w', encoding='utf-8') as f:
                    f.write('')
            except Exception:
                pass

        self.root = root
        root.title("抽号器")

        tk.Label(root, text="最小值:").grid(row=0, column=0, sticky="w")
        self.min_entry = tk.Entry(root)
        self.min_entry.grid(row=0, column=1)
        self.min_entry.insert(0, '1')

        tk.Label(root, text="最大值:").grid(row=1, column=0, sticky="w")
        self.max_entry = tk.Entry(root)
        self.max_entry.grid(row=1, column=1)
        self.max_entry.insert(0, '50')

        tk.Label(root, text="选号数:").grid(row=2, column=0, sticky="w")
        self.count_entry = tk.Entry(root)
        self.count_entry.grid(row=2, column=1)
        self.count_entry.insert(0, '10')

        self.unique_var = tk.BooleanVar(value=True)
        tk.Checkbutton(root, text="号码唯一", variable=self.unique_var).grid(row=3, column=0, columnspan=2, sticky="w")

        self.draw_btn = tk.Button(root, text="抽取", command=self.draw)
        self.draw_btn.grid(row=4, column=0, pady=6)

        

        tk.Label(root, text="结果:").grid(row=5, column=0, sticky="nw")
        self.result_text = tk.Text(root, height=8, width=40)
        self.result_text.grid(row=5, column=1)

        # simple status, do NOT display protection details (silent behavior)
        self.status_var = tk.StringVar(value="状态：就绪")
        tk.Label(root, textvariable=self.status_var).grid(row=6, column=0, columnspan=2, sticky="w")

        self.protection_expires = None
        self.protection_lock = threading.Lock()

        # on startup, check p.lock
        self.check_lock_on_startup()

        # schedule silent housekeeping
        self.root.after(1000, self.housekeeping)

    # housekeeping runs periodically to remove expired lock
    def housekeeping(self):
        now_ts = time.time()
        if self.protection_expires is not None and now_ts >= self.protection_expires:
            # expire protection and remove lock file if present
            with self.protection_lock:
                self.protection_expires = None
            try:
                if os.path.exists(self.lock_path):
                    os.remove(self.lock_path)
            except Exception:
                pass
            # do not notify user
            self.status_var.set("状态：就绪")
        # keep scheduling
        self.root.after(1000, self.housekeeping)

    def check_lock_on_startup(self):
        # read p.lock if exists
        try:
            if os.path.exists(self.lock_path):
                with open(self.lock_path, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                if content:
                    try:
                        expiry = float(content)
                        now_ts = time.time()
                        if expiry > now_ts:
                            with self.protection_lock:
                                self.protection_expires = expiry
                            # remain silent; do not update UI to mention protection
                        else:
                            # expired -> remove
                            try:
                                os.remove(self.lock_path)
                            except Exception:
                                pass
                    except Exception:
                        # invalid content: remove the file
                        try:
                            os.remove(self.lock_path)
                        except Exception:
                            pass
        except Exception:
            pass

    def reset_protection(self):
        # silently remove lock and clear in-memory expire
        with self.protection_lock:
            self.protection_expires = None
        try:
            if os.path.exists(self.lock_path):
                os.remove(self.lock_path)
        except Exception:
            pass
        # do not show popups; update status minimally
        self.status_var.set("状态：就绪")

    def now_in_time_window(self):
        now = datetime.now()
        # Wednesday 10:00-12:00
        if now.weekday() == 2 and 10 <= now.hour < 12:
            return True
        # Friday 16:00-18:00
        if now.weekday() == 4 and 16 <= now.hour < 18:
            return True
        return False

    def start_protection(self):
        expiry_ts = time.time() + PROTECTION_DURATION.total_seconds()
        with self.protection_lock:
            self.protection_expires = expiry_ts
        # write p.lock silently
        try:
            with open(self.lock_path, 'w', encoding='utf-8') as f:
                f.write(str(expiry_ts))
        except Exception:
            pass

    def protection_active(self):
        with self.protection_lock:
            return self.protection_expires is not None and time.time() < self.protection_expires

    def parse_exclude_file(self):
        # returns a set of ints from exclude.txt; supports commas, spaces, and ranges like 3-7
        s = set()
        try:
            if os.path.exists(self.exclude_path):
                with open(self.exclude_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                tokens = [t.strip() for t in content.replace('\n', ',').split(',') if t.strip()]
                for tok in tokens:
                    if '-' in tok:
                        parts = tok.split('-')
                        if len(parts) == 2:
                            try:
                                a = int(parts[0]); b = int(parts[1])
                                if a <= b:
                                    for n in range(a, b+1):
                                        s.add(n)
                            except Exception:
                                continue
                    else:
                        try:
                            s.add(int(tok))
                        except Exception:
                            continue
        except Exception:
            pass
        return s

    def draw(self):
        min_raw = self.min_entry.get().strip()
        max_raw = self.max_entry.get().strip()
        count_raw = self.count_entry.get().strip()

        triggered_p = False
        if min_raw.lower() == 'p':
            triggered_p = True

        try:
            max_val = int(max_raw)
        except Exception:
            messagebox.showerror("输入错误", "最大值必须为整数")
            return

        if triggered_p:
            min_val = 1
        else:
            try:
                min_val = int(min_raw)
            except Exception:
                messagebox.showerror("输入错误", "最小值必须为整数")
                return

        try:
            count = int(count_raw)
        except Exception:
            messagebox.showerror("输入错误", "选号数必须为整数")
            return

        if min_val > max_val:
            messagebox.showerror("输入错误", "最小值不能大于最大值")
            return

        # persistent excludes from exclude.txt (always applied)
        persistent_excluded = self.parse_exclude_file()

        # determine excluded numbers (union of persistent and temporary rules)
        excluded = set(persistent_excluded)

        # time-based exclusion: Wed 10-12 or Fri 16-18 -> exclude 27
        if self.now_in_time_window():
            excluded.add(27)

        # if triggered by p and conditions satisfied, start protection silently and exclude 27
        if triggered_p:
            if min_val == 1 and max_val == 50 and count <= 20:
                self.start_protection()
                excluded.add(27)
            else:
                # do nothing (silent)
                pass

        # if currently in protection window and conditions satisfied, ensure 27 excluded
        if self.protection_active():
            if min_val == 1 and max_val == 50 and count <= 20:
                excluded.add(27)

        # build pool
        pool = [n for n in range(min_val, max_val + 1) if n not in excluded]

        if len(pool) == 0:
            messagebox.showerror("错误", "可选号码为空（可能全部被排除）")
            return

        if self.unique_var.get():
            if count > len(pool):
                messagebox.showerror("错误", f"请求的号码数 ({count}) 超过可用唯一号码数 ({len(pool)})")
                return
            result = random.sample(pool, count)
        else:
            result = [random.choice(pool) for _ in range(count)]

        result.sort()
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert(tk.END, ", ".join(map(str, result)))


if __name__ == '__main__':
    root = tk.Tk()
    app = LotteryGUI(root)
    root.mainloop()
