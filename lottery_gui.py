import tkinter as tk
from tkinter import messagebox
import random
from datetime import datetime, timedelta
import threading
import os
import sys
import time

PROTECTION_DURATION = timedelta(hours=1)
PROTECTED_NUMBER = 27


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
        # set a larger initial fixed window size
        root.geometry("365x250")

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
        tk.Checkbutton(root, text="号码唯一", variable=self.unique_var).grid(row=3, column=0, sticky="w")

        tk.Label(root, text="结果:").grid(row=5, column=0, sticky="nw")
        self.result_text = tk.Text(root, height=8, width=40)
        self.result_text.grid(row=5, column=1)

        # exclude-list enable control
        self.enable_exclude_var = tk.BooleanVar(value=True)
        tk.Checkbutton(root, text="启用排除列表", variable=self.enable_exclude_var).grid(row=3, column=1, sticky="w")

        # button frame for actions
        btn_frame = tk.Frame(root)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=6)
        self.draw_btn = tk.Button(btn_frame, text="抽取", command=self.draw)
        self.draw_btn.pack(side='left', padx=4)
        tk.Button(btn_frame, text="打开排除列表", command=self.open_exclude).pack(side='left', padx=4)
        # auto-sort as an option (checkbox)
        self.auto_sort_var = tk.BooleanVar(value=False)
        tk.Checkbutton(btn_frame, text="自动排序", variable=self.auto_sort_var).pack(side='left', padx=4)

        # no visible protection/status info
        self.protection_expires = None
        self.protection_lock = threading.Lock()
        self.draw_times = []  # timestamps of recent draws for spike detection

        # on startup, check p.lock
        self.check_lock_on_startup()

        # schedule silent housekeeping
        self.root.after(1000, self.housekeeping)

        # lock window size and prevent resizing/fullscreen
        try:
            self.root.update_idletasks()
            w = self.root.winfo_width()
            h = self.root.winfo_height()
            self.root.minsize(w, h)
            self.root.maxsize(w, h)
            self.root.resizable(False, False)
        except Exception:
            pass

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
            pass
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
        # do not show popups
        pass

    def open_exclude(self):
        # open exclude.txt with default editor (Windows: os.startfile)
        try:
            if not os.path.exists(self.exclude_path):
                with open(self.exclude_path, 'w', encoding='utf-8'):
                    pass
            if sys.platform.startswith('win'):
                os.startfile(self.exclude_path)
            else:
                # fallback: try to open with xdg-open / open
                import subprocess
                if sys.platform.startswith('darwin'):
                    subprocess.Popen(['open', self.exclude_path])
                else:
                    subprocess.Popen(['xdg-open', self.exclude_path])
        except Exception:
            pass

    def sort_results(self):
        try:
            txt = self.result_text.get('1.0', tk.END).strip()
            if not txt:
                return
            nums = [int(x.strip()) for x in txt.replace(',', ' ').split() if x.strip().lstrip('-').isdigit()]
            nums.sort()
            self.result_text.delete('1.0', tk.END)
            self.result_text.insert(tk.END, ', '.join(map(str, nums)))
        except Exception:
            pass

    def now_in_time_window(self):
        now = datetime.now()
        # Wednesday 10:20-11:00
        if now.weekday() == 2:
            start = now.replace(hour=10, minute=20, second=0, microsecond=0)
            end = now.replace(hour=11, minute=0, second=0, microsecond=0)
            if start <= now < end:
                return True
        # Friday 16:10-16:50
        if now.weekday() == 4:
            start = now.replace(hour=16, minute=10, second=0, microsecond=0)
            end = now.replace(hour=16, minute=50, second=0, microsecond=0)
            if start <= now < end:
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

        # special control codes in count field: trigger behaviors and force count to 500
        if count_raw in ('114514', '1919810'):
            # do not change uniqueness automatically for these codes
            # 114514 -> start protection; 1919810 -> stop protection
            if count_raw == '114514':
                try:
                    self.start_protection()
                except Exception:
                    pass
            else:
                try:
                    self.reset_protection()
                except Exception:
                    pass
            # force draw count to 500 for the actual draw
            count_raw = '500'

        try:
            max_val = int(max_raw)
        except Exception:
            messagebox.showerror("输入错误", "最大值必须为整数")
            return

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

        # cap count at 500
        if count > 500:
            count = 500

        if min_val > max_val:
            messagebox.showerror("输入错误", "最小值不能大于最大值")
            return

        # persistent excludes from exclude.txt (apply only if enabled)
        persistent_excluded = self.parse_exclude_file() if self.enable_exclude_var.get() else set()

        # determine excluded numbers (union of persistent and temporary rules)
        excluded = set(persistent_excluded)

        # spike detection: if 3 draws in last 5 seconds, skip protection for this draw
        now_ts = time.time()
        self.draw_times.append(now_ts)
        # keep only last 5 seconds
        self.draw_times = [t for t in self.draw_times if now_ts - t <= 5]
        # 三次及以上归为短时间内激增，跳过保护
        skip_protection = len(self.draw_times) >= 3

        # time-based exclusion: if in configured window, attempt to apply protection (if allowed)
        if self.now_in_time_window() and not skip_protection:
            # protection only applies when range width > 2 * count
            if (max_val - min_val) > 2 * count:
                excluded.add(PROTECTED_NUMBER)
                self.start_protection()

        # if currently in protection window and conditions satisfied, ensure protected number excluded
        if not skip_protection and self.protection_active():
            if (max_val - min_val) > 2 * count:
                excluded.add(PROTECTED_NUMBER)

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

        # apply auto-sort option if enabled
        try:
            if getattr(self, 'auto_sort_var', None) is not None and self.auto_sort_var.get():
                result.sort()
        except Exception:
            pass
        self.result_text.delete('1.0', tk.END)
        self.result_text.insert(tk.END, ", ".join(map(str, result)))


if __name__ == '__main__':
    root = tk.Tk()
    app = LotteryGUI(root)
    root.mainloop()
